"""
Rúbricas de los cuatro talleres y escala de notas.

Los criterios son los de los "Instrumentos de evaluación" de la profesora
("Taller 1" a "Taller 4", recibidos el 30-11-2026). Cada criterio se evalúa
con un nivel del 1 al 4: Inicial, Básico, Competente y Destacado.

Las preguntas de cada formulario son las del frontend
(src/views/critical-incidents/data/workshopForms.ts), en el mismo orden y
con la misma clave donde se guarda cada respuesta: los campos del relato
(`descripcion`, `actores`, `relevancia`) o `respuestas['guiding-N']`.
Si cambian allá, hay que cambiarlas aquí.

`preguntas_por_criterio` indica en qué preguntas se evidencia cada
criterio. Es una propuesta del equipo que debe validar la profesora
(docs/ia-impulso.md).

La IA solo propone el nivel de cada criterio. La nota la calcula
`nota_desde_puntaje`, y la oficial la pone siempre el profesor guía.
"""

from decimal import ROUND_HALF_UP, Decimal

NIVELES = {1: 'Inicial', 2: 'Básico', 3: 'Competente', 4: 'Destacado'}
NIVEL_MAXIMO = 4

# Escala PROVISORIA, pendiente de que la valide la profesora: sus
# instrumentos traen solo un indicador por criterio, sin texto para cada
# nivel. Se toma el indicador como el nivel Competente (lo esperado), y el
# Destacado como superarlo. Tomarlo como Destacado fue demasiado benevolente:
# en la medición del 08-12-2026, respuestas de una oración que solo lo
# enunciaban sacaron 4. Lo que separa el 3 del 2 es la evidencia del caso, no
# el largo; lo que separa el 4 del 3 es el desarrollo.
ESCALA_PROVISORIA = {
    4: 'supera el indicador porque lo desarrolla: explica por qué y relaciona varios '
       'elementos concretos del caso.',
    3: 'cumple el indicador con al menos un elemento concreto del caso (un hecho, una '
       'decisión o un dato del contexto).',
    2: 'lo cumple en parte o lo menciona en forma general, sin elementos concretos del caso.',
    1: 'no lo aborda.',
}

# Versión de los criterios, la escala de niveles y el mapa de preguntas.
# Un impulso conserva los niveles del anterior solo si es de la misma
# versión: súbela cuando cambie alguno de los tres, y las evaluaciones
# vuelven a empezar desde cero (docs/ia-impulso.md).
VERSION_RUBRICA = 1

# Exigencia de la escala: con el 60 % del puntaje máximo se obtiene un 4,0.
# Es la escala de las tablas de la profesora (talleres 1 a 3).
EXIGENCIA = Decimal('0.6')
NOTA_MINIMA = Decimal('1.0')
NOTA_APROBACION = Decimal('4.0')
NOTA_MAXIMA = Decimal('7.0')

# Prompts: el mismo criterio se repite en los talleres 1, 3 y 4.
PROMPTS = (
    'prompts',
    'Prompts utilizados',
    'Presenta un banco organizado de prompts pertinentes y realiza un análisis crítico '
    'profundo de su uso, explicando cómo facilitaron la reflexión, el análisis pedagógico '
    'y la toma de decisiones.',
)

