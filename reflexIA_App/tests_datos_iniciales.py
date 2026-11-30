"""
Pruebas de los datos iniciales (tarea B-5).

- Los fixtures se cargan con `loaddata` en una base vacía.
- talleres.json trae los 4 talleres con los títulos de los documentos de la
  profesora (los mismos del frontend) y respeta los validadores del modelo.
- preguntas.json trae las 30 preguntas de ejemplo del frontend, cada una
  con 4 alternativas y exactamente una correcta.
"""

from django.core.management import call_command
from django.db.models import Count, Q
from django.test import TestCase

from .models import Alternativa, Innovacion, PreguntaTeorica, Taller

# Títulos de los documentos "Taller 1" a "Taller 4" (reemplazan a los de CAM-12).
TITULOS_OFICIALES = [
    'Identificación del incidente crítico',
    'Análisis del incidente crítico: de la descripción a la comprensión de la práctica',
    'Confrontación teórica y con pares y/o docentes',
    'De la reflexión a la transformación de la práctica docente',
]


class LoaddataTests(TestCase):
    def test_carga_los_fixtures_en_una_base_vacia(self):
        self.assertFalse(Taller.objects.exists())
        self.assertFalse(PreguntaTeorica.objects.exists())
        self.assertFalse(Innovacion.objects.exists())

        call_command('loaddata', 'talleres', 'preguntas', 'innovaciones', verbosity=0)

        self.assertEqual(Taller.objects.count(), 4)
        self.assertEqual(PreguntaTeorica.objects.count(), 30)
        self.assertEqual(Innovacion.objects.count(), 5)


class TalleresFixtureTests(TestCase):
    fixtures = ['talleres']

    def test_trae_los_cuatro_talleres_con_los_titulos_oficiales(self):
        talleres = Taller.objects.order_by('numero')
        self.assertEqual([taller.numero for taller in talleres], [1, 2, 3, 4])
        self.assertEqual([taller.titulo for taller in talleres], TITULOS_OFICIALES)

    def test_cada_taller_es_valido_y_tiene_sus_textos(self):
        for taller in Taller.objects.all():
            with self.subTest(taller=taller.numero):
                taller.full_clean()
                self.assertTrue(taller.objetivo)
                self.assertTrue(taller.actividad)
                self.assertTrue(taller.producto)

    def test_sin_plazo_y_con_los_intentos_por_defecto(self):
        for taller in Taller.objects.all():
            with self.subTest(taller=taller.numero):
                self.assertIsNone(taller.fecha_limite)
                self.assertEqual(taller.intentos_maximos, Taller.INTENTOS_POR_DEFECTO)

    def test_ningun_texto_es_provisional(self):
        # Los textos salen de los documentos de la profesora: no queda
        # ninguno de los provisionales de la primera versión del fixture.
        for taller in Taller.objects.all():
            for campo in ('titulo', 'objetivo', 'actividad', 'producto'):
                with self.subTest(taller=taller.numero, campo=campo):
                    self.assertNotIn('Provisional', getattr(taller, campo))


class PreguntasFixtureTests(TestCase):
    fixtures = ['preguntas']

    def test_trae_las_treinta_preguntas_activas(self):
        self.assertEqual(PreguntaTeorica.objects.count(), 30)
        self.assertFalse(PreguntaTeorica.objects.filter(activa=False).exists())
        self.assertEqual(Alternativa.objects.count(), 120)

    def test_cada_pregunta_tiene_cuatro_alternativas_y_una_sola_correcta(self):
        preguntas = PreguntaTeorica.objects.annotate(
            total=Count('alternativas'),
            correctas=Count('alternativas', filter=Q(alternativas__es_correcta=True)),
        )
        for pregunta in preguntas:
            with self.subTest(pregunta=pregunta.pk):
                self.assertEqual(pregunta.total, 4)
                self.assertEqual(pregunta.correctas, 1)

    def test_cada_pregunta_y_alternativa_es_valida(self):
        for objeto in [*PreguntaTeorica.objects.all(), *Alternativa.objects.all()]:
            with self.subTest(objeto=repr(objeto)):
                objeto.full_clean()
