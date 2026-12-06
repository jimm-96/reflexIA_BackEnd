"""
La whitelist y las cuentas de Django van juntas (tarea B-4).

Autorizar un correo (`UsuarioAutorizado`) no basta para entrar: el login
(POST /api/auth/token/) usa cuentas de Django. Estas señales mantienen las
dos cosas sincronizadas, se autorice el correo desde la API, desde /admin/
o con un fixture:

- Al **crear** un correo en la whitelist, se crea su cuenta: nombre de usuario
  y email = el correo (ya en minúsculas), **sin contraseña utilizable**.
- Al **cambiar** el correo, se renombra la cuenta: conserva su contraseña.
- Al **eliminar** el correo, se borra la cuenta (y con ella su token). Así,
  si el correo se vuelve a autorizar, no quedan contraseña ni token antiguos.

La revocación no toca la cuenta: `EstaEnWhitelist` ya rechaza a un correo
revocado, y al restaurarlo vuelve a entrar con la misma contraseña.

**Invitación por correo** (docs/correo-brevo.md). Se envía sola, después de
guardar, a una cuenta que aún no tiene contraseña, cuando el correo:

- se autoriza (uno por uno, en la carga masiva o en /admin/);
- se restablece después de estar revocado;
- se corrige (cambia la dirección): la invitación anterior fue a otra.

Un fixture (loaddata) no envía invitaciones.

Nunca se modifica, se borra ni se invita la cuenta de un superusuario o de
alguien del staff de Django: esas cuentas se administran a mano.
"""

from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .correos import invitar_y_anotar
from .cuentas import cuenta_de, es_administrada_a_mano, esta_activada, obtener_o_crear_cuenta
from .models import UsuarioAutorizado


@receiver(pre_save, sender=UsuarioAutorizado)
def recordar_valores_anteriores(sender, instance, **kwargs):
    """Guarda el correo y el estado antes del cambio, para compararlos después."""
    instance._correo_anterior, instance._estado_anterior = (
        sender.objects.filter(pk=instance.pk).values_list('correo', 'estado').first()
        if instance.pk else None
    ) or (None, None)


@receiver(post_save, sender=UsuarioAutorizado)
def crear_o_renombrar_cuenta(sender, instance, created, raw=False, **kwargs):
    correo = instance.correo
    anterior = getattr(instance, '_correo_anterior', None)

    if anterior and anterior != correo:
        cuenta_anterior = cuenta_de(anterior)
        if cuenta_anterior and not es_administrada_a_mano(cuenta_anterior):
            if cuenta_de(correo) is None:
                cuenta_anterior.username = correo
                cuenta_anterior.email = correo
                cuenta_anterior.save(update_fields=['username', 'email'])
            else:
                # Ya existe una cuenta con el correo nuevo: se usa esa, y la
                # anterior se borra para que no quede una cuenta suelta.
                cuenta_anterior.delete()

    cuenta = obtener_o_crear_cuenta(correo)

    if not raw and _debe_invitar(instance, cuenta, created):
        # Después de guardar: si el guardado falla, no sale ningún correo.
        # Fuera de una transacción (la API), se envía en este mismo momento.
        transaction.on_commit(lambda: invitar_y_anotar(instance, cuenta))


def _debe_invitar(usuario, cuenta, creado):
    if usuario.estado != 'active':
        return False
    if es_administrada_a_mano(cuenta) or esta_activada(cuenta):
        return False
    restablecido = getattr(usuario, '_estado_anterior', None) == 'revoked'
    corregido = getattr(usuario, '_correo_anterior', None) not in (None, usuario.correo)
    return creado or restablecido or corregido


@receiver(post_delete, sender=UsuarioAutorizado)
def borrar_cuenta(sender, instance, **kwargs):
    cuenta = cuenta_de(instance.correo)
    if cuenta and not es_administrada_a_mano(cuenta):
        cuenta.delete()
