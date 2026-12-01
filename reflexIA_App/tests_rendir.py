"""
Pruebas de rendir el cuestionario en el servidor (tarea B-Q1).

- RendirCuestionarioSerializerTests: valida lo que envía el estudiante
  (10 preguntas distintas y activas, y alternativas de su pregunta).
"""

from django.test import TestCase

from .models import Alternativa, PreguntaTeorica
from .serializers import RendirCuestionarioSerializer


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
