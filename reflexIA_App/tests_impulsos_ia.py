import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from .impulsos_ia import (
    ImpulseGenerationError,
    SensitiveNarrativeError,
    assert_anonymized,
    generate_pedagogical_guidance,
    retrieve_materials,
)


class RecuperacionDeMaterialesTests(SimpleTestCase):
    def test_recupera_ciclo_y_material_del_taller_sin_incluir_otros_talleres(self):
        context = retrieve_materials(
            3,
            'Relaciono teoría, autores y aportes de pares con la experiencia.',
        )

        self.assertIn('Ciclo reflexivo del proceso', context)
        self.assertIn('Taller 3: Confrontación teórica y diálogo', context)
        self.assertIn('Hummes y Seckel', context)
        self.assertNotIn('Taller 4: Transformación', context)

    def test_bloquea_rut_y_nombres_identificados_por_contexto(self):
        narratives = (
            'La estudiante Ana Pérez fue identificada con 12.345.678-5.',
            'La Profesora Guía Marcela Soto trabaja en la Escuela República de Chile.',
        )
        for narrative in narratives:
            with self.subTest(narrative=narrative):
                reflection = SimpleNamespace(
                    contexto=narrative,
                    descripcion='',
                    actores='',
                    relevancia='',
                )
                with self.assertRaises(SensitiveNarrativeError):
                    assert_anonymized(reflection)


class OpenRouterGuidanceTests(SimpleTestCase):
    @override_settings(
        OPENROUTER_API_KEY='test-key',
        OPENROUTER_MODEL='openrouter/free',
        OPENROUTER_BASE_URL='https://openrouter.ai/api/v1/chat/completions',
        OPENROUTER_TIMEOUT_SECONDS=7,
    )
    @patch('reflexIA_App.impulsos_ia.urlopen')
    def test_sends_retrieved_material_and_returns_validated_questions(self, mock_urlopen):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = json.dumps({
            'choices': [{
                'message': {
                    'content': json.dumps({
                        'comentario_general': 'Profundiza la relación con el aprendizaje.',
                        'pistas': [{
                            'paso': 'relevancia',
                            'mensaje': '¿Qué evidencia te permitiría evaluar ese cambio?',
                        }],
                    }),
                },
            }],
        }).encode()
        mock_urlopen.return_value = response
        workshop = SimpleNamespace(
            numero=4,
            titulo='Taller 4',
            objetivo='Transformar la práctica.',
            actividad='Diseñar una intervención.',
            producto='Una matriz de transformación.',
        )
        reflection = SimpleNamespace(
            taller=workshop,
            contexto='El curso estaba trabajando en grupos.',
            descripcion='La actividad no logró la participación esperada.',
            actores='La docente cambió la estrategia.',
            relevancia='Quiero probar otra estrategia.',
        )

        guidance = generate_pedagogical_guidance(reflection)

        self.assertEqual(guidance['pistas'][0]['paso'], 'relevancia')
        self.assertTrue(guidance['pistas'][0]['mensaje'].startswith('¿'))
        request = mock_urlopen.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload['model'], 'openrouter/free')
        self.assertIn('Taller 4: Transformación', payload['messages'][1]['content'])
        self.assertEqual(mock_urlopen.call_args.kwargs['timeout'], 7)
        self.assertEqual(request.get_header('Authorization'), 'Bearer test-key')

    @override_settings(OPENROUTER_API_KEY='')
    def test_requires_backend_api_key(self):
        with self.assertRaisesRegex(ImpulseGenerationError, 'OPENROUTER_API_KEY'):
            generate_pedagogical_guidance(SimpleNamespace(
                contexto='Texto anonimizado',
                descripcion='Descripción',
                actores='Actores',
                relevancia='Relevancia',
                taller=SimpleNamespace(numero=1),
            ))