TALLERES = {
    1: {
        'foco': (
            'Identificar: evocar una experiencia de aula significativa y describirla sin '
            'juzgarla aún. Los incidentes críticos permiten visibilizar creencias, emociones, '
            'decisiones y supuestos pedagógicos (Schön, 1998; Domingo y Gómez, 2014).'
        ),
        'preguntas': (
            ('descripcion', '¿Qué ocurrió?', ''),
            ('actores', '¿Quiénes participaron?', ''),
            ('relevancia', '¿Por qué fue significativo?', ''),
            ('guiding-4', '¿Qué emociones generó? ¿Qué sentí?', ''),
            ('guiding-5', '¿Qué querían los estudiantes?', ''),
            ('guiding-6', 'Banco de prompts y análisis crítico',
             'Prompts usados con IA y análisis crítico de su pertinencia, utilidad y aporte.'),
        ),
        'criterios': (
            ('descripcion', 'Descripción del hecho',
             'Relata el incidente crítico de manera detallada, clara y contextualizada, '
             'incorporando información relevante del entorno, secuencia de los hechos y '
             'condiciones en que ocurrió, permitiendo comprender completamente la situación '
             'pedagógica analizada.'),
            ('actores', 'Actores',
             'Identifica y caracteriza a todos los participantes del incidente, reconociendo '
             'sus roles, interacciones y características relevantes (docente, estudiantes, '
             'contexto escolar), evidenciando comprensión de cómo influyeron en la situación.'),
            ('relevancia', 'Relevancia',
             'Justifica de manera profunda la importancia del incidente, demostrando su impacto '
             'en el proceso de enseñanza-aprendizaje, su valor para el desarrollo profesional '
             'docente y su pertinencia como objeto de análisis reflexivo.'),
            ('emociones', 'Emociones',
             'Identifica, describe y analiza críticamente las propias emociones y las de los '
             'estudiantes, comprendiendo cómo estas influyeron en las decisiones pedagógicas y '
             'en el desarrollo de la situación.'),
            ('comprension', 'Comprensión de los estudiantes',
             'Interpreta las necesidades, intereses, motivaciones o intenciones de los '
             'estudiantes, analizando su comportamiento desde una perspectiva pedagógica y '
             'considerando factores contextuales, sociales y emocionales.'),
            PROMPTS,
        ),
        # Preguntas donde se evidencia cada criterio; la primera es la principal.
        'preguntas_por_criterio': {
            'descripcion': ('descripcion',),
            'actores': ('actores',),
            'relevancia': ('relevancia',),
            'emociones': ('guiding-4',),
            'comprension': ('guiding-5', 'actores'),
            'prompts': ('guiding-6',),
        },
    },
    2: {
        'foco': (
            'Analizar: pasar de la descripción a la comprensión, contrastando lo planificado con '
            'lo ocurrido e identificando causas, decisiones, contexto y creencias docentes '
            '(Schön, 1998; Domingo y Gómez, 2014).'
        ),
        'preguntas': (
            ('guiding-4', '¿Qué planifiqué?',
             '¿Qué objetivos, actividades o resultados esperaba lograr?'),
            ('guiding-5', '¿Qué ocurrió realmente?',
             '¿Qué sucedió durante la clase? ¿Qué aspectos fueron distintos a lo esperado?'),
            ('guiding-6', 'Nivel descriptivo',
             '¿Qué sucedió? ¿Cómo se desarrolló? ¿Quiénes participaron? ¿Qué evidencias lo describen?'),
            ('guiding-7', 'Nivel analítico: causas',
             '¿Por qué sucedió? Al menos dos factores que contribuyeron.'),
            ('guiding-8', 'Nivel analítico: decisiones pedagógicas',
             '¿Qué decisiones tomó? ¿Por qué? ¿Cómo influyeron en lo ocurrido?'),
            ('guiding-9', 'Nivel analítico: contexto',
             'Influencia del grupo, tiempo, espacio, recursos o características de los estudiantes.'),
            ('guiding-10', 'Nivel crítico: factores institucionales y sociales',
             '¿Qué factores institucionales, sociales o culturales ayudan a comprender la situación?'),
            ('guiding-11', 'Nivel crítico: aprendizaje de los estudiantes',
             '¿Cómo afectó al aprendizaje, la participación o las experiencias de los estudiantes?'),
            ('guiding-12', 'Nivel crítico: creencias docentes',
             '¿Qué creencias o supuestos pedagógicos estuvieron presentes?'),
            ('guiding-13', 'Reflexión de mejora',
             '¿Qué haría diferente? ¿Qué aprendizaje profesional obtiene?'),
        ),
        'criterios': (
            ('secuencia', 'Nivel descriptivo: secuencia de los hechos',
             'Organiza los hechos del incidente en una secuencia lógica (inicio–desarrollo–cierre), '
             'sin omitir información relevante.'),
            ('contexto', 'Nivel descriptivo: contexto',
             'Incorpora elementos del contexto (curso, actividad, momento de la clase) que permiten '
             'comprender claramente la situación descrita.'),
            ('causas', 'Nivel analítico: causas',
             'Explica al menos dos causas del incidente vinculándolas con decisiones pedagógicas '
             'tomadas durante la clase.'),
            ('causa_efecto', 'Nivel analítico: causas y contexto',
             'Relaciona las causas identificadas con factores del contexto (grupo, tiempo, espacio o '
             'recursos), estableciendo una relación causa–efecto.'),
            ('factor_institucional', 'Nivel crítico: factores institucionales, sociales o culturales',
             'Identifica y analiza al menos un factor institucional, social o cultural que influye '
             'en la situación pedagógica.'),
            ('impacto_aprendizaje', 'Nivel crítico: impacto en el aprendizaje',
             'Explica cómo la situación analizada impactó en el aprendizaje de los estudiantes, '
             'fundamentando su reflexión.'),
            ('planificado_ocurrido', 'Planificación vs. realidad: diferencias',
             'Describe explícitamente lo planificado y lo ocurrido, identificando al menos dos '
             'diferencias concretas entre ambos.'),
            ('causas_diferencias', 'Planificación vs. realidad: causas de las diferencias',
             'Explica las causas de las diferencias detectadas, vinculándolas con decisiones '
             'pedagógicas o condiciones del contexto.'),
            ('decisiones', 'Reflexión sobre decisiones: decisiones tomadas',
             'Identifica y explica decisiones pedagógicas tomadas durante la situación, '
             'justificando las razones de su actuación.'),
            ('mejora', 'Reflexión sobre decisiones: alternativa de mejora',
             'Propone al menos una alternativa de mejora fundamentada, cuestionando sus propias '
             'creencias o supuestos pedagógicos.'),
        ),
        'preguntas_por_criterio': {
            'secuencia': ('guiding-6', 'guiding-5'),
            'contexto': ('guiding-6', 'guiding-9'),
            'causas': ('guiding-7', 'guiding-8'),
            'causa_efecto': ('guiding-7', 'guiding-9'),
            'factor_institucional': ('guiding-10',),
            'impacto_aprendizaje': ('guiding-11',),
            'planificado_ocurrido': ('guiding-4', 'guiding-5'),
            # Ninguna pregunta lo pide directo: se apoya en las causas, las
            # decisiones y el contexto.
            'causas_diferencias': ('guiding-7', 'guiding-5', 'guiding-8', 'guiding-9'),
            'decisiones': ('guiding-8',),
            'mejora': ('guiding-13', 'guiding-12'),
        },
    },
    3: {
        'foco': (
            'Teorizar: iluminar el incidente con teoría pedagógica y con el aporte de pares o '
            'docentes, para que la reflexión no quede en el sentido común (Schön, 1998; '
            'Perrenoud, 2004; Domingo y Gómez, 2014). El mapa conceptual llega escrito, no '
            'como imagen.'
        ),
        'preguntas': (
            ('guiding-4', 'Mapa conceptual',
             'Conceptos del mapa y cómo se conectan: vincula la experiencia con 1 o 2 conceptos '
             'teóricos y explica cómo la teoría ayuda a comprender lo ocurrido.'),
            ('guiding-5', 'Aporte de pares: observación o sugerencia',
             '¿Qué observación hizo el compañero o docente? ¿Cómo mejoró la comprensión del incidente?'),
            ('guiding-6', 'Aporte de pares: lo cuestionado o complementado',
             '¿Qué aspecto fue cuestionado o complementado? ¿Modificó su interpretación? ¿Por qué?'),
            ('guiding-7', 'Aporte de pares: nueva perspectiva',
             '¿Qué nueva perspectiva surgió? ¿Cómo fortaleció la relación entre teoría y práctica?'),
            ('guiding-8', 'Reflexión final sobre los aportes de pares',
             '¿Cómo el diálogo amplió, profundizó o modificó su comprensión del incidente?'),
            ('guiding-9', 'Banco de prompts y análisis crítico',
             'Prompts usados con IA y análisis crítico de su pertinencia, utilidad y aporte.'),
        ),
        'criterios': (
            ('seleccion_teorica', 'Selección y pertinencia teórica',
             'Selecciona de manera pertinente y fundamentada autores, conceptos o teorías '
             'relevantes que explican en profundidad la situación analizada.'),
            ('teoria_practica', 'Relación teoría-práctica',
             'Vincula el incidente con conceptos teóricos de forma explicativa (no solo '
             'mencionarlos), explicando de forma crítica cómo la teoría permite comprender, '
             'reinterpretar y fundamentar la práctica docente.'),
            ('analisis_reflexivo', 'Nivel de análisis reflexivo',
             'Usa la teoría para analizar la práctica (no solo describirla), desarrollando un '
             'análisis crítico que integra teoría, práctica y toma de decisiones pedagógicas.'),
            ('organizacion_mapa', 'Organización y coherencia del mapa conceptual',
             'Estructura clara, lógica, jerárquica y coherente, con conexiones significativas '
             'entre conceptos.'),
            # Por ahora se evalúa sobre el texto (pregunta pendiente a la profesora).
            ('claridad_mapa', 'Claridad y comunicación',
             'Muy claro, sintético y bien organizado, facilitando la comprensión del análisis. '
             'El mapa llega escrito: evalúa la claridad y la síntesis del texto.'),
            ('aporte_pares', 'Integración de aporte de pares',
             'Incorpora y analiza críticamente las observaciones de sus compañeros, explicando '
             'cómo contribuyeron a revisar, complementar o profundizar su interpretación del '
             'incidente.'),
            PROMPTS,
        ),
        'preguntas_por_criterio': {
            'seleccion_teorica': ('guiding-4', 'guiding-7'),
            'teoria_practica': ('guiding-4', 'guiding-7'),
            'analisis_reflexivo': ('guiding-4', 'guiding-8'),
            'organizacion_mapa': ('guiding-4',),
            'claridad_mapa': ('guiding-4',),
            'aporte_pares': ('guiding-5', 'guiding-6', 'guiding-7', 'guiding-8'),
            'prompts': ('guiding-9',),
        },
    },
    4: {
        'foco': (
            'Transformar: diseñar una intervención pedagógica transformada (DIPT) que responda '
            '"¿qué haría diferente y por qué?", integrando lo aprendido en los talleres '
            'anteriores, la teoría y la evidencia (Schön, 1998; Perrenoud, 2004; Brevis-Yéber, '
            'Mas-Torelló y Ruiz-Bueno, 2022).'
        ),
        'preguntas': (
            ('guiding-4', 'Incidente crítico seleccionado', 'Resumen breve.'),
            ('guiding-5', 'Aprendizajes obtenidos',
             '¿Qué comprendió sobre la situación, sus decisiones y su rol docente?'),
            ('guiding-6', 'Cambios propuestos',
             'Antes: qué hacía y por qué no funcionó. Después: qué hará y por qué debería funcionar.'),
            ('guiding-7', 'Fundamentación teórica',
             'Cómo la teoría justifica las modificaciones y por qué mejorarían la enseñanza.'),
            ('guiding-8', 'Indicadores de éxito',
             'Indicadores observables y evidencias concretas de los efectos esperados.'),
            ('guiding-9', 'Reflexión sobre la transformación profesional',
             '¿Qué aprendió sobre sí como docente? ¿Qué creencias se cuestionaron?'),
            ('guiding-10', 'Matriz de transformación profesional',
             'Aspecto a mejorar, evidencia del problema, acción de mejora, fundamento teórico e '
             'indicador de éxito.'),
            ('guiding-11', 'Banco de prompts y análisis crítico',
             'Prompts usados y cómo contribuyeron al análisis, la confrontación teórica y el diseño.'),
        ),
        'criterios': (
            ('problema_solucion', 'Coherencia: relaciona problema y solución',
             'Las acciones responden directamente al incidente crítico y a los hallazgos de los '
             'talleres anteriores: relaciona explícitamente problema y solución.'),
            ('necesidades', 'Coherencia: responde a necesidades',
             'Las modificaciones responden a necesidades identificadas.'),
            ('estrategias', 'Calidad: estrategias específicas',
             'Propone estrategias específicas, concretas y pertinentes.'),
            ('aplicables', 'Calidad: aplicables al contexto',
             'Las acciones son viables y aplicables al contexto real.'),
            ('diversidad', 'Inclusión: distintas necesidades de aprendizaje',
             'La propuesta considera la diversidad de estudiantes y sus distintas necesidades de '
             'aprendizaje.'),
            ('participacion', 'Inclusión: participación activa',
             'La propuesta favorece la participación activa de todos los estudiantes.'),
            ('indicadores', 'Evaluación de la mejora: indicadores observables',
             'Incluye indicadores observables para verificar si las acciones funcionan.'),
            ('evidencias', 'Evaluación de la mejora: evidencias de aprendizaje',
             'Define evidencias de aprendizaje.'),
            ('teoria', 'Fundamentación: teoría relevante',
             'Las decisiones se sustentan en autores o marcos teóricos pertinentes.'),
            ('teoria_practica', 'Fundamentación: relaciona teoría y práctica',
             'Relaciona la teoría con la práctica propuesta.'),
            ('creencias', 'Transformación profesional: creencias cuestionadas',
             'Identifica creencias o supuestos docentes cuestionados.'),
            ('aprendizajes', 'Transformación profesional: aprendizajes',
             'Explica los aprendizajes profesionales obtenidos.'),
            ('compromisos', 'Transformación profesional: compromisos de mejora',
             'Formula compromisos concretos de mejora para su práctica futura.'),
            PROMPTS,
        ),
        # La matriz (guiding-10) resume la propuesta: se revisa en casi todos.
        'preguntas_por_criterio': {
            'problema_solucion': ('guiding-6', 'guiding-4', 'guiding-10'),
            'necesidades': ('guiding-6', 'guiding-5', 'guiding-10'),
            'estrategias': ('guiding-6', 'guiding-10'),
            'aplicables': ('guiding-6', 'guiding-10'),
            'diversidad': ('guiding-6', 'guiding-10'),
            'participacion': ('guiding-6', 'guiding-10'),
            'indicadores': ('guiding-8', 'guiding-10'),
            'evidencias': ('guiding-8', 'guiding-10'),
            'teoria': ('guiding-7', 'guiding-10'),
            'teoria_practica': ('guiding-7', 'guiding-10'),
            'creencias': ('guiding-9',),
            'aprendizajes': ('guiding-5', 'guiding-9'),
            'compromisos': ('guiding-9', 'guiding-10'),
            'prompts': ('guiding-11',),
        },
    },
}


