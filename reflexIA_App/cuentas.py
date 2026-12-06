"""
Cuentas de Django de la whitelist.

Cada correo de la whitelist (`UsuarioAutorizado`) tiene una cuenta de
Django con el correo como nombre de usuario (signals.py). Estas funciones
las usan las señales, los correos de contraseña y las vistas.

Una cuenta está **activada** cuando ya tiene una contraseña usable: la
persona la creó con el enlace del correo, o un superusuario se la puso en
/admin/. Mientras no la tenga, su invitación está pendiente.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import UNUSABLE_PASSWORD_PREFIX
from django.db.models import Exists, OuterRef


def cuenta_de(correo):
    """La cuenta de Django de un correo de la whitelist, o None."""
    return get_user_model().objects.filter(username=correo).first()


def obtener_o_crear_cuenta(correo):
    """La cuenta del correo; si no existe, la crea sin contraseña utilizable."""
    cuenta = cuenta_de(correo)
    if cuenta is None:
        cuenta = get_user_model()(username=correo, email=correo)
        cuenta.set_unusable_password()
        cuenta.save()
    return cuenta


def es_administrada_a_mano(cuenta):
    """Las cuentas de superusuario o staff se administran en /admin/, nunca por correo."""
    return cuenta.is_superuser or cuenta.is_staff


def esta_activada(cuenta):
    """True si la cuenta ya tiene una contraseña con la que puede entrar."""
    return cuenta is not None and cuenta.has_usable_password()


def anotar_cuenta_activada(queryset):
    """
    Agrega `tiene_contrasena` a cada correo de la whitelist en una sola consulta.

    Sin esto, listar la whitelist haría una consulta por correo para saber
    si su cuenta está activada. Equivale a `esta_activada`: Django marca
    las contraseñas inutilizables con el prefijo "!".
    """
    cuentas_activadas = get_user_model().objects.filter(
        username=OuterRef('correo'),
    ).exclude(password__startswith=UNUSABLE_PASSWORD_PREFIX)
    return queryset.annotate(tiene_contrasena=Exists(cuentas_activadas))
