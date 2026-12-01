"""
Pruebas de rendir el cuestionario en el servidor (tarea B-Q1).

- RendirCuestionarioSerializerTests: valida lo que envía el estudiante
  (10 preguntas distintas y activas, y alternativas de su pregunta).
- Rendir*Tests: POST /api/intentos-cuestionario/rendir/ (corrección, nota,
  número de intento, límites y quién puede rendir).
"""

from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Alternativa, IntentoCuestionario, PreguntaTeorica
from .serializers import RendirCuestionarioSerializer
from .tests_permisos import PermisosTestCase


def crear_pregunta(numero, activa=True):
    """Crea una pregunta con 4 alternativas; la primera es la correcta."""
    pregunta = PreguntaTeorica.objects.create(enunciado=f'Pregunta {numero}', activa=activa)
    for letra in 'abcd':
        Alternativa.objects.create(
            pregunta=pregunta,
            texto=f'Alternativa {letra}',
            es_correcta=(letra == 'a'),
        )
    return pregunta


class RendirCuestionarioSerializerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.preguntas = [crear_pregunta(n) for n in range(1, 12)]
        cls.inactiva = crear_pregunta(99, activa=False)

    def respuestas(self, preguntas=None):
        """Una respuesta por pregunta, eligiendo la primera alternativa."""
        preguntas = self.preguntas[:10] if preguntas is None else preguntas
        return [
            {'pregunta': p.pk, 'alternativa': p.alternativas.first().pk}
            for p in preguntas
        ]

    def validar(self, datos):
        serializer = RendirCuestionarioSerializer(data=datos)
        return serializer.is_valid(), serializer

    def test_acepta_diez_respuestas_validas(self):
        valido, serializer = self.validar({'respuestas': self.respuestas()})
        self.assertTrue(valido, serializer.errors)
        self.assertEqual(len(serializer.validated_data['respuestas']), 10)
        self.assertFalse(serializer.validated_data['tiempo_agotado'])

    def test_acepta_preguntas_sin_responder(self):
        respuestas = self.respuestas()
        respuestas[0]['alternativa'] = None
        del respuestas[1]['alternativa']
        valido, serializer = self.validar({'respuestas': respuestas, 'tiempo_agotado': True})
        self.assertTrue(valido, serializer.errors)
        datos = serializer.validated_data
        self.assertIsNone(datos['respuestas'][0]['alternativa'])
        self.assertIsNone(datos['respuestas'][1]['alternativa'])
        self.assertTrue(datos['tiempo_agotado'])

    def test_exige_exactamente_diez_respuestas(self):
        for cantidad in (0, 9, 11):
            with self.subTest(cantidad=cantidad):
                datos = {'respuestas': self.respuestas(self.preguntas[:cantidad])}
                valido, serializer = self.validar(datos)
                self.assertFalse(valido)
                self.assertIn('respuestas', serializer.errors)

    def test_exige_el_campo_respuestas(self):
        valido, serializer = self.validar({'tiempo_agotado': False})
        self.assertFalse(valido)
        self.assertIn('respuestas', serializer.errors)

    def test_rechaza_preguntas_repetidas(self):
        respuestas = self.respuestas()
        respuestas[9] = respuestas[0]
        valido, serializer = self.validar({'respuestas': respuestas})
        self.assertFalse(valido)
        self.assertEqual(
            serializer.errors['respuestas'], ['Las preguntas no pueden repetirse.']
        )

    def test_rechaza_pregunta_inactiva(self):
        preguntas = self.preguntas[:9] + [self.inactiva]
        valido, serializer = self.validar({'respuestas': self.respuestas(preguntas)})
        self.assertFalse(valido)
        self.assertIn('pregunta', serializer.errors['respuestas'][9])

    def test_rechaza_pregunta_inexistente(self):
        respuestas = self.respuestas()
        respuestas[0]['pregunta'] = 99999
        valido, serializer = self.validar({'respuestas': respuestas})
        self.assertFalse(valido)
        self.assertIn('pregunta', serializer.errors['respuestas'][0])

    def test_rechaza_alternativa_de_otra_pregunta(self):
        respuestas = self.respuestas()
        respuestas[0]['alternativa'] = respuestas[1]['alternativa']
        valido, serializer = self.validar({'respuestas': respuestas})
        self.assertFalse(valido)
        self.assertEqual(
            serializer.errors['respuestas'][0]['alternativa'],
            ['La alternativa no pertenece a la pregunta.'],
        )


# ─────────────────────────────────────────────
# POST /api/intentos-cuestionario/rendir/
# ─────────────────────────────────────────────

ENDPOINT = '/api/intentos-cuestionario/rendir/'


class RendirTestCase(PermisosTestCase):
    def setUp(self):
        super().setUp()
        self.preguntas = [crear_pregunta(n) for n in range(1, 11)]

    def envio(self, correctas=10, tiempo_agotado=False, sin_responder=0):
        """
        Envío con `correctas` respuestas correctas; de las demás, las primeras
        `sin_responder` van sin alternativa y el resto con una incorrecta.
        """
        respuestas = []
        for indice, pregunta in enumerate(self.preguntas):
            if indice < correctas:
                alternativa = pregunta.alternativas.get(es_correcta=True).pk
            elif indice < correctas + sin_responder:
                alternativa = None
            else:
                alternativa = pregunta.alternativas.filter(es_correcta=False).first().pk
            respuestas.append({'pregunta': pregunta.pk, 'alternativa': alternativa})
        return {'respuestas': respuestas, 'tiempo_agotado': tiempo_agotado}

    def rendir(self, usuario=None, **opciones):
        cliente = self.cliente(usuario or self.estudiante)
        return cliente.post(ENDPOINT, self.envio(**opciones), format='json')

    def crear_intentos(self, cantidad, aprobado=False):
        for numero in range(1, cantidad + 1):
            IntentoCuestionario.objects.create(
                estudiante=self.estudiante,
                numero_intento=numero,
                respuestas_correctas=8 if aprobado else 3,
                nota=Decimal('5.5') if aprobado else Decimal('2.5'),
                aprobado=aprobado,
            )


