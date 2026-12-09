"""
Pruebas de la detección de datos sensibles (datos_sensibles.py) y de
POST /api/talleres/<id>/revisar-datos/.

Revisan que primero corran las reglas locales y solo después la IA, que la
IA no reciba dos veces la misma respuesta, qué pasa si no está disponible,
y las validaciones y permisos. La IA se simula: ninguna prueba sale a internet.
"""

import json
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from .cliente_ia import IANoDisponible, RespuestaInvalida
from .datos_sensibles import (
    QUE_ES_UN_DATO_PERSONAL, hallazgos_locales, mensaje_de_hallazgos, validar_datos_personales,
)
from .models import Reflexion
from .tests_permisos import PermisosTestCase
from .views import LimiteRevisionesPorEstudiante

TEXTO = 'Durante la clase, el curso no participó en la actividad grupal que había planificado.'
SIN_DATOS = json.dumps({'datos_personales': []})


def con_datos(*datos):
    """Respuesta de la IA con estos (paso, fragmento, tipo)."""
    return json.dumps({'datos_personales': [
        {'paso': paso, 'fragmento': fragmento, 'tipo': tipo} for paso, fragmento, tipo in datos
    ]})


class HallazgosLocalesTests(SimpleTestCase):
    def test_devuelve_el_dato_y_su_posicion(self):
        texto = 'Ayer el estudiante Mikzulat no quiso trabajar.'

        hallazgo, = hallazgos_locales(texto)

        self.assertEqual(hallazgo['tipo'], 'estudiante')
        self.assertEqual(hallazgo['fragmento'], 'Mikzulat')
        self.assertEqual(texto[hallazgo['inicio']:hallazgo['fin']], 'Mikzulat')

    def test_un_rut_es_otro_dato(self):
        hallazgo, = hallazgos_locales('Su RUT es 12.345.678-9.')

        self.assertEqual((hallazgo['tipo'], hallazgo['fragmento']), ('otro', '12.345.678-9'))

    def test_no_encuentra_nada_en_un_texto_anonimizado(self):
        self.assertEqual(hallazgos_locales('Un estudiante de un colegio de La Serena.'), [])


class ValidarDatosPersonalesTests(SimpleTestCase):
    textos = {'descripcion': 'Ayer mikzulat no quiso trabajar con Mikzulat.', 'actores': 'Un estudiante.'}

    def test_ubica_cada_aparicion_tal_como_esta_en_el_texto(self):
        encontrados = validar_datos_personales(
            [{'paso': 'descripcion', 'fragmento': 'Mikzulat', 'tipo': 'estudiante'}], self.textos,
        )

        self.assertEqual([h['fragmento'] for h in encontrados], ['mikzulat', 'Mikzulat'])
        self.assertEqual(encontrados[0]['inicio'], 5)

    def test_si_esta_en_otra_respuesta_la_asigna_a_esa(self):
        encontrados = validar_datos_personales(
            [{'paso': 'actores', 'fragmento': 'mikzulat', 'tipo': 'estudiante'}], self.textos,
        )

        self.assertEqual({h['paso'] for h in encontrados}, {'descripcion'})

    def test_descarta_lo_que_no_esta_en_el_texto_o_es_demasiado_largo(self):
        items = [
            {'paso': 'descripcion', 'fragmento': 'Pedro', 'tipo': 'estudiante'},
            {'paso': 'descripcion', 'fragmento': 'x' * 81, 'tipo': 'otro'},
            {'paso': 'descripcion', 'fragmento': '  ', 'tipo': 'otro'},
            # Parte de una palabra no cuenta: "mik" no es "mikzulat".
            {'paso': 'descripcion', 'fragmento': 'mik', 'tipo': 'otro'},
        ]

        self.assertEqual(validar_datos_personales(items, self.textos), [])

    def test_permite_edades_y_cursos_aunque_la_ia_los_marque(self):
        # Lo que marcó la IA en la medición del 08-12-2026 sobre un texto permitido.
        texto = ('Suponía que participar es hablar, un niño del 5b participó harto, '
                 'se ganó décimas en el colegio, él tiene 10 años.')
        items = [
            {'paso': 'guiding-12', 'fragmento': 'un niño del 5b', 'tipo': 'estudiante'},
            {'paso': 'guiding-12', 'fragmento': 'él tiene 10 años', 'tipo': 'estudiante'},
            {'paso': 'guiding-12', 'fragmento': 'un niño del 5b participó harto, se ganó décimas en '
                                                'el colegio, él tiene 10 años', 'tipo': 'estudiante'},
            {'paso': 'guiding-12', 'fragmento': '5° básico', 'tipo': 'otro'},
        ]

        self.assertEqual(validar_datos_personales(items, {'guiding-12': texto + ' Era 5° básico.'}), [])
        # Y la IA recibe la regla.
        self.assertIn('edades ("tiene 10 años")', QUE_ES_UN_DATO_PERSONAL)
        self.assertIn('"5b"', QUE_ES_UN_DATO_PERSONAL)

    def test_un_nombre_junto_a_un_curso_se_sigue_marcando(self):
        texto = 'Después mikzulat del 5b no quiso trabajar.'
        items = [{'paso': 'descripcion', 'fragmento': 'mikzulat del 5b', 'tipo': 'estudiante'}]

        encontrado, = validar_datos_personales(items, {'descripcion': texto})

        self.assertEqual(encontrado['fragmento'], 'mikzulat del 5b')

    def test_un_tipo_desconocido_queda_como_otro(self):
        encontrado, *_ = validar_datos_personales(
            [{'paso': 'descripcion', 'fragmento': 'mikzulat', 'tipo': 'apoderado'}], self.textos,
        )

        self.assertEqual(encontrado['tipo'], 'otro')

    def test_sin_lista_no_hay_datos_y_otro_formato_es_invalido(self):
        self.assertEqual(validar_datos_personales(None, self.textos), [])
        with self.assertRaises(RespuestaInvalida):
            validar_datos_personales('Mikzulat', self.textos)

    def test_marca_el_dato_en_todas_las_respuestas_donde_aparece(self):
        textos = {'descripcion': 'M. no quiso leer.', 'actores': 'Un estudiante.', 'relevancia': 'El caso de M.'}

        encontrados = validar_datos_personales(
            [{'paso': 'descripcion', 'fragmento': 'M.', 'tipo': 'estudiante'}], textos,
        )

        self.assertEqual([h['paso'] for h in encontrados], ['descripcion', 'relevancia'])

    def test_el_mismo_dato_marcado_dos_veces_cuenta_una(self):
        items = [
            {'paso': 'descripcion', 'fragmento': 'Mikzulat', 'tipo': 'estudiante'},
            {'paso': 'actores', 'fragmento': 'mikzulat', 'tipo': 'estudiante'},
        ]

        encontrados = validar_datos_personales(items, self.textos)

        self.assertEqual([h['inicio'] for h in encontrados], [5, 36])


