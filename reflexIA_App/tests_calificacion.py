"""
Pruebas de la regla de la nota del cuestionario (tarea B-Q1, calificacion.py).

Son pruebas unitarias: no usan la base ni la API. Los casos son los mismos
de `theoryQuizGrading.ts` del frontend, para que ambos lados califiquen igual.
"""

from decimal import Decimal

from django.test import SimpleTestCase

from .calificacion import aprueba, calcular_nota, nota_maxima, nota_por_aciertos


class NotaMaximaTests(SimpleTestCase):
    def test_tope_por_bloque_de_intentos(self):
        esperado = ['7.0'] * 3 + ['5.0'] * 3 + ['4.0'] * 3
        self.assertEqual([str(nota_maxima(n)) for n in range(1, 10)], esperado)

    def test_rechaza_intentos_fuera_de_rango(self):
        for numero in (0, 10, -1, 1.5, True):
            with self.subTest(numero=numero), self.assertRaises(ValueError):
                nota_maxima(numero)


class NotaPorAciertosTests(SimpleTestCase):
    def test_exigencia_del_sesenta_por_ciento(self):
        self.assertEqual(nota_por_aciertos(0), Decimal('1.0'))
        self.assertEqual(nota_por_aciertos(6), Decimal('4.0'))
        self.assertEqual(nota_por_aciertos(10), Decimal('7.0'))

    def test_igual_al_frontend_en_todos_los_puntajes(self):
        # Valores de calculateRawGrade (theoryQuizGrading.ts) para 0 a 10 aciertos.
        frontend = ['1.0', '1.5', '2.0', '2.5', '3.0', '3.5', '4.0', '4.8', '5.5', '6.3', '7.0']
        self.assertEqual([str(nota_por_aciertos(n)) for n in range(11)], frontend)

    def test_redondea_las_mitades_hacia_arriba(self):
        # 9 de 10 da 6,25 exacto: queda en 6,3 y no en 6,2.
        self.assertEqual(nota_por_aciertos(9), Decimal('6.3'))

    def test_rechaza_aciertos_fuera_de_rango(self):
        for correctas in (-1, 11, 5.0, None, True):
            with self.subTest(correctas=correctas), self.assertRaises(ValueError):
                nota_por_aciertos(correctas)


class CalcularNotaTests(SimpleTestCase):
    def test_la_nota_queda_limitada_por_el_tope_del_bloque(self):
        self.assertEqual(calcular_nota(10, 1), Decimal('7.0'))
        self.assertEqual(calcular_nota(10, 4), Decimal('5.0'))
        self.assertEqual(calcular_nota(10, 7), Decimal('4.0'))

    def test_bajo_el_tope_se_mantiene_la_nota_por_aciertos(self):
        self.assertEqual(calcular_nota(3, 9), Decimal('2.5'))
        self.assertEqual(calcular_nota(8, 5), Decimal('5.0'))
        self.assertEqual(calcular_nota(7, 4), Decimal('4.8'))


class ApruebaTests(SimpleTestCase):
    def test_aprueba_desde_ocho_correctas(self):
        self.assertFalse(aprueba(7))
        self.assertTrue(aprueba(8))
        self.assertTrue(aprueba(10))