class RendirCorreccionTests(RendirTestCase):
    def test_corrige_y_guarda_el_intento(self):
        response = self.rendir(correctas=8)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['estudiante'], self.estudiante.pk)
        self.assertEqual(response.data['numero_intento'], 1)
        self.assertEqual(response.data['respuestas_correctas'], 8)
        self.assertEqual(response.data['nota'], Decimal('5.5'))
        self.assertEqual(response.data['nota_maxima'], Decimal('7.0'))
        self.assertTrue(response.data['aprobado'])
        self.assertEqual(response.data['estado'], 'completed')
        guardado = IntentoCuestionario.objects.get(estudiante=self.estudiante)
        self.assertEqual(guardado.nota, Decimal('5.5'))

    def test_con_siete_correctas_no_aprueba(self):
        response = self.rendir(correctas=7)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['nota'], Decimal('4.8'))
        self.assertFalse(response.data['aprobado'])

    def test_sin_responder_cuenta_como_incorrecta(self):
        response = self.rendir(correctas=6, sin_responder=4, tiempo_agotado=True)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['respuestas_correctas'], 6)
        self.assertEqual(response.data['nota'], Decimal('4.0'))
        self.assertEqual(response.data['estado'], 'timed-out')

    def test_el_numero_de_intento_lo_calcula_el_servidor(self):
        self.crear_intentos(2)

        response = self.rendir(correctas=2)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['numero_intento'], 3)

    def test_la_nota_se_limita_por_el_bloque_del_intento(self):
        # Intento 4: bloque 2, tope 5,0. Intento 7: bloque 3, tope 4,0.
        for previos, tope in ((3, Decimal('5.0')), (6, Decimal('4.0'))):
            with self.subTest(intento=previos + 1):
                IntentoCuestionario.objects.all().delete()
                self.crear_intentos(previos)

                response = self.rendir(correctas=10)

                self.assertEqual(response.status_code, 201, response.data)
                self.assertEqual(response.data['nota'], tope)
                self.assertEqual(response.data['nota_maxima'], tope)
                self.assertTrue(response.data['aprobado'])

    def test_ignora_la_nota_que_envie_el_estudiante(self):
        datos = self.envio(correctas=0)
        datos.update({
            'nota': 7.0,
            'aprobado': True,
            'numero_intento': 5,
            'estudiante': self.otro_estudiante.pk,
        })

        response = self.cliente(self.estudiante).post(ENDPOINT, datos, format='json')

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['estudiante'], self.estudiante.pk)
        self.assertEqual(response.data['nota'], Decimal('1.0'))
        self.assertFalse(response.data['aprobado'])
        self.assertEqual(response.data['numero_intento'], 1)

    def test_envio_invalido_no_guarda_nada(self):
        datos = self.envio()
        datos['respuestas'] = datos['respuestas'][:9]

        response = self.cliente(self.estudiante).post(ENDPOINT, datos, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data['campos']['respuestas'],
            ['Se deben enviar exactamente 10 respuestas.'],
        )
        self.assertFalse(IntentoCuestionario.objects.exists())


class RendirLimitesTests(RendirTestCase):
    def test_rechaza_si_ya_aprobo(self):
        self.crear_intentos(1, aprobado=True)

        response = self.rendir()

        self.assertEqual(response.status_code, 400)
        self.assertIn('Ya aprobaste la evaluación.', str(response.data))
        self.assertEqual(IntentoCuestionario.objects.count(), 1)

    def test_rechaza_despues_de_nueve_intentos(self):
        self.crear_intentos(9)

        response = self.rendir()

        self.assertEqual(response.status_code, 400)
        self.assertIn('Usaste los 9 intentos', str(response.data))
        self.assertEqual(IntentoCuestionario.objects.count(), 9)

    def test_el_noveno_intento_aun_se_puede_rendir(self):
        self.crear_intentos(8)

        response = self.rendir(correctas=9)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['numero_intento'], 9)
        self.assertEqual(response.data['nota'], Decimal('4.0'))

    def test_los_intentos_de_otro_estudiante_no_cuentan(self):
        IntentoCuestionario.objects.create(
            estudiante=self.otro_estudiante,
            numero_intento=1,
            respuestas_correctas=10,
            nota=Decimal('7.0'),
            aprobado=True,
        )

        response = self.rendir()

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['numero_intento'], 1)


class RendirPermisosTests(RendirTestCase):
    def test_profesor_y_administrador_no_pueden_rendir(self):
        for usuario in (self.profesor, self.administrador):
            with self.subTest(rol=usuario.rol):
                response = self.rendir(usuario)

                self.assertEqual(response.status_code, 403)
        self.assertFalse(IntentoCuestionario.objects.exists())

    def test_superusuario_sin_whitelist_no_puede_rendir(self):
        cliente = APIClient()
        cliente.force_authenticate(
            user=User.objects.create_superuser('root', 'root@ucen.cl', 'clave-segura-123')
        )

        response = cliente.post(ENDPOINT, self.envio(), format='json')

        self.assertEqual(response.status_code, 403)
        self.assertFalse(IntentoCuestionario.objects.exists())

    def test_sin_sesion_responde_401(self):
        response = APIClient().post(ENDPOINT, self.envio(), format='json')

        self.assertEqual(response.status_code, 401)

    def test_solo_acepta_post(self):
        response = self.cliente(self.estudiante).get(ENDPOINT)

        self.assertEqual(response.status_code, 405)
