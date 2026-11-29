"""
La whitelist y las cuentas de Django van juntas (tarea B-4).

Autorizar un correo (`UsuarioAutorizado`) no basta para entrar: el login
(POST /api/auth/token/) usa cuentas de Django. Estas señales mantienen las
dos cosas sincronizadas, se autorice el correo desde la API, desde /admin/
o con un fixture:

- Al **crear** un correo en la whitelist, se crea su cuenta: nombre de usuario
  y email = el correo (ya en minúsculas), **sin contraseña utilizable**. La
  contraseña la define el administrador en /admin/ → Usuarios, hasta que
  exista la activación por correo (CAM-05).
- Al **cambiar** el correo, se renombra la cuenta: conserva su contraseña.
- Al **eliminar** el correo, se borra la cuenta (y con ella su token). Así,
  si el correo se vuelve a autorizar, no quedan contraseña ni token antiguos.

La revocación no toca la cuenta: `EstaEnWhitelist` ya rechaza a un correo
revocado, y al restaurarlo vuelve a entrar con la misma contraseña.

Nunca se modifica ni se borra la cuenta de un superusuario o de alguien del
staff de Django: esas cuentas se administran a mano.
"""

from django.contrib.auth import get_user_model
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .models import UsuarioAutorizado


def _cuenta(correo):
    return get_user_model().objects.filter(username=correo).first()


def _es_administrada_a_mano(cuenta):
    return cuenta.is_superuser or cuenta.is_staff


@receiver(pre_save, sender=UsuarioAutorizado)
def recordar_correo_anterior(sender, instance, **kwargs):
    """Guarda el correo antes del cambio, para renombrar la cuenta después."""
    instance._correo_anterior = (
        sender.objects.filter(pk=instance.pk).values_list('correo', flat=True).first()
        if instance.pk else None
    )


@receiver(post_save, sender=UsuarioAutorizado)
def crear_o_renombrar_cuenta(sender, instance, **kwargs):
    correo = instance.correo
    anterior = getattr(instance, '_correo_anterior', None)

    if anterior and anterior != correo:
        cuenta_anterior = _cuenta(anterior)
        if cuenta_anterior and not _es_administrada_a_mano(cuenta_anterior):
            if _cuenta(correo) is None:
                cuenta_anterior.username = correo
                cuenta_anterior.email = correo
                cuenta_anterior.save(update_fields=['username', 'email'])
                return
            # Ya existe una cuenta con el correo nuevo: se usa esa, y la
            # anterior se borra para que no quede una cuenta suelta.
            cuenta_anterior.delete()

    if _cuenta(correo) is None:
        cuenta = get_user_model()(username=correo, email=correo)
        cuenta.set_unusable_password()
        cuenta.save()


@receiver(post_delete, sender=UsuarioAutorizado)
def borrar_cuenta(sender, instance, **kwargs):
    cuenta = _cuenta(instance.correo)
    if cuenta and not _es_administrada_a_mano(cuenta):
        cuenta.delete()
