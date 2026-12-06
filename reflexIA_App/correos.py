"""
Correos de contraseña: invitación y recuperación (docs/correo-brevo.md).

Los dos llevan el mismo enlace al frontend:

    <FRONTEND_URL>/crear-contrasena?uid=<uid>&token=<token>

donde la persona escribe su contraseña (POST /api/auth/crear-contrasena/).

El token es el de Django (`default_token_generator`): no se guarda en la
base, vence a los PASSWORD_RESET_TIMEOUT segundos (72 horas) y sirve una
sola vez, porque deja de valer apenas cambia la contraseña. También deja de
valer si la persona inicia sesión o si cambia su correo.

Los correos salen por Brevo (settings.MAILERS). Llevan solo el enlace, sin
nombres ni otros datos personales (limitación 6 de docs/correo-brevo.md).
"""

import logging
from email.utils import parseaddr

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.exceptions import APIException

logger = logging.getLogger(__name__)

ASUNTO_INVITACION = 'Crea tu contraseña de ReflexIA'
ASUNTO_RECUPERACION = 'Crea una nueva contraseña de ReflexIA'

MENSAJE_INVITACION_NO_ENVIADA = (
    'No se pudo enviar la invitación. La cuenta quedó con la invitación '
    'pendiente: vuelve a intentarlo más tarde con "Reenviar invitación".'
)


# ─────────────────────────────────────────────
# Errores de la API (formato de docs/errores.md)
# ─────────────────────────────────────────────


class EnlaceInvalido(APIException):
    status_code = 400
    default_code = 'enlace_invalido'
    default_detail = (
        'El enlace no es válido, ya se usó o venció. Pide uno nuevo con '
        '"¿Olvidaste tu contraseña?" en el inicio de sesión.'
    )


class CuentaYaActivada(APIException):
    status_code = 409
    default_code = 'cuenta_activada'
    default_detail = (
        'Esta cuenta ya creó su contraseña: no necesita invitación. Si la '
        'olvidó, puede recuperarla desde el inicio de sesión.'
    )


class AccesoRevocado(APIException):
    status_code = 409
    default_code = 'acceso_revocado'
    default_detail = (
        'El acceso de este correo está revocado. Restablécelo para enviarle la invitación.'
    )


class CorreoNoEnviado(APIException):
    status_code = 503
    default_code = 'correo_no_enviado'
    default_detail = MENSAJE_INVITACION_NO_ENVIADA


# ─────────────────────────────────────────────
# Enlace y envío
# ─────────────────────────────────────────────


def enlace_para_contrasena(cuenta):
    """Enlace del frontend para que la cuenta cree su contraseña."""
    uid = urlsafe_base64_encode(force_bytes(cuenta.pk))
    token = default_token_generator.make_token(cuenta)
    return f'{settings.FRONTEND_URL}/crear-contrasena?uid={uid}&token={token}'


def _enviar(cuenta, plantilla, asunto):
    """Arma el correo (texto y HTML) con el enlace y lo envía. Lanza el error si falla."""
    contexto = {
        'enlace': enlace_para_contrasena(cuenta),
        'horas': settings.PASSWORD_RESET_TIMEOUT // 3600,
    }
    correo = EmailMultiAlternatives(
        subject=asunto,
        body=render_to_string(f'correos/{plantilla}.txt', contexto),
        to=[cuenta.email or cuenta.username],
        # Brevo reemplaza el remitente Gmail por una dirección suya
        # (limitación 1): así las respuestas llegan igual a la cuenta del proyecto.
        reply_to=[parseaddr(settings.DEFAULT_FROM_EMAIL)[1]],
    )
    correo.attach_alternative(render_to_string(f'correos/{plantilla}.html', contexto), 'text/html')
    correo.send()


def enviar_invitacion(cuenta):
    """Correo para que una cuenta nueva cree su contraseña."""
    _enviar(cuenta, 'invitacion', ASUNTO_INVITACION)


def enviar_recuperacion(cuenta):
    """Correo para que una cuenta que olvidó su contraseña cree otra."""
    _enviar(cuenta, 'recuperacion', ASUNTO_RECUPERACION)


def invitar_y_anotar(usuario, cuenta):
    """
    Envía la invitación de un correo recién autorizado y anota el resultado.

    Lo llama signals.py después de guardar la autorización. Nunca lanza un
    error: un envío fallido no deshace la autorización, la cuenta queda con
    la invitación pendiente (regla 2 de docs/correo-brevo.md).

    El resultado queda en `usuario.invitacion`, y la respuesta de
    /api/usuarios/ lo muestra en el campo `invitacion`.
    """
    try:
        enviar_invitacion(cuenta)
    except Exception:
        # Cualquier falla (Brevo rechaza, sin clave, sin conexión) deja la
        # invitación pendiente. El detalle queda en el log de Render.
        logger.exception('No se pudo enviar la invitación al usuario autorizado %s', usuario.pk)
        usuario.invitacion = {
            'enviada': False,
            'error': CorreoNoEnviado.default_code,
            'mensaje': MENSAJE_INVITACION_NO_ENVIADA,
            'campos': {},
        }
    else:
        usuario.invitacion = {'enviada': True}