def taller_con_rubrica(numero):
    """Datos del taller (foco, preguntas y criterios), o None si no tiene rúbrica."""
    return TALLERES.get(numero)


def preguntas_del_criterio(numero, criterio):
    """Claves de las preguntas que evalúa el criterio; la primera es la principal."""
    return TALLERES[numero]['preguntas_por_criterio'][criterio]


def puntaje_maximo(numero):
    return len(TALLERES[numero]['criterios']) * NIVEL_MAXIMO


def respuestas_del_taller(reflexion):
    """
    Lista de (clave, pregunta, guía, respuesta) del formulario del taller.

    Las preguntas del relato se leen de sus campos; las demás, de `respuestas`.
    """
    preguntas = TALLERES[reflexion.taller.numero]['preguntas']
    respuestas = reflexion.respuestas if isinstance(reflexion.respuestas, dict) else {}
    lista = []
    for clave, pregunta, guia in preguntas:
        if clave.startswith('guiding-'):
            texto = respuestas.get(clave, '')
        else:
            texto = getattr(reflexion, clave)
        lista.append((clave, pregunta, guia, texto if isinstance(texto, str) else ''))
    return lista


def normalizar(texto):
    """
    Texto para comparar versiones: sin espacios al inicio ni al final, y
    cada grupo de espacios o saltos de línea convertido en un solo espacio.
    """
    return ' '.join(texto.split()) if isinstance(texto, str) else ''


