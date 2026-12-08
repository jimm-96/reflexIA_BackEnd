"""
Mide cuánto varía la evaluación de "El Impulso" con casos fijos.

Evalúa cada caso de `casos_impulso.json` varias veces con la IA real y
muestra, por criterio, los niveles de cada vuelta: así se ve qué criterios
cambian sobre el mismo texto. No guarda nada en la base.

Gasta cupo de Groq (unos 3.500 tokens por llamada): sin --confirmar solo
muestra cuántas llamadas haría. Nunca se usa en las pruebas automáticas.

    python manage.py medir_impulsos --casos t2-v1,t2-v2,t2-v3 --veces 2
    python manage.py medir_impulsos --casos t2-v1,t2-v2,t2-v3 --veces 2 --encadenar --confirmar

Con --encadenar, un caso con "anterior" usa como impulso previo el
resultado de ese caso en la misma vuelta: muestra qué criterios conserva.
"""

import json
import logging
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test import override_settings
from rest_framework.exceptions import APIException

from reflexIA_App.impulsos_ia import (
    evaluacion_anterior,
    evaluar_taller,
    revisar_antes_de_enviar,
    revisar_cambios,
)
from reflexIA_App.models import Reflexion, Taller

ARCHIVO_CASOS = Path(__file__).resolve().parent.parent / 'casos_impulso.json'
# Tokens aproximados por llamada (prueba real del 08-12-2026).
TOKENS_POR_LLAMADA = 3500


