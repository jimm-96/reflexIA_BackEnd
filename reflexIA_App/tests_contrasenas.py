"""
Pruebas de las contraseñas por correo (docs/correo-brevo.md).

- La invitación sale sola al autorizar, restablecer o corregir un correo,
  solo a cuentas sin contraseña y después de guardar (signals.py).
- Un envío fallido no deshace la autorización.
- /api/usuarios/ dice si cada cuenta está activada y reenvía la invitación.
- Crear la contraseña con el enlace, recuperarla y cambiarla.

Ninguna prueba envía correos de verdad: Django los guarda en `mail.outbox`.
Para simular que Brevo falla, se reemplaza el envío por uno que lanza un error.
"""

import re
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import PasswordResetTokenGenerator, default_token_generator
from django.core import mail
from django.core.cache import cache
from django.db import connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .correos import ASUNTO_INVITACION, ASUNTO_RECUPERACION
from .models import UsuarioAutorizado

User = get_user_model()

FRONTEND = 'https://frontend.ejemplo.cl'
ENLACE = re.compile(re.escape(FRONTEND) + r'/crear-contrasena\?uid=([^&\s]+)&token=([^\s"<]+)')
CLAVE = 'clave-segura-123'

# Envío que falla como si Brevo rechazara el correo.
brevo_falla = mock.patch(
    'reflexIA_App.correos.EmailMultiAlternatives.send',
    side_effect=ConnectionError('Brevo no responde'),
)


def datos_del_enlace(correo):
    """uid y token del enlace que trae un correo enviado."""
    encontrado = ENLACE.search(correo.body)
    assert encontrado, f'El correo no trae el enlace: {correo.body}'
    return {'uid': encontrado.group(1), 'token': encontrado.group(2)}


def poner_contrasena(correo):
    cuenta = User.objects.get(username=correo)
    cuenta.set_password(CLAVE)
    cuenta.save()
    return cuenta


@override_settings(FRONTEND_URL=FRONTEND)
class ContrasenasTestCase(TestCase):
    def setUp(self):
        cache.clear()  # Los límites de /auth/recuperar/ viven en la caché.

    def administrador(self):
        """Cliente de la API con la sesión de un administrador de la whitelist."""
        UsuarioAutorizado.objects.create(correo='admin@ucen.cl', rol='admin')
        cliente = APIClient()
        cliente.force_authenticate(user=poner_contrasena('admin@ucen.cl'))
        return cliente

    def assertError(self, response, status, codigo):
        """Comprueba el código HTTP y la forma {error, mensaje, campos}."""
        self.assertEqual(response.status_code, status, response.data)
        self.assertEqual(set(response.data), {'error', 'mensaje', 'campos'})
        self.assertEqual(response.data['error'], codigo)
        self.assertTrue(response.data['mensaje'])
        return response.data


# ─────────────────────────────────────────────
# Envío automático (signals.py)
# ─────────────────────────────────────────────


