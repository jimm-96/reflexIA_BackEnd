"""
Escenarios de carga de la API de ReflexIA (tarea C-2).

Cada clase es un escenario de la matriz (docs/integracion-y-despliegue.md,
sección 9). Se elige uno por ejecución, por ejemplo:

    locust -f locustfile.py EstudianteConsulta --headless -u 10 -r 10 -t 1m --host http://127.0.0.1:8000

(En local, 127.0.0.1 y no localhost: ver carga/README.md.)

- E0 Salud: línea base, sin base de datos ni autenticación.
- E1 EstudianteConsulta: lecturas livianas, lo que más hace un estudiante.
- E2 EstudianteGuardaBorrador: escritura repetida de un borrador.
- E3 ProfesorRevisa: las listas que lee el panel docente.
- E4 Login: inicio de sesión con contraseña (el hash es costoso en CPU).

La contraseña de las cuentas de carga llega por la variable de entorno
LOCUST_PASSWORD: nunca se escribe en este archivo.
"""

import os

from locust import HttpUser, between, task
from locust.exception import StopUser

CORREO_ESTUDIANTE = 'carga-estudiante@ucen.cl'
CORREO_PROFESOR = 'carga-profesor@ucen.cl'


def password():
    """Contraseña de las cuentas de carga; falla con un mensaje claro si no está."""
    valor = os.environ.get('LOCUST_PASSWORD')
    if not valor:
        raise RuntimeError(
            'Falta la variable LOCUST_PASSWORD con la contraseña de las cuentas de carga.'
        )
    return valor


class ConToken(HttpUser):
    """
    Usuario que inicia sesión al empezar, como el frontend.

    El backend reutiliza el token de la cuenta mientras no venza (B-4), así
    que todos los usuarios simulados de una misma cuenta comparten la sesión
    sin cerrársela entre ellos.
    """

    abstract = True
    correo = ''

    def on_start(self):
        respuesta = self.client.post(
            '/api/auth/token/',
            json={'username': self.correo, 'password': password()},
            name='/api/auth/token/ (inicio)',
        )
        if respuesta.status_code != 200:
            # Sin sesión, el resto de las peticiones solo sumaría errores 401.
            raise StopUser()
        self.client.headers['Authorization'] = f'Token {respuesta.json()["token"]}'


class Salud(HttpUser):
    """E0: línea base sin base de datos ni autenticación."""

    wait_time = between(1, 2)

    @task
    def salud(self):
        self.client.get('/api/salud/')


class EstudianteConsulta(ConToken):
    """E1: lectura liviana, lo que más hace un estudiante."""

    wait_time = between(1, 3)
    correo = CORREO_ESTUDIANTE

    @task(3)
    def talleres(self):
        self.client.get('/api/talleres/')

    @task(2)
    def preguntas(self):
        self.client.get('/api/preguntas/')

    @task(1)
    def innovaciones(self):
        self.client.get('/api/innovaciones/?publicada=true', name='/api/innovaciones/')


class EstudianteGuardaBorrador(ConToken):
    """
    E2: escritura repetida (PATCH de un borrador; no descuenta intentos).

    Usa la reflexión que la cuenta ya tenga; si no tiene, crea una en el
    primer taller.
    """

    wait_time = between(2, 5)
    correo = CORREO_ESTUDIANTE

    def on_start(self):
        super().on_start()
        self.reflexion = self.buscar_reflexion() or self.crear_reflexion()
        if self.reflexion is None:
            raise StopUser()

    def buscar_reflexion(self):
        reflexiones = self.client.get('/api/reflexiones/', name='/api/reflexiones/ (inicio)').json()
        return reflexiones[0]['id'] if reflexiones else None

    def crear_reflexion(self):
        estudiante = self.client.get('/api/auth/yo/', name='/api/auth/yo/ (inicio)').json()['id']
        talleres = self.client.get('/api/talleres/', name='/api/talleres/ (inicio)').json()
        taller = min(talleres, key=lambda t: t['numero'])['id']
        with self.client.post(
            '/api/reflexiones/',
            json={'estudiante': estudiante, 'taller': taller},
            name='/api/reflexiones/ (inicio)',
            catch_response=True,
        ) as respuesta:
            if respuesta.status_code == 201:
                return respuesta.json()['id']
            if respuesta.status_code == 400:
                # Otro usuario simulado la creó al mismo tiempo (una reflexión
                # por taller): no es un error de la API, se usa esa.
                respuesta.success()
                return self.buscar_reflexion()
            respuesta.failure(f'No se pudo crear la reflexión: {respuesta.status_code}')
            return None

    @task
    def guardar(self):
        self.client.patch(
            f'/api/reflexiones/{self.reflexion}/',
            json={'contexto': 'Borrador de la prueba de carga'},
            name='/api/reflexiones/[id]/',
        )


class ProfesorRevisa(ConToken):
    """E3: las listas con relaciones (select_related) que lee el panel docente."""

    wait_time = between(1, 3)
    correo = CORREO_PROFESOR

    @task
    def revisar(self):
        self.client.get('/api/estudiantes/')
        self.client.get('/api/reflexiones/')
        self.client.get('/api/evaluaciones/')
        self.client.get('/api/intentos-cuestionario/')


class Login(HttpUser):
    """E4: login con contraseña (el hash de la contraseña es costoso en CPU)."""

    wait_time = between(1, 2)

    @task
    def login(self):
        self.client.post(
            '/api/auth/token/',
            json={'username': CORREO_ESTUDIANTE, 'password': password()},
        )