class RegistroDeTokens(logging.Handler):
    """Guarda los tokens que informa cliente_ia.py en cada respuesta."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.tokens = []

    def emit(self, record):
        # Mensaje: 'La IA (modelo, nombre) respondió en X s: T tokens (...)'.
        if 'respondió en' in record.msg and len(record.args) >= 4:
            self.tokens.append(record.args[3])


def leer_casos(nombres):
    casos = json.loads(ARCHIVO_CASOS.read_text(encoding='utf-8'))['casos']
    if not nombres:
        return casos
    por_nombre = {caso['nombre']: caso for caso in casos}
    faltan = [nombre for nombre in nombres if nombre not in por_nombre]
    if faltan:
        raise CommandError(f'Casos desconocidos: {", ".join(faltan)}. Hay: {", ".join(por_nombre)}.')
    return [por_nombre[nombre] for nombre in nombres]


def caso_por_nombre(casos, nombre):
    return next(caso for caso in casos if caso['nombre'] == nombre)


def relato_de(caso):
    """Las respuestas del caso con la forma de la copia que guarda un impulso."""
    relato = {k: v for k, v in caso['respuestas'].items() if not k.startswith('guiding-')}
    relato['respuestas'] = {k: v for k, v in caso['respuestas'].items() if k.startswith('guiding-')}
    return relato


def reflexion_de_prueba(caso):
    """Reflexión sin guardar, con el taller de la base si existe."""
    numero = caso['taller']
    taller = Taller.objects.filter(numero=numero).first() or Taller(
        numero=numero, titulo=f'Taller {numero}', objetivo='',
    )
    relato = relato_de(caso)
    extras = relato.pop('respuestas')
    return Reflexion(taller=taller, respuestas=extras, **relato)


class Command(BaseCommand):
    help = 'Mide la variación de la evaluación de la IA con casos fijos (gasta cupo de Groq).'

    def add_arguments(self, parser):
        parser.add_argument('--casos', default='', help='Nombres separados por coma (por defecto, todos).')
        parser.add_argument('--veces', type=int, default=2, help='Vueltas por caso.')
        parser.add_argument('--modelo', default='', help='Modelo único (por defecto, el primero de IA_MODELOS).')
        parser.add_argument('--pausa', type=float, default=30,
                            help='Segundos entre llamadas, por el límite de tokens por minuto.')
        parser.add_argument('--encadenar', action='store_true',
                            help='Evalúa cada caso con su "anterior" como impulso previo (niveles conservados).')
        parser.add_argument('--confirmar', action='store_true', help='Llama a la IA de verdad.')

    def handle(self, *args, **opciones):
        casos = leer_casos([n for n in opciones['casos'].split(',') if n])
        veces = opciones['veces']
        if veces < 1:
            raise CommandError('--veces debe ser al menos 1.')
        # Un solo modelo, sin respaldo: así no se mezclan modelos en la medición.
        modelo = opciones['modelo'] or settings.IA_MODELOS[0]
        llamadas = len(casos) * veces
        self.stdout.write(
            f'{len(casos)} casos × {veces} vueltas = {llamadas} llamadas a {modelo} '
            f'(unos {llamadas * TOKENS_POR_LLAMADA:,} tokens).'.replace(',', '.')
        )
        if not opciones['confirmar']:
            self.stdout.write('No se llamó a la IA. Agrega --confirmar para medir.')
            return

        registro = RegistroDeTokens()
        logger = logging.getLogger('reflexIA_App.cliente_ia')
        nivel_anterior = logger.level
        logger.addHandler(registro)
        logger.setLevel(logging.INFO)
        vueltas = {caso['nombre']: [] for caso in casos}
        try:
            with override_settings(IA_MODELOS=[modelo]):
                for vuelta in range(veces):
                    for posicion, caso in enumerate(casos):
                        if vuelta or posicion:
                            time.sleep(opciones['pausa'])
                        # Con --encadenar, el impulso anterior es el de su
                        # caso "anterior" en esta misma vuelta, como le pasaría
                        # a un estudiante que corrige y vuelve a pedirlo.
                        previo = None
                        if opciones['encadenar'] and caso.get('anterior') in vueltas:
                            hechas = vueltas[caso['anterior']]
                            previo = (caso_por_nombre(casos, caso['anterior']), hechas[vuelta]) \
                                if len(hechas) > vuelta else None
                        vueltas[caso['nombre']].append(self.evaluar(caso, registro, previo))
        finally:
            logger.removeHandler(registro)
            logger.setLevel(nivel_anterior)
        for caso in casos:
            self.informar(caso, vueltas[caso['nombre']])

    def evaluar(self, caso, registro, previo=None):
        """Una vuelta: el resultado, o el mensaje de error si la API lo rechazó."""
        reflexion = reflexion_de_prueba(caso)
        inicio = time.monotonic()
        tokens_antes = len(registro.tokens)
        try:
            respuestas = revisar_antes_de_enviar(reflexion)
            anterior = None
            if previo and 'error' not in previo[1]:
                caso_previo, resultado_previo = previo
                anterior = evaluacion_anterior(
                    SimpleNamespace(detalle_ia=resultado_previo['detalle_ia'], relato=relato_de(caso_previo)),
                    caso['taller'],
                )
                revisar_cambios(anterior, respuestas)
            resultado = evaluar_taller(reflexion, respuestas, anterior)
        except APIException as error:
            return {'error': f'{error.status_code}: {error.detail}'}
        resultado['segundos'] = time.monotonic() - inicio
        resultado['tokens'] = sum(t or 0 for t in registro.tokens[tokens_antes:])
        return resultado

    def informar(self, caso, vueltas):
        self.stdout.write(f'\n=== {caso["nombre"]}: {caso["descripcion"]}')
        buenas = [v for v in vueltas if 'error' not in v]
        for numero, vuelta in enumerate(vueltas, start=1):
            if 'error' in vuelta:
                self.stdout.write(f'  Vuelta {numero}: {vuelta["error"]}')
                continue
            detalle = vuelta['detalle_ia']
            conservados = sum(c.get('conservado', False) for c in detalle['rubrica'])
            self.stdout.write(
                f'  Vuelta {numero}: {detalle["puntaje"]}/{detalle["puntaje_maximo"]}, '
                f'nota {detalle["nota_sugerida"]}, {vuelta["segundos"]:.1f} s, {vuelta["tokens"]} tokens'
                + (f', {conservados} criterios conservados' if conservados else '')
            )
        if not buenas:
            return

        # Niveles por criterio en cada vuelta; se marcan los que cambian.
        variaron = 0
        for posicion, criterio in enumerate(buenas[0]['detalle_ia']['rubrica']):
            niveles = [v['detalle_ia']['rubrica'][posicion]['nivel'] for v in buenas]
            cambia = len(set(niveles)) > 1
            variaron += cambia
            marca = '  ← varía' if cambia else ''
            self.stdout.write(f'    {criterio["clave"]:<22} {" ".join(map(str, niveles))}{marca}')
        total = len(buenas[0]['detalle_ia']['rubrica'])
        conteo = Counter(c['nivel'] for v in buenas for c in v['detalle_ia']['rubrica'])
        self.stdout.write(
            f'  Criterios que variaron: {variaron} de {total}. '
            f'Niveles usados: ' + ', '.join(f'{n}: {conteo[n]}' for n in sorted(conteo))
        )
        self.stdout.write('  Pistas de la vuelta 1 (pregunta / criterio):')
        for pista in buenas[0]['detalle_ia']['pistas']:
            self.stdout.write(f'    - {pista["paso"]} / {pista["criterio"]}: {pista["mensaje"]}')