class InvitacionAutomaticaTests(ContrasenasTestCase):
    def autorizar(self, correo, **extra):
        with self.captureOnCommitCallbacks(execute=True):
            return UsuarioAutorizado.objects.create(correo=correo, **extra)

    def guardar(self, usuario):
        with self.captureOnCommitCallbacks(execute=True):
            usuario.save()

    def test_autorizar_un_correo_envia_la_invitacion(self):
        usuario = self.autorizar('nueva@ucen.cl')

        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, ['nueva@ucen.cl'])
        self.assertEqual(correo.subject, ASUNTO_INVITACION)
        self.assertEqual(correo.reply_to, ['reflexia.devs@gmail.com'])
        self.assertIn('72 horas', correo.body)
        # El enlace va en el texto y en el HTML (sin "&amp;" en el texto).
        enlace = ENLACE.search(correo.body).group(0)
        self.assertIn(enlace.replace('&', '&amp;'), correo.alternatives[0].content)
        self.assertEqual(usuario.invitacion, {'enviada': True})

    def test_no_sale_ningun_correo_si_el_guardado_falla(self):
        with self.captureOnCommitCallbacks(execute=True):
            try:
                with transaction.atomic():
                    UsuarioAutorizado.objects.create(correo='fallida@ucen.cl')
                    raise RuntimeError('El guardado falla después de crear el registro')
            except RuntimeError:
                pass

        self.assertEqual(mail.outbox, [])
        self.assertFalse(UsuarioAutorizado.objects.filter(correo='fallida@ucen.cl').exists())

    def test_un_envio_fallido_no_deshace_la_autorizacion(self):
        with brevo_falla, self.assertLogs('reflexIA_App.correos', level='ERROR'):
            usuario = self.autorizar('pendiente@ucen.cl')

        self.assertTrue(UsuarioAutorizado.objects.filter(correo='pendiente@ucen.cl').exists())
        self.assertFalse(User.objects.get(username='pendiente@ucen.cl').has_usable_password())
        self.assertFalse(usuario.invitacion['enviada'])
        self.assertEqual(usuario.invitacion['error'], 'correo_no_enviado')

    def test_no_invita_a_una_cuenta_que_ya_tiene_contrasena(self):
        User.objects.create_user(username='antigua@ucen.cl', email='antigua@ucen.cl', password=CLAVE)

        self.autorizar('antigua@ucen.cl')

        self.assertEqual(mail.outbox, [])

    def test_no_invita_a_un_superusuario(self):
        User.objects.create_superuser(username='jefe@ucen.cl', email='jefe@ucen.cl', password=None)

        self.autorizar('jefe@ucen.cl')

        self.assertEqual(mail.outbox, [])

    def test_autorizar_un_correo_ya_revocado_no_invita(self):
        self.autorizar('revocada@ucen.cl', estado='revoked')

        self.assertEqual(mail.outbox, [])

    def test_editar_sin_cambiar_el_correo_ni_el_estado_no_invita(self):
        usuario = UsuarioAutorizado.objects.create(correo='edita@ucen.cl')

        usuario.rol = 'teacher'
        self.guardar(usuario)

        self.assertEqual(mail.outbox, [])

    def test_restablecer_un_correo_revocado_invita_si_nunca_creo_su_contrasena(self):
        usuario = UsuarioAutorizado.objects.create(correo='vuelve@ucen.cl', estado='revoked')

        usuario.estado = 'active'
        self.guardar(usuario)

        self.assertEqual([correo.to for correo in mail.outbox], [['vuelve@ucen.cl']])

    def test_restablecer_no_invita_si_ya_creo_su_contrasena(self):
        usuario = UsuarioAutorizado.objects.create(correo='vuelve@ucen.cl', estado='revoked')
        poner_contrasena('vuelve@ucen.cl')

        usuario.estado = 'active'
        self.guardar(usuario)

        self.assertEqual(mail.outbox, [])

    def test_corregir_el_correo_invita_a_la_direccion_nueva(self):
        usuario = UsuarioAutorizado.objects.create(correo='mal-escrito@ucen.cl')

        usuario.correo = 'bien-escrito@ucen.cl'
        self.guardar(usuario)

        self.assertEqual([correo.to for correo in mail.outbox], [['bien-escrito@ucen.cl']])

    def test_un_fixture_no_invita(self):
        with self.captureOnCommitCallbacks(execute=True):
            # Así guarda loaddata: con todos los campos y raw=True.
            UsuarioAutorizado(correo='fixture@ucen.cl', fecha_registro=timezone.now()).save_base(raw=True)

        self.assertEqual(mail.outbox, [])


