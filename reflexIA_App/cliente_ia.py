"""
Llamada al proveedor de IA (Groq por defecto).

La usan "El Impulso" (impulsos_ia.py) y la revisión de datos sensibles
(datos_sensibles.py). Sirve cualquier proveedor con la API de chat de OpenAI:
se elige con `IA_API_URL` y `IA_API_KEY` (docs/ia-impulso.md).
"""

import json
import logging
import re
import time
import urllib.error
import urllib.request

from django.conf import settings
from rest_framework.exceptions import APIException

logger = logging.getLogger(__name__)

# Nombre con que el backend se presenta ante el proveedor de IA.
USER_AGENT = 'ReflexIA/1.0'


class IANoDisponible(APIException):
    status_code = 503
    default_code = 'ia_no_disponible'
    default_detail = 'La IA no está disponible en este momento. No se descontó ningún intento.'


# Clave ausente o rechazada: no se arregla reintentando y el estudiante no
# puede hacer nada, así que se le dice a quién avisar.
MENSAJE_PROBLEMA_DEL_SERVIDOR = (
    'El Impulso no está disponible por un problema del servidor. No se descontó ningún '
    'intento. Si sigue pasando, avísale a tu profesor guía.'
)


class RespuestaInvalida(Exception):
    """La IA respondió, pero no con el formato pedido."""


def cuerpo_peticion(modelo, mensajes, nombre, esquema):
    """Cuerpo de la petición de chat, pidiendo la respuesta con el esquema JSON."""
    cuerpo = {
        'model': modelo,
        'messages': mensajes,
        'temperature': 0.2,
        'max_completion_tokens': 4000,
    }
    if settings.IA_FORMATO_RESPUESTA == 'json_schema':
        cuerpo['response_format'] = {
            'type': 'json_schema',
            'json_schema': {'name': nombre, 'strict': True, 'schema': esquema},
        }
    else:
        cuerpo['response_format'] = {'type': 'json_object'}
    # Solo para modelos que razonan (gpt-oss en Groq): menos tokens y más rápido.
    if settings.IA_ESFUERZO_RAZONAMIENTO:
        cuerpo['reasoning_effort'] = settings.IA_ESFUERZO_RAZONAMIENTO
    # Misma semilla en cada llamada: menos variación sobre el mismo texto.
    if str(settings.IA_SEMILLA).strip():
        cuerpo['seed'] = int(settings.IA_SEMILLA)
    return cuerpo


def llamar_ia(mensajes, nombre, esquema, modelos):
    """
    Pide una respuesta a los `modelos`, en orden.

    Si un modelo está saturado (429), falla (5xx) o no responde a tiempo,
    prueba el siguiente. Devuelve (contenido, modelo). Lanza IANoDisponible
    si ninguno respondió, y RespuestaInvalida si la respuesta no trae el
    mensaje del modelo.
    """
    if not settings.IA_API_KEY:
        # El detalle técnico va al log; el estudiante recibe un mensaje que entiende.
        logger.error('Falta IA_API_KEY: la IA no se puede llamar.')
        raise IANoDisponible(MENSAJE_PROBLEMA_DEL_SERVIDOR)

    saturada = False
    for modelo in modelos:
        peticion = urllib.request.Request(
            settings.IA_API_URL,
            data=json.dumps(cuerpo_peticion(modelo, mensajes, nombre, esquema)).encode('utf-8'),
            headers={
                'Authorization': f'Bearer {settings.IA_API_KEY}',
                'Content-Type': 'application/json',
                # Sin un nombre propio, el firewall de Groq (Cloudflare)
                # rechaza el de Python ("Python-urllib") con 403, código 1010.
                'User-Agent': USER_AGENT,
            },
            method='POST',
        )
        inicio = time.monotonic()
        try:
            with urllib.request.urlopen(peticion, timeout=settings.IA_TIMEOUT) as respuesta:
                datos = json.loads(respuesta.read().decode('utf-8'))
        except urllib.error.HTTPError as error:
            logger.warning('La IA (%s) respondió %s', modelo, error.code)
            if error.code in (401, 403):
                logger.error('La IA rechazó la clave (%s): revisa IA_API_KEY.', error.code)
                raise IANoDisponible(MENSAJE_PROBLEMA_DEL_SERVIDOR) from error
            saturada = saturada or error.code == 429
            continue
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            logger.warning('La IA (%s) no respondió: %s', modelo, error)
            continue

        # Tokens usados: el plan gratuito limita los tokens por minuto y por día.
        uso = datos.get('usage') if isinstance(datos, dict) else None
        uso = uso if isinstance(uso, dict) else {}
        logger.info(
            'La IA (%s, %s) respondió en %.1f s: %s tokens (%s de entrada, %s de salida)',
            modelo, nombre, time.monotonic() - inicio,
            uso.get('total_tokens'), uso.get('prompt_tokens'), uso.get('completion_tokens'),
        )
        try:
            return datos['choices'][0]['message']['content'], modelo
        except (KeyError, IndexError, TypeError) as error:
            raise RespuestaInvalida('La respuesta no trae el mensaje del modelo.') from error

    if saturada:
        raise IANoDisponible(
            'La IA está recibiendo muchas solicitudes. Vuelve a intentarlo en un minuto: '
            'no se descontó ningún intento.'
        )
    raise IANoDisponible()


def leer_json(contenido):
    """Objeto JSON de la respuesta del modelo (acepta un bloque ```json)."""
    texto = (contenido or '').strip()
    if texto.startswith('```'):
        texto = re.sub(r'^```(?:json)?\s*|\s*```$', '', texto)
    try:
        datos = json.loads(texto)
    except (TypeError, json.JSONDecodeError) as error:
        raise RespuestaInvalida('No es JSON.') from error
    if not isinstance(datos, dict):
        raise RespuestaInvalida('No es un objeto JSON.')
    return datos
