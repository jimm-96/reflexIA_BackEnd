"""
Pruebas de la configuración para integrar y desplegar (tareas B-3, B-6 y B-7).

- GET /api/salud/: la única ruta pública de la API, para Render y Locust.
- GET /: la raíz presenta el servicio, sin pedir sesión.
- Login de la API navegable: sin "?next=" manda a /api/.
- CORS: solo el frontend permitido puede llamar a la API desde el navegador.
- HTTPS en producción: redirección y HSTS, salvo en /api/salud/.
- Backend de TiDB: las migraciones no ponen valor por defecto en columnas JSON.

Los orígenes se fijan con override_settings, para que las pruebas no
dependan de lo que cada integrante tenga en su .env.
"""

from django.contrib.auth import get_user_model
from django.db import connection, models
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from reflexIA_Proyect.tidb.base import DatabaseWrapper as TiDBDatabaseWrapper

FRONTEND = 'http://localhost:5173'
OTRO_ORIGEN = 'http://sitio-desconocido.com'


class SaludTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_responde_200_sin_sesion(self):
        response = self.client.get('/api/salud/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'estado': 'ok'})

    def test_un_token_invalido_no_la_hace_fallar(self):
        self.client.credentials(HTTP_AUTHORIZATION='Token token-que-no-existe')

        response = self.client.get('/api/salud/')

        self.assertEqual(response.status_code, 200)

    def test_solo_acepta_get(self):
        response = self.client.post('/api/salud/')

        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.json()['error'], 'metodo_no_permitido')

    def test_el_resto_de_la_api_sigue_pidiendo_sesion(self):
        response = self.client.get('/api/talleres/')

        self.assertEqual(response.status_code, 401)


class InicioTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_responde_200_sin_sesion_y_dice_donde_esta_la_api(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            'nombre': 'API de ReflexIA',
            'estado': 'ok',
            'api': '/api/',
            'salud': '/api/salud/',
            'admin': '/admin/',
        })

    def test_solo_acepta_get(self):
        response = self.client.post('/')

        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.json()['error'], 'metodo_no_permitido')


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class LoginNavegableTests(TestCase):
    """Login de /api-auth/login/ (API navegable): a dónde manda al entrar."""

    def setUp(self):
        get_user_model().objects.create_user(username='cuenta@ucen.cl', password='clave-segura-123')
        self.datos = {'username': 'cuenta@ucen.cl', 'password': 'clave-segura-123'}

    def test_sin_next_manda_a_la_api(self):
        response = self.client.post('/api-auth/login/', self.datos)

        self.assertRedirects(response, '/api/', fetch_redirect_response=False)

    def test_con_next_manda_a_esa_ruta(self):
        response = self.client.post('/api-auth/login/?next=/api/talleres/', self.datos)

        self.assertRedirects(response, '/api/talleres/', fetch_redirect_response=False)


@override_settings(CORS_ALLOWED_ORIGINS=[FRONTEND])
class CorsTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def consulta_previa(self, origen):
        """La petición OPTIONS que el navegador envía antes de la real (preflight)."""
        return self.client.options(
            '/api/talleres/',
            HTTP_ORIGIN=origen,
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='GET',
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS='authorization',
        )

    def test_el_frontend_permitido_recibe_el_encabezado(self):
        response = self.consulta_previa(FRONTEND)

        self.assertEqual(response.headers.get('Access-Control-Allow-Origin'), FRONTEND)

    def test_el_frontend_puede_enviar_el_token(self):
        response = self.consulta_previa(FRONTEND)

        permitidos = response.headers.get('Access-Control-Allow-Headers', '')
        self.assertIn('authorization', permitidos.lower())

    def test_otro_origen_no_recibe_el_encabezado(self):
        response = self.consulta_previa(OTRO_ORIGEN)

        self.assertNotIn('Access-Control-Allow-Origin', response.headers)

    def test_los_errores_tambien_llevan_el_encabezado(self):
        # Sin el encabezado, el navegador oculta la respuesta y el frontend no
        # podría leer el 401 para mandar al usuario a iniciar sesión.
        response = self.client.get('/api/talleres/', HTTP_ORIGIN=FRONTEND)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers.get('Access-Control-Allow-Origin'), FRONTEND)


@override_settings(SECURE_SSL_REDIRECT=True, SECURE_HSTS_SECONDS=3600)
class HttpsTests(TestCase):
    """Producción (tarea B-6): lo que Render recibe con DJANGO_DEBUG=False."""

    def setUp(self):
        self.client = APIClient()

    def por_https(self, ruta):
        # Render atiende HTTPS y avisa a Django con este encabezado.
        return self.client.get(ruta, HTTP_X_FORWARDED_PROTO='https')

    def test_por_http_redirige_a_https(self):
        response = self.client.get('/api/talleres/')

        self.assertEqual(response.status_code, 301)
        self.assertTrue(response.headers['Location'].startswith('https://'))

    def test_por_https_responde_normal_y_con_hsts(self):
        response = self.por_https('/api/talleres/')

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers.get('Strict-Transport-Security'), 'max-age=3600')

    def test_salud_responde_tambien_por_http(self):
        # El Health Check de Render la llama sin HTTPS.
        response = self.client.get('/api/salud/')

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('Strict-Transport-Security', response.headers)


class TiDBBackendTests(SimpleTestCase):
    """
    Producción (tarea B-6): TiDB rechaza `DEFAULT ('{}')` en una columna JSON
    (error 1064 en la migración 0011). Se revisa sin conectarse a TiDB.
    """

    def setUp(self):
        tidb = TiDBDatabaseWrapper({**connection.settings_dict}, 'tidb')
        self.editor = tidb.SchemaEditorClass(tidb, collect_sql=True)

    def campo(self, campo):
        campo.set_attributes_from_name('columna')
        return campo

    def test_no_pone_valor_por_defecto_en_columnas_json_ni_de_texto(self):
        for campo in (models.JSONField(default=dict), models.TextField(default='')):
            with self.subTest(campo=type(campo).__name__):
                self.assertTrue(self.editor.skip_default(self.campo(campo)))

    def test_mantiene_el_valor_por_defecto_en_las_demas_columnas(self):
        for campo in (models.CharField(max_length=10, default='a'), models.IntegerField(default=0)):
            with self.subTest(campo=type(campo).__name__):
                self.assertFalse(self.editor.skip_default(self.campo(campo)))