@override_settings(FRONTEND_URL=FRONTEND)
class InvitacionEnLaApiTests(TransactionTestCase):
    """
    La respuesta de /api/usuarios/ dice si la invitación salió.

    Usa TransactionTestCase: como en el servidor, cada guardado se confirma
    de inmediato y el correo sale antes de armar la respuesta. Con TestCase
    toda la prueba corre en una transacción y el correo saldría al final.
    """

    def setUp(self):
        administrador = User.objects.create_superuser(username='root', password=None)
        self.cliente = APIClient()
        self.cliente.force_authenticate(user=administrador)

    def test_autorizar_responde_que_la_invitacion_salio(self):
        response = self.cliente.post('/api/usuarios/', {'correo': 'nueva@ucen.cl'}, format='json')

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['invitacion'], {'enviada': True})
        self.assertFalse(response.data['cuenta_activada'])
        self.assertEqual(len(mail.outbox), 1)

    def test_si_el_envio_falla_se_autoriza_igual_y_responde_el_error(self):
        with brevo_falla, self.assertLogs('reflexIA_App.correos', level='ERROR'):
            response = self.cliente.post('/api/usuarios/', {'correo': 'nueva@ucen.cl'}, format='json')

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            set(response.data['invitacion']), {'enviada', 'error', 'mensaje', 'campos'},
        )
        self.assertFalse(response.data['invitacion']['enviada'])
        self.assertEqual(response.data['invitacion']['error'], 'correo_no_enviado')
        self.assertTrue(UsuarioAutorizado.objects.filter(correo='nueva@ucen.cl').exists())

    def test_la_carga_masiva_envia_un_correo_por_peticion(self):
        # Como el frontend: un POST por correo.
        for correo in ('uno@ucen.cl', 'dos@ucen.cl', 'tres@ucen.cl'):
            response = self.cliente.post('/api/usuarios/', {'correo': correo}, format='json')
            self.assertEqual(response.data['invitacion'], {'enviada': True})

        self.assertEqual(len(mail.outbox), 3)

    def test_restablecer_por_patch_responde_la_invitacion(self):
        usuario = UsuarioAutorizado.objects.create(correo='vuelve@ucen.cl', estado='revoked')

        response = self.cliente.patch(
            f'/api/usuarios/{usuario.pk}/', {'estado': 'active', 'fecha_revocacion': None}, format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['invitacion'], {'enviada': True})

    def test_editar_otra_cosa_responde_invitacion_null(self):
        usuario = UsuarioAutorizado.objects.create(correo='edita@ucen.cl')
        mail.outbox.clear()

        response = self.cliente.patch(f'/api/usuarios/{usuario.pk}/', {'rol': 'teacher'}, format='json')

        self.assertIsNone(response.data['invitacion'])
        self.assertEqual(mail.outbox, [])


# ─────────────────────────────────────────────
# /api/usuarios/: cuenta activada y reenvío
# ─────────────────────────────────────────────


class CuentaActivadaTests(ContrasenasTestCase):
    def test_la_lista_dice_que_cuentas_estan_activadas(self):
        cliente = self.administrador()
        UsuarioAutorizado.objects.create(correo='pendiente@ucen.cl')
        UsuarioAutorizado.objects.create(correo='activa@ucen.cl')
        poner_contrasena('activa@ucen.cl')

        response = cliente.get('/api/usuarios/')

        activadas = {usuario['correo']: usuario['cuenta_activada'] for usuario in response.data}
        self.assertEqual(activadas, {'admin@ucen.cl': True, 'activa@ucen.cl': True, 'pendiente@ucen.cl': False})
        self.assertTrue(all(usuario['invitacion'] is None for usuario in response.data))

    def test_la_lista_no_hace_una_consulta_por_correo(self):
        cliente = self.administrador()
        cliente.get('/api/usuarios/')  # Primera llamada: carga lo que queda en caché.

        with CaptureQueriesContext(connection) as con_un_correo:
            cliente.get('/api/usuarios/')
        for numero in range(5):
            UsuarioAutorizado.objects.create(correo=f'correo{numero}@ucen.cl')
        with CaptureQueriesContext(connection) as con_seis_correos:
            cliente.get('/api/usuarios/')

        self.assertEqual(len(con_seis_correos), len(con_un_correo))

    def test_cuenta_activada_es_de_solo_lectura(self):
        cliente = self.administrador()
        usuario = UsuarioAutorizado.objects.create(correo='pendiente@ucen.cl')

        response = cliente.patch(f'/api/usuarios/{usuario.pk}/', {'cuenta_activada': True}, format='json')

        self.assertFalse(response.data['cuenta_activada'])
        self.assertFalse(User.objects.get(username='pendiente@ucen.cl').has_usable_password())


