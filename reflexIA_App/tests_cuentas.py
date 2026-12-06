"""
Pruebas de cuentas y sesiones (tarea B-4).

- La cuenta de Django se crea, se renombra y se borra junto con el correo
  de la whitelist (signals.py).
- POST /api/auth/salir/ cierra la sesión.
- El token vence a las TOKEN_HORAS desde que se inició sesión.
- Tras 5 contraseñas incorrectas, el correo queda bloqueado 6 minutos.
- PATCH /api/auth/yo/ cambia el nombre propio, y nada más.
"""

from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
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


# El hash de contraseñas de Django es lento a propósito (contra la fuerza
# bruta). Estas pruebas inician sesión muchas veces, así que usan uno rápido;
# la aplicación sigue usando el normal.
@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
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


@override_settings(LOGIN_INTENTOS_MAXIMOS=5, LOGIN_BLOQUEO_MINUTOS=6)
class BloqueoDelLoginTests(SesionTestCase):
    def setUp(self):
        super().setUp()
        # Los contadores viven en la caché: se limpian para que cada prueba
        # parta de cero.
        cache.clear()
        self.addCleanup(cache.clear)

    def intentar(self, password, correo='sesion@ucen.cl'):
        return APIClient().post(
            '/api/auth/token/', {'username': correo, 'password': password}, format='json',
        )

    def test_cada_fallo_avisa_cuantos_intentos_quedan(self):
        mensajes = [self.intentar('mala').json()['mensaje'] for _ in range(4)]

        self.assertEqual(mensajes, [
            'Usuario o contraseña incorrectos. Te quedan 4 intentos antes de que tu cuenta se bloquee por 6 minutos.',
            'Usuario o contraseña incorrectos. Te quedan 3 intentos antes de que tu cuenta se bloquee por 6 minutos.',
            'Usuario o contraseña incorrectos. Te quedan 2 intentos antes de que tu cuenta se bloquee por 6 minutos.',
            'Usuario o contraseña incorrectos. Te queda 1 intento antes de que tu cuenta se bloquee por 6 minutos.',
        ])

    def test_el_quinto_fallo_bloquea_la_cuenta(self):
        for _ in range(4):
            self.intentar('mala')

        response = self.intentar('mala')

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()['error'], 'cuenta_bloqueada')
        self.assertEqual(
            response.json()['mensaje'],
            'Demasiados intentos fallidos: tu cuenta está bloqueada. Vuelve a intentarlo en 6 minutos.',
        )
        self.assertEqual(response.headers['Retry-After'], '360')

    def test_bloqueada_rechaza_incluso_la_contrasena_correcta(self):
        for _ in range(5):
            self.intentar('mala')

        response = self.intentar('clave-segura-123')

        self.assertEqual(response.status_code, 429)
        self.assertFalse(Token.objects.exists())

    def test_despues_de_6_minutos_puede_entrar(self):
        for _ in range(5):
            self.intentar('mala')

        # Se adelanta el reloj: 6 minutos y 1 segundo después.
        mas_tarde = timezone.now() + timedelta(minutes=6, seconds=1)
        with mock.patch('reflexIA_App.bloqueo_login.timezone.now', return_value=mas_tarde):
            response = self.intentar('clave-segura-123')

        self.assertEqual(response.status_code, 200)

    def test_un_login_correcto_reinicia_el_contador(self):
        for _ in range(3):
            self.intentar('mala')
        self.intentar('clave-segura-123')

        response = self.intentar('mala')

        self.assertIn('Te quedan 4 intentos', response.json()['mensaje'])

    def test_el_correo_se_cuenta_sin_mayusculas(self):
        for _ in range(4):
            self.intentar('mala', correo='Sesion@UCEN.cl')

        self.assertEqual(self.intentar('mala').status_code, 429)

    def test_el_bloqueo_de_un_correo_no_afecta_a_otro(self):
        UsuarioAutorizado.objects.create(correo='companero@ucen.cl')
        cuenta = User.objects.get(username='companero@ucen.cl')
        cuenta.set_password('otra-clave-456')
        cuenta.save()
        for _ in range(5):
            self.intentar('mala')

        self.assertEqual(self.intentar('otra-clave-456', correo='companero@ucen.cl').status_code, 200)

    def test_un_formulario_incompleto_no_cuenta_como_intento(self):
        for _ in range(5):
            APIClient().post('/api/auth/token/', {'username': 'sesion@ucen.cl'}, format='json')

        self.assertEqual(self.intentar('clave-segura-123').status_code, 200)


