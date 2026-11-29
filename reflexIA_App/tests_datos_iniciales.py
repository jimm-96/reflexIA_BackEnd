"""
Pruebas de los datos iniciales (tarea B-5).

- Los fixtures se cargan con `loaddata` en una base vacía.
- talleres.json trae los 4 talleres con los títulos oficiales (CAM-12) y
  respeta los validadores del modelo.
"""

from django.core.management import call_command
from django.test import TestCase

from .models import Innovacion, Taller

TITULOS_OFICIALES = [
    'Identificación del incidente crítico',
    'Del aula a la transformación profesional',
    'Confrontación teórica',
    'Transformación de la práctica e innovación pedagógica',
]


class LoaddataTests(TestCase):
    def test_carga_los_fixtures_en_una_base_vacia(self):
        self.assertFalse(Taller.objects.exists())
        self.assertFalse(Innovacion.objects.exists())

        call_command('loaddata', 'talleres', 'innovaciones', verbosity=0)

        self.assertEqual(Taller.objects.count(), 4)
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
