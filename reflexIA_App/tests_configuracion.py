"""
Pruebas de la configuración para integrar y desplegar (tarea B-3).

- GET /api/salud/: la única ruta pública, para Render y Locust.
- CORS: solo el frontend permitido puede llamar a la API desde el navegador.

Los orígenes se fijan con override_settings, para que las pruebas no
dependan de lo que cada integrante tenga en su .env.
"""

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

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
