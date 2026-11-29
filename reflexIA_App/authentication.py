"""
Tokens con vencimiento (tarea B-4).

El token de DRF no vence nunca: si alguien deja la sesión abierta en un
computador compartido, o se copia el token, sirve para siempre. Aquí se
rechazan los tokens más antiguos que TOKEN_HORAS (en settings.py, 2 horas
por defecto), contadas desde que se inició sesión.

Un token vencido se borra y responde 401 con el código `sesion_vencida`.
El login (IniciarSesionView) entrega entonces un token nuevo.
"""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed


class SesionVencida(AuthenticationFailed):
    """
    El token existe, pero pasó su plazo.

    Tiene un código propio (`sesion_vencida`, en exceptions.py) para que el
    frontend pueda decir "tu sesión venció" y mandar al login, en vez de un
    error genérico.
    """

    default_detail = 'Tu sesión venció. Vuelve a iniciar sesión.'
    default_code = 'sesion_vencida'


def vencimiento(token):
    """Fecha y hora en que vence el token."""
    return token.created + timedelta(hours=settings.TOKEN_HORAS)


def esta_vencido(token):
    return timezone.now() >= vencimiento(token)


class TokenConVencimiento(TokenAuthentication):
    """`Authorization: Token <token>`, igual que antes, pero con plazo."""

    def authenticate_credentials(self, key):
        usuario, token = super().authenticate_credentials(key)
        if esta_vencido(token):
            token.delete()
            raise SesionVencida()
        return usuario, token
