import json
import re
import urllib.error
import urllib.request

from django.conf import settings


PASOS = ('contexto', 'descripcion', 'actores', 'relevancia')

RAG_POR_TALLER = {
    1: (
        'Taller 1 - ¿Qué ocurrió? Relata el hecho con objetividad. '
        'Profundiza contexto, secuencia, actores y significado formativo.'
    ),
    2: (
        'Taller 2 - Marco de análisis. Vincula el incidente con valores, normas '
        'pedagógicas y marcos teóricos sin sustituir el juicio del estudiante.'
    ),
    3: (
        'Taller 3 - Reflexión crítica. Examina causas, decisiones propias y '
        'alternativas posibles con apoyo pedagógico explícito.'
    ),
    4: (
        'Taller 4 - Innovación pedagógica. Propone mejoras factibles y evalúa '
        'sus efectos esperados en el aprendizaje.'
    ),
}

RAG_GENERAL = (
    'El ciclo reflexivo de Dewey, Schön y Tripp orienta describir, analizar, '
    'interpretar y proyectar una acción docente. Las orientaciones deben ser '
    'preguntas abiertas o indicaciones generales, nunca redactar ni corregir '
    'el texto del estudiante. No se deben incluir datos personales.'
)


class ImpulsoIAError(Exception):
    pass


def detectar_datos_sensibles(texto):
    """Detecta identificadores evidentes antes de enviar texto a un proveedor externo."""
    texto = texto or ''
    patrones = (
        r'\b\d{7,8}[-\d][0-9kK]\b',
        r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}',
        r'(?<!\d)(?:\+?56\s*)?(?:9\d{8}|(?:2|3|4|5|6|7)\d{7})(?!\d)',
        r'\b(?:colegio|escuela|liceo|universidad|instituto)\s+[A-Za-zÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ .-]{2,}',
        r'\b(?:señor|senor|señora|senora|don|doña|dona)\s+[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ-]+',
    )
    if any(re.search(patron, texto, re.IGNORECASE) for patron in patrones):
        return True
    return False


def contexto_pedagogico(numero_taller):
    return f'{RAG_GENERAL}\n{RAG_POR_TALLER.get(numero_taller, RAG_POR_TALLER[1])}'


def _extraer_json(texto):
    texto = texto.strip()
    if texto.startswith('```'):
        texto = re.sub(r'^```(?:json)?\s*', '', texto, flags=re.I)
        texto = re.sub(r'\s*```$', '', texto)
    return json.loads(texto)


def _validar_respuesta(data):
    if not isinstance(data, dict):
        raise ImpulsoIAError('El modelo devolvió una respuesta que no es un objeto JSON.')
    comentarios = data.get('comentario_general')
    pistas = data.get('pistas')
    if not isinstance(comentarios, str) or not comentarios.strip():
        raise ImpulsoIAError('El modelo no incluyó un comentario general válido.')
    if not isinstance(pistas, list) or len(pistas) > 30:
        raise ImpulsoIAError('El modelo no incluyó una lista válida de pistas.')

    validadas = []
    for pista in pistas:
        if not isinstance(pista, dict):
            raise ImpulsoIAError('Una pista tiene un formato inválido.')
        paso = pista.get('paso')
        mensaje = pista.get('mensaje')
        id_pista = pista.get('id')
        if paso not in PASOS or not isinstance(mensaje, str) or not mensaje.strip():
            raise ImpulsoIAError('Una pista contiene un paso o mensaje inválido.')
        if len(mensaje) > 1000:
            raise ImpulsoIAError('Una pista excede el largo permitido.')
        if not isinstance(id_pista, str) or not id_pista or len(id_pista) > 60:
            id_pista = f'{paso}-{len(validadas) + 1}'
        validadas.append({'id': id_pista, 'paso': paso, 'mensaje': mensaje.strip()})

    return {'comentario_general': comentarios.strip(), 'pistas': validadas}


def generar_impulso(reflexion):
    api_key = getattr(settings, 'OPENROUTER_API_KEY', '').strip()
    if not api_key:
        raise ImpulsoIAError(
            'La IA generativa no está configurada en el servidor (OPENROUTER_API_KEY).'
        )

    if detectar_datos_sensibles(
        ' '.join((
            reflexion.contexto,
            reflexion.descripcion,
            reflexion.actores,
            reflexion.relevancia,
            json.dumps(reflexion.respuestas, ensure_ascii=False),
        ))
    ):
        raise ImpulsoIAError(
            'El relato contiene datos personales detectados. Anonimiza el texto antes de pedir el impulso.'
        )

    relato = {
        'contexto': reflexion.contexto,
        'descripcion': reflexion.descripcion,
        'actores': reflexion.actores,
        'relevancia': reflexion.relevancia,
        'respuestas': reflexion.respuestas,
    }
    prompt = (
        'Actúa como tutor pedagógico de práctica profesional docente. '
        'Genera orientaciones formativas en español. '
        'Nunca redactes ni completes el texto del incidente ni copies fragmentos. '
        'Usa preguntas abiertas e indicaciones generales de máximo 1000 caracteres cada una. '
        'Devuelve solo JSON válido con esta forma: '
        '{"comentario_general":"...","pistas":[{"id":"...","paso":"contexto|descripcion|actores|relevancia","mensaje":"..."}]}.\n\n'
        f'Contexto pedagógico recuperado:\n{contexto_pedagogico(reflexion.taller.numero)}\n\n'
        f'Relato anonimizado del estudiante:\n{json.dumps(relato, ensure_ascii=False)}'
    )

    body = json.dumps({
        'model': getattr(settings, 'OPENROUTER_MODEL', 'openai/gpt-4o-mini'),
        'messages': [
            {'role': 'system', 'content': 'Solo respondes JSON válido, sin markdown ni texto adicional.'},
            {'role': 'user', 'content': prompt},
        ],
        'temperature': 0.2,
        'max_tokens': 1200,
    }).encode('utf-8')

    request = urllib.request.Request(
        'https://openrouter.ai/api/v1/chat/completions',
        data=body,
        headers={
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
            'HTTP-Referer': getattr(settings, 'OPENROUTER_APP_URL', ''),
            'X-Title': 'ReflexIA',
        },
        method='POST',
    )

    try:
        with urllib.request.urlopen(request, timeout=getattr(settings, 'OPENROUTER_TIMEOUT', 7)) as response:
            payload = json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as error:
        raise ImpulsoIAError(f'OpenRouter rechazó la solicitud ({error.code}).') from error
    except urllib.error.URLError as error:
        raise ImpulsoIAError('OpenRouter no respondió a tiempo o no hay conexión.') from error
    except TimeoutError as error:
        raise ImpulsoIAError('OpenRouter excedió el tiempo máximo de respuesta.') from error

    try:
        contenido = payload['choices'][0]['message']['content']
        return _validar_respuesta(_extraer_json(contenido))
    except (KeyError, IndexError, json.JSONDecodeError, TypeError) as error:
        raise ImpulsoIAError('La respuesta de OpenRouter no tuvo el formato esperado.') from error
