"""
Bloqueo del login por intentos fallidos (tarea B-4).

Sin límite, un programa podría probar miles de contraseñas por minuto. Aquí:

- Cada contraseña incorrecta para un correo suma un intento fallido, y la
  respuesta avisa cuántos le quedan antes del bloqueo.
- Al llegar a LOGIN_INTENTOS_MAXIMOS (5), el correo queda bloqueado
  LOGIN_BLOQUEO_MINUTOS (6): el login responde 429 aunque la contraseña sea
  correcta, y dice cuántos minutos faltan.
- Un login correcto borra los intentos fallidos.
- Crear una contraseña nueva con el enlace del correo borra los intentos y
  el bloqueo: quien recuperó su contraseña puede entrar de inmediato.

Se cuenta por **correo**, no por IP: en el laboratorio varios computadores
salen con la misma IP, y así un estudiante no bloquea a sus compañeros.
También se cuentan los correos que no existen, para no revelar cuáles sí.

Los contadores viven en la caché de Django (en memoria del proceso). Se
pierden al reiniciar el servidor, y si gunicorn corre con varios procesos,
cada uno lleva su cuenta. Para este proyecto basta (Render gratuito usa un
solo proceso); con más tráfico convendría una caché compartida (Redis).
"""

import math
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.exceptions import Throttled


class CuentaBloqueada(Throttled):
    """429 con el código `cuenta_bloqueada` y el tiempo que falta."""

    default_code = 'cuenta_bloqueada'

    def __init__(self, segundos):
        minutos = max(1, math.ceil(segundos / 60))
        unidad = 'minuto' if minutos == 1 else 'minutos'
        super().__init__(
            detail=(
                'Demasiados intentos fallidos: tu cuenta está bloqueada. '
                f'Vuelve a intentarlo en {minutos} {unidad}.'
            ),
        )
        # DRF lo envía en el encabezado Retry-After (segundos).
        self.wait = math.ceil(segundos)


def _normalizar(correo):
    return (correo or '').strip().lower()


def _clave_fallos(correo):
    return f'login-fallos:{_normalizar(correo)}'


def _clave_bloqueo(correo):
    return f'login-bloqueo:{_normalizar(correo)}'


def _duracion_bloqueo():
    return settings.LOGIN_BLOQUEO_MINUTOS * 60


def segundos_de_bloqueo(correo):
    """Segundos que faltan para desbloquear el correo (0 si no está bloqueado)."""
    hasta = cache.get(_clave_bloqueo(correo))
    if hasta is None:
        return 0
    return max(0, (hasta - timezone.now()).total_seconds())


def registrar_fallo(correo):
    """
    Suma un intento fallido y devuelve cuántos quedan antes del bloqueo.

    Si no queda ninguno, bloquea el correo y reinicia el contador.
    """
    clave = _clave_fallos(correo)
    fallos = cache.get(clave, 0) + 1
    restantes = settings.LOGIN_INTENTOS_MAXIMOS - fallos

    if restantes <= 0:
        duracion = _duracion_bloqueo()
        cache.set(_clave_bloqueo(correo), timezone.now() + timedelta(seconds=duracion), duracion)
        cache.delete(clave)
        return 0

    # Los fallos se olvidan si pasa el mismo tiempo del bloqueo sin otro error.
    cache.set(clave, fallos, _duracion_bloqueo())
    return restantes


def limpiar_fallos(correo):
    cache.delete(_clave_fallos(correo))


def desbloquear(correo):
    """Borra los intentos fallidos y el bloqueo del correo."""
    cache.delete_many([_clave_fallos(correo), _clave_bloqueo(correo)])


def mensaje_de_fallo(restantes):
    """'Usuario o contraseña incorrectos. Te quedan 3 intentos antes de…'"""
    intentos = 'intento' if restantes == 1 else 'intentos'
    queda = 'Te queda' if restantes == 1 else 'Te quedan'
    minutos = settings.LOGIN_BLOQUEO_MINUTOS
    return (
        f'Usuario o contraseña incorrectos. {queda} {restantes} {intentos} '
        f'antes de que tu cuenta se bloquee por {minutos} minutos.'
    )