class ReenviarInvitacionTests(ContrasenasTestCase):
    def setUp(self):
        super().setUp()
        self.cliente = self.administrador()
        self.usuario = UsuarioAutorizado.objects.create(correo='pendiente@ucen.cl')

    def reenviar(self, cliente=None):
        return (cliente or self.cliente).post(f'/api/usuarios/{self.usuario.pk}/invitar/')

    def test_reenvia_la_invitacion_a_una_cuenta_pendiente(self):
        response = self.reenviar()

        self.assertEqual(response.status_code, 200)
        self.assertEqual([correo.to for correo in mail.outbox], [['pendiente@ucen.cl']])
        self.assertEqual(mail.outbox[0].subject, ASUNTO_INVITACION)

    def test_rechaza_una_cuenta_que_ya_creo_su_contrasena(self):
        poner_contrasena('pendiente@ucen.cl')

        self.assertError(self.reenviar(), 409, 'cuenta_activada')
        self.assertEqual(mail.outbox, [])

    def test_rechaza_un_correo_revocado(self):
        self.usuario.estado = 'revoked'
        self.usuario.save()

        self.assertError(self.reenviar(), 409, 'acceso_revocado')
        self.assertEqual(mail.outbox, [])

    def test_si_brevo_falla_responde_503(self):
        with brevo_falla, self.assertLogs('reflexIA_App.views', level='ERROR'):
            self.assertError(self.reenviar(), 503, 'correo_no_enviado')

    def test_solo_el_administrador_puede_reenviar(self):
        for rol in ('student', 'teacher'):
            with self.subTest(rol=rol):
                correo = f'{rol}@ucen.cl'
                UsuarioAutorizado.objects.create(correo=correo, rol=rol)
                cliente = APIClient()
                cliente.force_authenticate(user=poner_contrasena(correo))

                self.assertError(self.reenviar(cliente), 403, 'sin_permiso')
        self.assertEqual(mail.outbox, [])

    def test_sin_sesion_responde_401(self):
        self.assertError(self.reenviar(APIClient()), 401, 'no_autenticado')


# ─────────────────────────────────────────────
# POST /api/auth/crear-contrasena/
# ─────────────────────────────────────────────


class CrearContrasenaTests(ContrasenasTestCase):
    def setUp(self):
        super().setUp()
        UsuarioAutorizado.objects.create(correo='nueva@ucen.cl')
        self.cuenta = User.objects.get(username='nueva@ucen.cl')
        self.enlace = {
            'uid': urlsafe_base64_encode(force_bytes(self.cuenta.pk)),
            'token': default_token_generator.make_token(self.cuenta),
        }

    def crear(self, password=CLAVE, **cambios):
        return APIClient().post(
            '/api/auth/crear-contrasena/', {**self.enlace, 'password': password, **cambios}, format='json',
        )

    def test_crea_la_contrasena_y_puede_iniciar_sesion(self):
        response = self.crear()

        self.assertEqual(response.status_code, 200)
        login = APIClient().post(
            '/api/auth/token/', {'username': 'nueva@ucen.cl', 'password': CLAVE}, format='json',
        )
        self.assertEqual(login.status_code, 200)

    def test_sirve_con_el_enlace_del_correo_de_invitacion(self):
        usuario = UsuarioAutorizado.objects.get(correo='nueva@ucen.cl')
        self.administrador().post(f'/api/usuarios/{usuario.pk}/invitar/')

        response = self.crear(**datos_del_enlace(mail.outbox[0]))

        self.assertEqual(response.status_code, 200)

    def test_el_enlace_sirve_una_sola_vez(self):
        self.crear()

        self.assertError(self.crear(password='otra-clave-segura-456'), 400, 'enlace_invalido')

    def test_el_enlace_vence_a_las_72_horas(self):
        despues = PasswordResetTokenGenerator()._now() + timedelta(hours=72, minutes=1)
        with mock.patch.object(PasswordResetTokenGenerator, '_now', return_value=despues):
            self.assertError(self.crear(), 400, 'enlace_invalido')

    def test_antes_de_las_72_horas_el_enlace_sirve(self):
        antes = PasswordResetTokenGenerator()._now() + timedelta(hours=71)
        with mock.patch.object(PasswordResetTokenGenerator, '_now', return_value=antes):
            self.assertEqual(self.crear().status_code, 200)

    def test_un_enlace_alterado_no_sirve(self):
        for cambios in ({'token': 'token-inventado'}, {'uid': 'no-es-base64'}, {'uid': urlsafe_base64_encode(b'999')}):
            with self.subTest(cambios=cambios):
                self.assertError(self.crear(**cambios), 400, 'enlace_invalido')

    def test_rechaza_una_contrasena_debil(self):
        for debil in ('1234', '12345678', 'password', 'nueva@ucen.cl'):
            with self.subTest(password=debil):
                datos = self.assertError(self.crear(password=debil), 400, 'validacion')
                self.assertIn('password', datos['campos'])
        self.cuenta.refresh_from_db()
        self.assertFalse(self.cuenta.has_usable_password())

    def test_faltan_datos(self):
        response = APIClient().post('/api/auth/crear-contrasena/', {}, format='json')

        datos = self.assertError(response, 400, 'validacion')
        self.assertEqual(set(datos['campos']), {'uid', 'token', 'password'})

    def bloquear_login(self):
        """Cinco contraseñas incorrectas: el correo queda bloqueado."""
        for _ in range(5):
            self.iniciar_sesion('no-es-la-clave')
        self.assertEqual(self.iniciar_sesion(CLAVE).status_code, 429)

    def iniciar_sesion(self, password):
        return APIClient().post(
            '/api/auth/token/', {'username': 'nueva@ucen.cl', 'password': password}, format='json',
        )

    def test_desbloquea_el_login_al_crear_la_contrasena(self):
        self.bloquear_login()

        self.assertEqual(self.crear().status_code, 200)

        self.assertEqual(self.iniciar_sesion(CLAVE).status_code, 200)

    def test_un_enlace_invalido_no_desbloquea_el_login(self):
        self.bloquear_login()

        self.assertError(self.crear(token='token-inventado'), 400, 'enlace_invalido')

        self.assertEqual(self.iniciar_sesion(CLAVE).status_code, 429)

    def test_cierra_las_sesiones_abiertas(self):
        Token.objects.create(user=self.cuenta)

        self.crear()

        self.assertFalse(Token.objects.filter(user=self.cuenta).exists())

    def test_no_sirve_para_un_superusuario(self):
        jefe = User.objects.create_superuser(username='jefe', email='jefe@ucen.cl', password=None)
        enlace = {
            'uid': urlsafe_base64_encode(force_bytes(jefe.pk)),
            'token': default_token_generator.make_token(jefe),
        }

        self.assertError(self.crear(**enlace), 400, 'enlace_invalido')

    def test_un_token_de_sesion_vencido_no_la_bloquea(self):
        # Es pública: no revisa el encabezado Authorization.
        cliente = APIClient()
        cliente.credentials(HTTP_AUTHORIZATION='Token token-que-no-existe')

        response = cliente.post(
            '/api/auth/crear-contrasena/', {**self.enlace, 'password': CLAVE}, format='json',
        )

        self.assertEqual(response.status_code, 200)