def textos_del_relato(relato, numero):
    """{clave: texto} de las preguntas del taller en la copia guardada de un impulso."""
    relato = relato if isinstance(relato, dict) else {}
    extras = relato.get('respuestas') if isinstance(relato.get('respuestas'), dict) else {}
    textos = {}
    for clave, _, _ in TALLERES[numero]['preguntas']:
        texto = extras.get(clave) if clave.startswith('guiding-') else relato.get(clave)
        textos[clave] = texto if isinstance(texto, str) else ''
    return textos


def nota_desde_puntaje(puntaje, maximo):
    """
    Nota de 1,0 a 7,0 con exigencia del 60 %, redondeada a un decimal.

    Hasta el 60 % del puntaje la nota sube de 1,0 a 4,0; desde ahí, de 4,0
    a 7,0. Reproduce las tablas de la profesora.
    """
    puntaje = Decimal(puntaje)
    maximo = Decimal(maximo)
    corte = EXIGENCIA * maximo
    if puntaje < corte:
        nota = NOTA_MINIMA + (NOTA_APROBACION - NOTA_MINIMA) * puntaje / corte
    else:
        nota = NOTA_APROBACION + (NOTA_MAXIMA - NOTA_APROBACION) * (puntaje - corte) / (maximo - corte)
    return nota.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
