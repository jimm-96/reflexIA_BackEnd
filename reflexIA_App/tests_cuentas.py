"""
Pruebas de cuentas y sesiones (tarea B-4).

Parte 2: la cuenta de Django se crea, se renombra y se borra junto con el
correo de la whitelist (signals.py).
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import UsuarioAutorizado

User = get_user_model()


class CuentaConLaWhitelistTests(TestCase):
    def test_autorizar_un_correo_crea_su_cuenta_sin_contrasena(self):
        UsuarioAutorizado.objects.create(correo='nueva@ucen.cl')

        cuenta = User.objects.get(username='nueva@ucen.cl')
        self.assertEqual(cuenta.email, 'nueva@ucen.cl')
        self.assertFalse(cuenta.has_usable_password())

    def test_autorizar_desde_la_api_tambien_crea_la_cuenta(self):
        administrador = User.objects.create_superuser(username='root', password=None)
        cliente = APIClient()
        cliente.force_authenticate(user=administrador)

        response = cliente.post('/api/usuarios/', {'correo': 'API@UCEN.cl'}, format='json')

        self.assertEqual(response.status_code, 201)
        # Siempre en minúsculas, igual que el correo de la whitelist.
        self.assertTrue(User.objects.filter(username='api@ucen.cl').exists())

    def test_una_cuenta_que_ya_existia_conserva_su_contrasena(self):
        cuenta = User.objects.create_user(username='antigua@ucen.cl', password='clave-segura-123')

        UsuarioAutorizado.objects.create(correo='antigua@ucen.cl')

        self.assertEqual(User.objects.filter(username='antigua@ucen.cl').count(), 1)
        cuenta.refresh_from_db()
        self.assertTrue(cuenta.check_password('clave-segura-123'))

    def test_editar_sin_cambiar_el_correo_no_toca_la_cuenta(self):
        usuario = UsuarioAutorizado.objects.create(correo='edita@ucen.cl')
        cuenta = User.objects.get(username='edita@ucen.cl')
        cuenta.set_password('clave-segura-123')
        cuenta.save()

        usuario.rol = 'teacher'
        usuario.save()

        cuenta.refresh_from_db()
        self.assertTrue(cuenta.check_password('clave-segura-123'))

    def test_cambiar_el_correo_renombra_la_cuenta(self):
        usuario = UsuarioAutorizado.objects.create(correo='vieja@ucen.cl')
        cuenta = User.objects.get(username='vieja@ucen.cl')
        cuenta.set_password('clave-segura-123')
        cuenta.save()

        usuario.correo = 'nueva@ucen.cl'
        usuario.save()

        cuenta.refresh_from_db()
        self.assertEqual(cuenta.username, 'nueva@ucen.cl')
        self.assertEqual(cuenta.email, 'nueva@ucen.cl')
        self.assertTrue(cuenta.check_password('clave-segura-123'))
        self.assertFalse(User.objects.filter(username='vieja@ucen.cl').exists())

    def test_revocar_no_borra_la_cuenta(self):
        usuario = UsuarioAutorizado.objects.create(correo='revocada@ucen.cl')

        usuario.estado = 'revoked'
        usuario.save()

        self.assertTrue(User.objects.filter(username='revocada@ucen.cl').exists())

    def test_eliminar_el_correo_borra_la_cuenta_y_su_token(self):
        usuario = UsuarioAutorizado.objects.create(correo='borrar@ucen.cl')
        cuenta = User.objects.get(username='borrar@ucen.cl')
        Token.objects.create(user=cuenta)

        usuario.delete()

        self.assertFalse(User.objects.filter(username='borrar@ucen.cl').exists())
        self.assertFalse(Token.objects.filter(user_id=cuenta.id).exists())

    def test_nunca_borra_la_cuenta_de_un_superusuario(self):
        User.objects.create_superuser(username='jefe@ucen.cl', email='jefe@ucen.cl', password=None)
        usuario = UsuarioAutorizado.objects.create(correo='jefe@ucen.cl', rol='admin')

        usuario.delete()

        self.assertTrue(User.objects.filter(username='jefe@ucen.cl').exists())
