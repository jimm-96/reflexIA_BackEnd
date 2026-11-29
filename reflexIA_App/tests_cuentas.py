"""
Pruebas de cuentas y sesiones (tarea B-4).

- La cuenta de Django se crea, se renombra y se borra junto con el correo
  de la whitelist (signals.py).
- POST /api/auth/salir/ cierra la sesión.
- El token vence a las TOKEN_HORAS desde que se inició sesión.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime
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


class SesionTestCase(TestCase):
    """Un profesor con contraseña, y métodos para iniciar sesión."""

    def setUp(self):
        self.usuario = UsuarioAutorizado.objects.create(correo='sesion@ucen.cl', rol='teacher')
        cuenta = User.objects.get(username='sesion@ucen.cl')
        cuenta.set_password('clave-segura-123')
        cuenta.save()

    def iniciar_sesion(self):
        response = APIClient().post(
            '/api/auth/token/',
            {'username': 'sesion@ucen.cl', 'password': 'clave-segura-123'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        return response.data['token']

    def cliente_con(self, token):
        cliente = APIClient()
        cliente.credentials(HTTP_AUTHORIZATION=f'Token {token}')
        return cliente


class CerrarSesionTests(SesionTestCase):
    def test_salir_borra_el_token(self):
        token = self.iniciar_sesion()

        response = self.cliente_con(token).post('/api/auth/salir/')

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Token.objects.filter(key=token).exists())

    def test_despues_de_salir_el_token_responde_401(self):
        token = self.iniciar_sesion()
        self.cliente_con(token).post('/api/auth/salir/')

        response = self.cliente_con(token).get('/api/talleres/')

        self.assertEqual(response.status_code, 401)

    def test_al_volver_a_entrar_recibe_un_token_nuevo(self):
        token = self.iniciar_sesion()
        self.cliente_con(token).post('/api/auth/salir/')

        nuevo = self.iniciar_sesion()

        self.assertNotEqual(nuevo, token)
        self.assertEqual(self.cliente_con(nuevo).get('/api/talleres/').status_code, 200)

    def test_un_correo_revocado_tambien_puede_salir(self):
        token = self.iniciar_sesion()
        self.usuario.estado = 'revoked'
        self.usuario.save()

        response = self.cliente_con(token).post('/api/auth/salir/')

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Token.objects.filter(key=token).exists())

    def test_sin_sesion_responde_401(self):
        self.assertEqual(APIClient().post('/api/auth/salir/').status_code, 401)

    def test_solo_acepta_post(self):
        token = self.iniciar_sesion()

        self.assertEqual(self.cliente_con(token).get('/api/auth/salir/').status_code, 405)


@override_settings(TOKEN_HORAS=2)
class VencimientoTests(SesionTestCase):
    def envejecer(self, token, horas, minutos=0):
        """Hace como si el token se hubiera creado hace `horas`."""
        Token.objects.filter(key=token).update(
            created=timezone.now() - timedelta(hours=horas, minutes=minutos),
        )

    def test_el_login_dice_cuando_vence(self):
        response = APIClient().post(
            '/api/auth/token/',
            {'username': 'sesion@ucen.cl', 'password': 'clave-segura-123'},
            format='json',
        )

        vence = parse_datetime(response.json()['vence'])
        esperado = timezone.now() + timedelta(hours=2)
        self.assertLess(abs((vence - esperado).total_seconds()), 60)

    def test_antes_del_plazo_el_token_funciona(self):
        token = self.iniciar_sesion()
        self.envejecer(token, horas=1, minutos=59)

        self.assertEqual(self.cliente_con(token).get('/api/talleres/').status_code, 200)

    def test_un_token_vencido_responde_401_con_sesion_vencida(self):
        token = self.iniciar_sesion()
        self.envejecer(token, horas=2)

        response = self.cliente_con(token).get('/api/talleres/')

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['error'], 'sesion_vencida')
        self.assertEqual(response.json()['mensaje'], 'Tu sesión venció. Vuelve a iniciar sesión.')
        self.assertFalse(Token.objects.filter(key=token).exists())

    def test_el_login_reemplaza_un_token_vencido(self):
        token = self.iniciar_sesion()
        self.envejecer(token, horas=3)

        nuevo = self.iniciar_sesion()

        self.assertNotEqual(nuevo, token)
        self.assertEqual(self.cliente_con(nuevo).get('/api/talleres/').status_code, 200)

    def test_el_login_reutiliza_un_token_vigente(self):
        # Iniciar sesión en otro equipo no cierra la sesión del primero.
        self.assertEqual(self.iniciar_sesion(), self.iniciar_sesion())

    @override_settings(TOKEN_HORAS=5)
    def test_el_plazo_se_configura_con_token_horas(self):
        token = self.iniciar_sesion()
        self.envejecer(token, horas=4)

        self.assertEqual(self.cliente_con(token).get('/api/talleres/').status_code, 200)
