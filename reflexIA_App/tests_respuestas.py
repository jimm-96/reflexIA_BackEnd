"""
Pruebas de las respuestas de los formularios de cada taller (tarea B-10):
el campo `respuestas` de /api/reflexiones/.

Revisan que se guarden y se lean, que guardar no descuente intentos, quién
puede verlas y los límites que acepta la API.
"""

from .models import Reflexion, Retroalimentacion
from .tests_permisos import PermisosTestCase

RESPUESTAS = {'guiding-4': 'Lo que planifiqué', 'guiding-5': 'Lo que ocurrió'}


class RespuestasTestCase(PermisosTestCase):
    def crear(self, **cambios):
        datos = {'estudiante': self.estudiante.pk, 'taller': self.taller.pk}
        datos.update(cambios)
        return self.cliente(self.estudiante).post('/api/reflexiones/', datos, format='json')

    def modificar(self, pk, datos, usuario=None):
        cliente = self.cliente(usuario or self.estudiante)
        return cliente.patch(f'/api/reflexiones/{pk}/', datos, format='json')


class GuardarRespuestasTests(RespuestasTestCase):
    def test_se_guardan_y_se_leen(self):
        creada = self.crear(respuestas=RESPUESTAS)

        self.assertEqual(creada.status_code, 201, creada.data)
        leida = self.cliente(self.estudiante).get(f'/api/reflexiones/{creada.data["id"]}/')
        self.assertEqual(leida.data['respuestas'], RESPUESTAS)

    def test_sin_respuestas_queda_un_objeto_vacio(self):
        creada = self.crear(contexto='Aula')

        self.assertEqual(creada.data['respuestas'], {})

    def test_modificar_otro_campo_las_conserva(self):
        pk = self.crear(respuestas=RESPUESTAS).data['id']

        response = self.modificar(pk, {'descripcion': 'Hecho'})

        self.assertEqual(response.data['respuestas'], RESPUESTAS)

    def test_enviar_respuestas_nuevas_reemplaza_las_anteriores(self):
        pk = self.crear(respuestas=RESPUESTAS).data['id']

        response = self.modificar(pk, {'respuestas': {'guiding-4': ''}})

        self.assertEqual(response.data['respuestas'], {'guiding-4': ''})

    def test_guardar_no_descuenta_intentos(self):
        pk = self.crear(respuestas=RESPUESTAS).data['id']

        self.modificar(pk, {'respuestas': {'guiding-4': 'Otra versión'}})

        self.assertEqual(Reflexion.objects.get(pk=pk).intentos_usados, 0)

    def test_el_impulso_guarda_una_copia(self):
        pk = self.crear(respuestas=RESPUESTAS).data['id']
        impulso = {'propuesta_ia': 'Buen inicio.', 'detalle_ia': {'pistas': []}}

        response = self.cliente(self.estudiante).post(
            f'/api/reflexiones/{pk}/impulsos/', impulso, format='json',
        )
        self.modificar(pk, {'respuestas': {'guiding-4': 'Texto cambiado después'}})

        self.assertEqual(response.status_code, 201, response.data)
        guardada = Retroalimentacion.objects.get(reflexion_id=pk)
        self.assertEqual(guardada.relato['respuestas'], RESPUESTAS)


class RespuestasPermisosTests(RespuestasTestCase):
    def setUp(self):
        super().setUp()
        self.pk = self.crear(respuestas=RESPUESTAS).data['id']

    def test_el_profesor_las_lee(self):
        response = self.cliente(self.profesor).get(f'/api/reflexiones/{self.pk}/')

        self.assertEqual(response.data['respuestas'], RESPUESTAS)

    def test_otro_estudiante_no_las_ve_ni_las_cambia(self):
        cliente = self.cliente(self.otro_estudiante)

        self.assertEqual(cliente.get(f'/api/reflexiones/{self.pk}/').status_code, 404)
        cambio = self.modificar(self.pk, {'respuestas': {}}, usuario=self.otro_estudiante)
        self.assertEqual(cambio.status_code, 404)
        self.assertEqual(Reflexion.objects.get(pk=self.pk).respuestas, RESPUESTAS)


class ValidarRespuestasTests(RespuestasTestCase):
    def rechaza(self, respuestas):
        response = self.crear(respuestas=respuestas)

        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn('respuestas', response.data['campos'])
        self.assertFalse(Reflexion.objects.exists())

    def test_rechaza_una_lista(self):
        self.rechaza(['una respuesta'])

    def test_rechaza_valores_que_no_son_texto(self):
        self.rechaza({'guiding-4': {'otro': 'objeto'}})

    def test_rechaza_demasiadas_respuestas(self):
        self.rechaza({f'guiding-{numero}': 'x' for numero in range(31)})

    def test_rechaza_una_clave_demasiado_larga(self):
        self.rechaza({'g' * 61: 'x'})

    def test_rechaza_un_texto_demasiado_largo(self):
        self.rechaza({'guiding-4': 'x' * 12001})