class MensajeDeHallazgosTests(SimpleTestCase):
    preguntas = {'descripcion': '¿Qué ocurrió?', 'actores': '¿Quiénes participaron?', 'relevancia': 'Relevancia'}

    def hallazgo(self, paso, fragmento, tipo='estudiante'):
        return {'paso': paso, 'fragmento': fragmento, 'tipo': tipo}

    def test_un_aviso_por_dato_con_todas_sus_preguntas(self):
        hallazgos = [
            self.hallazgo('descripcion', 'M.'), self.hallazgo('descripcion', 'M.'),
            self.hallazgo('actores', 'm.'), self.hallazgo('relevancia', 'M.'),
        ]

        mensaje = mensaje_de_hallazgos(hallazgos, self.preguntas, 'vuelve a pedir el impulso')

        self.assertEqual(mensaje.count('parece haber'), 1)
        self.assertIn('En "¿Qué ocurrió?", "¿Quiénes participaron?" y "Relevancia" parece haber', mensaje)

    def test_muestra_tres_datos_y_cuenta_el_resto(self):
        hallazgos = [self.hallazgo('descripcion', nombre) for nombre in ('Ana', 'Beto', 'Ciro', 'Dina', 'Ana')]

        mensaje = mensaje_de_hallazgos(hallazgos, self.preguntas, 'vuelve a pedir el impulso')

        self.assertEqual(mensaje.count('parece haber'), 3)
        self.assertIn('Y 1 más.', mensaje)


