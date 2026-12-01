"""
Reglas de la nota del cuestionario del marco teórico (tarea B-Q1, DEC-15).

Son las mismas de `reflexIA/src/utils/theoryQuizGrading.ts` del frontend:
nota por aciertos con exigencia del 60 %, tope por bloque de intentos y
aprobación con 8 de 10. Son funciones puras (no leen ni escriben la base),
para probarlas por separado; el endpoint `rendir` las usa para guardar el
intento.
"""

from decimal import ROUND_HALF_UP, Decimal

from .models import IntentoCuestionario

PREGUNTAS = IntentoCuestionario.PREGUNTAS_POR_INTENTO
NOTA_MINIMA = IntentoCuestionario.NOTA_MINIMA
NOTA_MAXIMA = IntentoCuestionario.NOTA_MAXIMA
# Nota con la que se alcanza la exigencia.
NOTA_EXIGENCIA = Decimal('4.0')
# Con el 60 % de respuestas correctas se obtiene 4,0. Pendiente de
# confirmar por el equipo (PEND-01, duda D-03): si cambia, basta con esta línea.
EXIGENCIA = Decimal('0.6')
# Respuestas correctas para aprobar (RN-05).
CORRECTAS_PARA_APROBAR = 8


def _validar_correctas(correctas):
    if isinstance(correctas, bool) or not isinstance(correctas, int) or not 0 <= correctas <= PREGUNTAS:
        raise ValueError(f'Las respuestas correctas deben ser un entero entre 0 y {PREGUNTAS}.')


def _validar_numero_intento(numero_intento):
    maximo = IntentoCuestionario.MAXIMO_INTENTOS
    if isinstance(numero_intento, bool) or not isinstance(numero_intento, int) or not 1 <= numero_intento <= maximo:
        raise ValueError(f'El número de intento debe ser un entero entre 1 y {maximo}.')


def _redondear(nota):
    # A un decimal, con las mitades hacia arriba: 6,25 queda en 6,3.
    return nota.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)


def nota_maxima(numero_intento):
    """Tope de la nota según el bloque: 7,0 (intentos 1 a 3), 5,0 (4 a 6) y 4,0 (7 a 9)."""
    _validar_numero_intento(numero_intento)
    bloque = (numero_intento - 1) // IntentoCuestionario.INTENTOS_POR_BLOQUE
    topes = IntentoCuestionario.TOPES_POR_BLOQUE
    return topes[min(bloque, len(topes) - 1)]


def nota_por_aciertos(correctas):
    """Nota de 1,0 a 7,0 sin tope: 0 aciertos dan 1,0, 6 de 10 dan 4,0 y 10 de 10 dan 7,0."""
    _validar_correctas(correctas)
    proporcion = Decimal(correctas) / Decimal(PREGUNTAS)
    if proporcion < EXIGENCIA:
        nota = NOTA_MINIMA + (NOTA_EXIGENCIA - NOTA_MINIMA) * (proporcion / EXIGENCIA)
    else:
        nota = NOTA_EXIGENCIA + (NOTA_MAXIMA - NOTA_EXIGENCIA) * ((proporcion - EXIGENCIA) / (1 - EXIGENCIA))
    return _redondear(nota)


def calcular_nota(correctas, numero_intento):
    """Nota final del intento: la nota por aciertos, limitada por el tope del bloque."""
    return min(nota_por_aciertos(correctas), nota_maxima(numero_intento))


def aprueba(correctas):
    """Si las respuestas correctas alcanzan la aprobación (8 de 10)."""
    _validar_correctas(correctas)
    return correctas >= CORRECTAS_PARA_APROBAR