# ─────────────────────────────────────────────
# POST /api/auth/recuperar/
# ─────────────────────────────────────────────


class RecuperarContrasenaTests(ContrasenasTestCase):
    def recuperar(self, correo, cliente=None):
        return (cliente or APIClient()).post('/api/auth/recuperar/', {'correo': correo}, format='json')

    def test_envia_el_enlace_a_una_cuenta_activada(self):
        UsuarioAutorizado.objects.create(correo='activa@ucen.cl')
        poner_contrasena('activa@ucen.cl')

        response = self.recuperar('activa@ucen.cl')

        self.assertEqual(response.status_code, 200)
        self.assertEqual([correo.to for correo in mail.outbox], [['activa@ucen.cl']])
        self.assertEqual(mail.outbox[0].subject, ASUNTO_RECUPERACION)

    def test_el_enlace_permite_crear_una_nueva_contrasena(self):
        UsuarioAutorizado.objects.create(correo='activa@ucen.cl')
        poner_contrasena('activa@ucen.cl')
        self.recuperar('activa@ucen.cl')

        response = APIClient().post(
            '/api/auth/crear-contrasena/',
            {**datos_del_enlace(mail.outbox[0]), 'password': 'otra-clave-segura-456'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(User.objects.get(username='activa@ucen.cl').check_password('otra-clave-segura-456'))

    def test_a_una_cuenta_pendiente_le_envia_la_invitacion(self):
        UsuarioAutorizado.objects.create(correo='pendiente@ucen.cl')

        self.recuperar('pendiente@ucen.cl')

        self.assertEqual(mail.outbox[0].subject, ASUNTO_INVITACION)

    def test_responde_lo_mismo_exista_o_no_el_correo(self):
        UsuarioAutorizado.objects.create(correo='activa@ucen.cl')
        poner_contrasena('activa@ucen.cl')
        UsuarioAutorizado.objects.create(correo='revocada@ucen.cl', estado='revoked')
        poner_contrasena('revocada@ucen.cl')

        existe = self.recuperar('activa@ucen.cl')
        for correo in ('no-existe@ucen.cl', 'revocada@ucen.cl', 'otro@gmail.com'):
            with self.subTest(correo=correo):
                response = self.recuperar(correo)
                self.assertEqual(response.status_code, existe.status_code)
                self.assertEqual(response.data, existe.data)
        # Solo el correo activo recibió el enlace.
        self.assertEqual([correo.to for correo in mail.outbox], [['activa@ucen.cl']])

    def test_no_envia_a_una_cuenta_administrada_a_mano(self):
        User.objects.create_superuser(username='jefe@ucen.cl', email='jefe@ucen.cl', password=CLAVE)
        UsuarioAutorizado.objects.create(correo='jefe@ucen.cl', rol='admin')

        self.recuperar('jefe@ucen.cl')

        self.assertEqual(mail.outbox, [])

    def test_un_envio_fallido_responde_lo_mismo(self):
        UsuarioAutorizado.objects.create(correo='activa@ucen.cl')
        poner_contrasena('activa@ucen.cl')
        normal = self.recuperar('otra@ucen.cl')

        with brevo_falla, self.assertLogs('reflexIA_App.views', level='ERROR'):
            response = self.recuperar('activa@ucen.cl')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, normal.data)

    def test_el_correo_se_busca_sin_mayusculas(self):
        UsuarioAutorizado.objects.create(correo='activa@ucen.cl')
        poner_contrasena('activa@ucen.cl')

        self.recuperar('  ACTIVA@UCEN.CL ')

        self.assertEqual([correo.to for correo in mail.outbox], [['activa@ucen.cl']])

    def test_un_correo_mal_escrito_responde_400(self):
        datos = self.assertError(self.recuperar('no-es-un-correo'), 400, 'validacion')
        self.assertIn('correo', datos['campos'])

    def test_limite_de_3_por_hora_para_un_correo(self):
        for _ in range(3):
            self.assertEqual(self.recuperar('alguien@ucen.cl').status_code, 200)

        response = self.recuperar('alguien@ucen.cl')

        self.assertError(response, 429, 'demasiadas_peticiones')
        self.assertIn('Retry-After', response)
        # Otro correo todavía puede pedirlo.
        self.assertEqual(self.recuperar('otro@ucen.cl').status_code, 200)

    def test_limite_de_10_por_hora_desde_una_ip(self):
        for numero in range(10):
            self.assertEqual(self.recuperar(f'correo{numero}@ucen.cl').status_code, 200)

        self.assertError(self.recuperar('correo10@ucen.cl'), 429, 'demasiadas_peticiones')


# ─────────────────────────────────────────────
# POST /api/auth/cambiar-contrasena/
# ─────────────────────────────────────────────


class CambiarContrasenaTests(ContrasenasTestCase):
    def setUp(self):
        super().setUp()
        self.usuario = UsuarioAutorizado.objects.create(correo='activa@ucen.cl')
        self.cuenta = poner_contrasena('activa@ucen.cl')
        self.token = Token.objects.create(user=self.cuenta)

    def cliente_con(self, token):
        cliente = APIClient()
        cliente.credentials(HTTP_AUTHORIZATION=f'Token {token}')
        return cliente

    def cambiar(self, actual=CLAVE, nueva='otra-clave-segura-456', cliente=None):
        return (cliente or self.cliente_con(self.token.key)).post(
            '/api/auth/cambiar-contrasena/',
            {'password_actual': actual, 'password_nueva': nueva},
            format='json',
        )

    def test_cambia_la_contrasena_y_entrega_un_token_nuevo(self):
        response = self.cambiar()

        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response.data['token'], self.token.key)
        self.assertIn('vence', response.data)
        self.cuenta.refresh_from_db()
        self.assertTrue(self.cuenta.check_password('otra-clave-segura-456'))
        # El token anterior ya no sirve; el nuevo sí.
        self.assertEqual(self.cliente_con(self.token.key).get('/api/auth/yo/').status_code, 401)
        self.assertEqual(self.cliente_con(response.data['token']).get('/api/auth/yo/').status_code, 200)

    def test_rechaza_si_la_contrasena_actual_es_incorrecta(self):
        datos = self.assertError(self.cambiar(actual='no-es-esta'), 400, 'validacion')

        self.assertIn('password_actual', datos['campos'])
        self.cuenta.refresh_from_db()
        self.assertTrue(self.cuenta.check_password(CLAVE))

    def test_rechaza_una_contrasena_nueva_debil(self):
        datos = self.assertError(self.cambiar(nueva='12345678'), 400, 'validacion')

        self.assertIn('password_nueva', datos['campos'])

    def test_sin_sesion_responde_401(self):
        self.assertError(self.cambiar(cliente=APIClient()), 401, 'no_autenticado')

    def test_un_correo_revocado_no_puede_cambiarla(self):
        self.usuario.estado = 'revoked'
        self.usuario.save()

        self.assertError(self.cambiar(), 403, 'sin_permiso')