class NombrePropioTests(TestCase):
    """PATCH /api/auth/yo/: cada persona cambia su propio nombre ("Mi cuenta")."""

    def setUp(self):
        self.usuario = UsuarioAutorizado.objects.create(correo='ana@ucen.cl', nombre='')
        self.cliente = APIClient()
        self.cliente.force_authenticate(user=User.objects.get(username='ana@ucen.cl'))

    def cambiar(self, datos, cliente=None):
        return (cliente or self.cliente).patch('/api/auth/yo/', datos, format='json')

    def assertErrorDeNombre(self, response, mensaje):
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data['error'], 'validacion')
        self.assertEqual(response.data['campos']['nombre'], [mensaje])

    def test_cambia_el_nombre_y_responde_como_get(self):
        response = self.cambiar({'nombre': 'Ana Pérez'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, self.cliente.get('/api/auth/yo/').data)
        self.assertEqual(response.data['nombre'], 'Ana Pérez')
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.nombre, 'Ana Pérez')

    def test_quita_los_espacios_del_inicio_y_del_final(self):
        response = self.cambiar({'nombre': '  Ana Pérez  '})

        self.assertEqual(response.data['nombre'], 'Ana Pérez')

    def test_no_cambia_el_correo_el_rol_ni_el_estado(self):
        response = self.cambiar({
            'nombre': 'Ana', 'correo': 'otra@ucen.cl', 'rol': 'admin', 'estado': 'revoked',
        })

        self.assertEqual(response.status_code, 200)
        self.usuario.refresh_from_db()
        self.assertEqual(
            (self.usuario.correo, self.usuario.rol, self.usuario.estado),
            ('ana@ucen.cl', 'student', 'active'),
        )

    def test_rechaza_un_nombre_vacio(self):
        for vacio in ('', '   '):
            with self.subTest(nombre=vacio):
                self.assertErrorDeNombre(self.cambiar({'nombre': vacio}), 'Este campo no puede quedar vacío.')

    def test_sin_nombre_responde_400(self):
        self.assertErrorDeNombre(self.cambiar({}), 'Este campo es obligatorio.')

    def test_acepta_150_caracteres_y_rechaza_151(self):
        self.assertEqual(self.cambiar({'nombre': 'a' * 150}).status_code, 200)

        self.assertErrorDeNombre(
            self.cambiar({'nombre': 'a' * 151}), 'Puede tener como máximo 150 caracteres.',
        )

    def test_sin_sesion_responde_401(self):
        self.assertEqual(self.cambiar({'nombre': 'Ana'}, cliente=APIClient()).status_code, 401)

    def test_un_correo_revocado_recibe_403(self):
        self.usuario.estado = 'revoked'
        self.usuario.save()

        response = self.cambiar({'nombre': 'Ana'})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['error'], 'sin_permiso')

    def test_un_superusuario_sin_whitelist_recibe_403(self):
        cliente = APIClient()
        cliente.force_authenticate(user=User.objects.create_superuser(username='root', password=None))

        response = self.cambiar({'nombre': 'Root'}, cliente=cliente)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['error'], 'sin_permiso')
        self.assertIn('whitelist', response.data['mensaje'])

    def test_put_no_esta_permitido(self):
        response = self.cliente.put('/api/auth/yo/', {'nombre': 'Ana'}, format='json')

        self.assertEqual(response.status_code, 405)

    def test_la_api_navegable_muestra_el_formulario(self):
        response = self.cliente.get('/api/auth/yo/', HTTP_ACCEPT='text/html')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'PATCH')
