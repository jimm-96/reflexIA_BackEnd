"""
Pruebas del comando `medir_impulsos` (management/commands/medir_impulsos.py).

La IA se simula: ninguna prueba llama a un proveedor real.
"""

import io
import json
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from .cliente_ia import IANoDisponible
from .management.commands.medir_impulsos import ARCHIVO_CASOS, reflexion_de_prueba
from .rubricas import TALLERES
from .tests_impulsos import respuesta_ia

LLAMAR = 'reflexIA_App.impulsos_ia.llamar_ia'


def medir(*argumentos):
    salida = io.StringIO()
    call_command('medir_impulsos', *argumentos, '--pausa', '0', stdout=salida)
    return salida.getvalue()


@override_settings(IA_MODELOS=['modelo-principal', 'modelo-respaldo'])
class MedirImpulsosTests(TestCase):
    def test_los_casos_usan_las_preguntas_de_su_taller(self):
        casos = json.loads(ARCHIVO_CASOS.read_text(encoding='utf-8'))['casos']
        for caso in casos:
            with self.subTest(caso=caso['nombre']):
                pasos = {clave for clave, _, _ in TALLERES[caso['taller']]['preguntas']}
                self.assertEqual(set(caso['respuestas']), pasos)

    def test_sin_confirmar_no_llama_a_la_ia(self):
        with mock.patch(LLAMAR) as llamar:
            salida = medir('--casos', 't2-v1,t2-v2', '--veces', '3')

        llamar.assert_not_called()
        self.assertIn('2 casos × 3 vueltas = 6 llamadas a modelo-principal', salida)
        self.assertIn('Agrega --confirmar', salida)

    def test_marca_los_criterios_que_varian(self):
        niveles = [3] * 10
        otra = [3] * 10
        otra[6] = 2  # planificado_ocurrido
        respuestas = [(respuesta_ia(2, niveles=niveles), 'm'), (respuesta_ia(2, niveles=otra), 'm')]

        with mock.patch(LLAMAR, side_effect=respuestas) as llamar:
            salida = medir('--casos', 't2-v1', '--veces', '2', '--confirmar')

        self.assertEqual(llamar.call_count, 2)
        # Un solo modelo, sin respaldo.
        self.assertEqual(llamar.call_args.args[3], ['modelo-principal'])
        self.assertIn('planificado_ocurrido   3 2  ← varía', salida)
        self.assertIn('secuencia              3 3\n', salida)
        self.assertIn('Criterios que variaron: 1 de 10', salida)

    def test_informa_un_error_sin_detener_la_medicion(self):
        with mock.patch(LLAMAR, side_effect=[IANoDisponible('Saturada.'), (respuesta_ia(2), 'm')]):
            salida = medir('--casos', 't2-v1', '--veces', '2', '--confirmar')

        self.assertIn('Vuelta 1: 503: Saturada.', salida)
        self.assertIn('Vuelta 2: 30/40', salida)

    def test_encadenar_usa_la_version_anterior_como_impulso_previo(self):
        # t2-v2 solo cambia guiding-7 respecto de t2-v1.
        with mock.patch(LLAMAR, side_effect=[(respuesta_ia(2), 'm'), (respuesta_ia(2), 'm')]) as llamar:
            salida = medir('--casos', 't2-v1,t2-v2', '--veces', '1', '--encadenar', '--confirmar')

        segunda = llamar.call_args_list[1].args[2]
        evaluados = segunda['properties']['criterios']['items']['properties']['criterio']['enum']
        self.assertEqual(evaluados, ['causas', 'causa_efecto', 'causas_diferencias'])
        self.assertIn('7 criterios conservados', salida)

    def test_rechaza_un_caso_desconocido(self):
        with self.assertRaisesMessage(CommandError, 'Casos desconocidos: otro'):
            medir('--casos', 'otro')

    def test_arma_la_reflexion_sin_guardarla(self):
        caso = {'taller': 1, 'respuestas': {'descripcion': 'Hecho', 'guiding-4': 'Emociones'}}

        reflexion = reflexion_de_prueba(caso)

        self.assertIsNone(reflexion.pk)
        self.assertEqual(reflexion.descripcion, 'Hecho')
        self.assertEqual(reflexion.respuestas, {'guiding-4': 'Emociones'})