@override_settings(IA_MODELOS_DETECCION=['modelo-deteccion'])
class RevisarDatosTests(PermisosTestCase):
    def setUp(self):
        super().setUp()
        # La caché recuerda las revisiones y el límite por tiempo: cada prueba parte de cero.
        cache.clear()
        self.endpoint = f'/api/talleres/{self.taller.pk}/revisar-datos/'

    def revisar(self, textos, respuesta_ia=SIN_DATOS, usuario=None, **simulacion):
        """Pide la revisión con la IA simulada. Devuelve (response, simulación)."""
        simulacion = simulacion or {'return_value': (respuesta_ia, 'modelo-deteccion')}
        with mock.patch('reflexIA_App.datos_sensibles.llamar_ia', **simulacion) as llamar:
            response = self.cliente(usuario or self.estudiante).post(
                self.endpoint, {'textos': textos}, format='json',
            )
        return response, llamar

    def pasos_enviados(self, llamar):
        mensajes = llamar.call_args.args[0]
        return [item['paso'] for item in json.loads(mensajes[1]['content'])]

    def test_si_las_reglas_encuentran_algo_no_llama_a_la_ia(self):
        response, llamar = self.revisar({
            'descripcion': 'El estudiante Juan Pérez no quiso trabajar.', 'actores': TEXTO,
        })

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['revision'], 'reglas')
        hallazgo, = response.data['hallazgos']
        self.assertEqual(hallazgo['pregunta'], '¿Qué ocurrió?')
        self.assertEqual(hallazgo['fragmento'], 'Juan Pérez')
        self.assertEqual(hallazgo['origen'], 'reglas')
        llamar.assert_not_called()

    def test_si_las_reglas_no_encuentran_nada_revisa_la_ia(self):
        textos = {'descripcion': 'Después mikzulat se negó a trabajar.', 'actores': TEXTO}

        response, llamar = self.revisar(textos, con_datos(('descripcion', 'Mikzulat', 'estudiante')))

        self.assertEqual(response.data['revision'], 'completa')
        self.assertEqual(
            response.data['hallazgos'],
            [{'paso': 'descripcion', 'pregunta': '¿Qué ocurrió?', 'tipo': 'estudiante',
              'fragmento': 'mikzulat', 'inicio': 8, 'fin': 16, 'origen': 'ia'}],
        )
        # Con los modelos de detección, que tienen su propio cupo.
        self.assertEqual(llamar.call_args.args[1], 'datos_personales')
        self.assertEqual(llamar.call_args.args[3], ['modelo-deteccion'])

    def test_un_texto_limpio_no_tiene_hallazgos(self):
        response, _ = self.revisar({'descripcion': TEXTO})

        self.assertEqual(response.data, {'revision': 'completa', 'hallazgos': [], 'mensaje': None})

    def test_no_vuelve_a_enviar_una_respuesta_ya_revisada(self):
        textos = {'descripcion': TEXTO, 'actores': 'Participaron el curso completo y yo.'}
        self.revisar(textos)

        response, llamar = self.revisar(textos)

        self.assertEqual(response.data['revision'], 'completa')
        llamar.assert_not_called()

    def test_recuerda_tambien_lo_que_encontro(self):
        textos = {'descripcion': 'Después mikzulat se negó a trabajar.'}
        self.revisar(textos, con_datos(('descripcion', 'mikzulat', 'estudiante')))

        response, llamar = self.revisar(textos)

        llamar.assert_not_called()
        self.assertEqual(response.data['hallazgos'][0]['fragmento'], 'mikzulat')

    def test_solo_envia_las_respuestas_que_cambiaron(self):
        self.revisar({'descripcion': TEXTO, 'actores': 'Participaron el curso completo y yo.'})

        _, llamar = self.revisar({'descripcion': TEXTO, 'actores': 'Participó todo el curso.'})

        self.assertEqual(self.pasos_enviados(llamar), ['actores'])

    def test_no_envia_respuestas_vacias(self):
        response, llamar = self.revisar({'descripcion': TEXTO, 'actores': '   '})

        self.assertEqual(self.pasos_enviados(llamar), ['descripcion'])
        _, llamar = self.revisar({'actores': ''})
        llamar.assert_not_called()

    def test_si_la_ia_no_esta_disponible_queda_la_revision_local(self):
        response, _ = self.revisar(
            {'descripcion': TEXTO}, side_effect=IANoDisponible('La IA está recibiendo muchas solicitudes.'),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['revision'], 'solo_reglas')
        self.assertEqual(response.data['hallazgos'], [])
        self.assertIn('Revisa tú mismo', response.data['mensaje'])

    def test_si_la_ia_no_respondio_no_se_recuerda(self):
        self.revisar({'descripcion': TEXTO}, side_effect=IANoDisponible())

        _, llamar = self.revisar({'descripcion': TEXTO})

        llamar.assert_called_once()

    def test_no_guarda_nada(self):
        self.revisar({'descripcion': TEXTO})

        self.assertFalse(Reflexion.objects.exists())

    def test_rechaza_claves_que_no_son_del_taller(self):
        response, llamar = self.revisar({'descripcion': TEXTO, 'guiding-13': TEXTO})

        self.assertEqual(response.status_code, 400)
        self.assertIn('guiding-13', response.data['campos']['textos'][0])
        llamar.assert_not_called()

    def test_rechaza_textos_vacios_o_demasiado_largos(self):
        for textos in ({}, {'descripcion': 'a' * 8000, 'actores': 'a' * 8000}):
            with self.subTest(total=sum(len(t) for t in textos.values())):
                response, llamar = self.revisar(textos)
                self.assertEqual(response.status_code, 400)
                llamar.assert_not_called()

    def test_solo_el_estudiante_revisa(self):
        for usuario in (self.profesor, self.administrador):
            with self.subTest(rol=usuario.rol):
                response, llamar = self.revisar({'descripcion': TEXTO}, usuario=usuario)
                self.assertEqual(response.status_code, 403)
                llamar.assert_not_called()

    def test_limita_las_revisiones_seguidas(self):
        with mock.patch.object(LimiteRevisionesPorEstudiante, 'THROTTLE_RATES', {'revisar_datos': '2/hour'}):
            self.revisar({'descripcion': TEXTO})
            self.revisar({'descripcion': TEXTO})
            response, _ = self.revisar({'descripcion': TEXTO})

        self.assertEqual(response.status_code, 429)
        self.assertIn('Revisaste demasiadas veces seguidas', response.data['mensaje'])
