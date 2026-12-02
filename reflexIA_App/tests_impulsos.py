"""
Pruebas de "El Impulso" (tarea B-I2): POST /api/reflexiones/<id>/impulsos/.

Revisan el descuento de intentos, el límite del taller, quién puede pedirlo
y qué datos recibe el estudiante.
"""

from unittest.mock import patch

from .models import Reflexion, Retroalimentacion, Taller
from .tests_permisos import PermisosTestCase


class ImpulsoTestCase(PermisosTestCase):
    def setUp(self):
        super().setUp()
        self.reflexion = Reflexion.objects.create(
            estudiante=self.estudiante,
            taller=self.taller,
            contexto='Aula',
            descripcion='Hecho',
            actores='Actores',
            relevancia='Relevancia',
        )
        self.endpoint = f'/api/reflexiones/{self.reflexion.pk}/impulsos/'

    def impulso(self, **cambios):
        datos = {
            'propuesta_ia': 'Buen punto de partida.',
            'detalle_ia': {
                'pistas': [{'id': 'p1', 'paso': 'contexto', 'mensaje': '¿Qué sabían antes?'}],
                'nota_sugerida': 5.2,
                'justificacion_nota': 'Falta fundamento.',
                'rubrica': [{
                    'paso': 'contexto', 'clave': 'previos', 'etiqueta': 'Conocimientos previos',
                    'cumplido': False, 'puntos': 0, 'puntos_maximos': 2,
                }],
            },
        }
        datos.update(cambios)
        return datos

    def pedir(self, usuario=None, **cambios):
        cliente = self.cliente(usuario or self.estudiante)
        return cliente.post(self.endpoint, self.impulso(**cambios), format='json')

    def intentos_usados(self):
        self.reflexion.refresh_from_db()
        return self.reflexion.intentos_usados


class ImpulsoDescuentoTests(ImpulsoTestCase):
    def test_pedir_un_impulso_lo_guarda_y_descuenta_un_intento(self):
        response = self.pedir()

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['intentos_usados'], 1)
        self.assertEqual(response.data['intentos_maximos'], 3)
        self.assertEqual(self.intentos_usados(), 1)
        guardada = Retroalimentacion.objects.get(reflexion=self.reflexion)
        self.assertEqual(guardada.estado, 'pending')
        self.assertEqual(guardada.numero_intento, 1)
        self.assertEqual(guardada.detalle_ia['nota_sugerida'], 5.2)

    def test_guarda_una_copia_del_relato(self):
        self.pedir()
        self.reflexion.contexto = 'Texto cambiado después'
        self.reflexion.save()

        guardada = Retroalimentacion.objects.get(reflexion=self.reflexion)

        self.assertEqual(guardada.relato['contexto'], 'Aula')
        self.assertEqual(guardada.relato['relevancia'], 'Relevancia')

    def test_rechaza_pedir_mas_impulsos_que_el_limite_del_taller(self):
        self.taller.intentos_maximos = 2
        self.taller.save()
        self.pedir()
        self.pedir()

        response = self.pedir()

        self.assertEqual(response.status_code, 400)
        self.assertIn('Ya usaste los 2 intentos', response.data['mensaje'])
        self.assertEqual(self.intentos_usados(), 2)
        self.assertEqual(Retroalimentacion.objects.count(), 2)

    def test_guardar_un_borrador_nunca_descuenta_intentos(self):
        cliente = self.cliente(self.estudiante)

        response = cliente.patch(
            f'/api/reflexiones/{self.reflexion.pk}/', {'contexto': 'Otro'}, format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.intentos_usados(), 0)
        self.assertFalse(Retroalimentacion.objects.exists())

    def test_un_impulso_mal_formado_no_descuenta(self):
        casos = (
            {'propuesta_ia': ''},
            {'detalle_ia': {}},
            {'detalle_ia': {'pistas': [{'id': 'p1', 'paso': 'otro', 'mensaje': 'x'}]}},
            {'detalle_ia': {'pistas': [], 'nota_sugerida': 8}},
        )
        for cambios in casos:
            with self.subTest(cambios=cambios):
                self.assertEqual(self.pedir(**cambios).status_code, 400)

        self.assertEqual(self.intentos_usados(), 0)


class ImpulsoPermisosTests(ImpulsoTestCase):
    def test_otro_estudiante_recibe_404(self):
        self.assertEqual(self.pedir(self.otro_estudiante).status_code, 404)
        self.assertEqual(self.intentos_usados(), 0)

    def test_profesor_y_administrador_no_piden_impulsos(self):
        for usuario in (self.profesor, self.administrador):
            with self.subTest(rol=usuario.rol):
                self.assertEqual(self.pedir(usuario).status_code, 403)
        self.assertEqual(self.intentos_usados(), 0)

    def test_el_estudiante_no_recibe_la_nota_sugerida_ni_la_rubrica(self):
        respuestas = (
            self.pedir().data['retroalimentacion'],
            self.cliente(self.estudiante).get('/api/retroalimentaciones/').data[0],
        )

        for datos in respuestas:
            self.assertEqual(list(datos['detalle_ia']), ['pistas'])

        profesor = self.cliente(self.profesor).get('/api/retroalimentaciones/').data[0]
        self.assertEqual(profesor['detalle_ia']['nota_sugerida'], 5.2)
        self.assertEqual(len(profesor['detalle_ia']['rubrica']), 1)

    def test_el_estudiante_ve_la_revision_solo_cuando_esta_validada(self):
        self.pedir()
        pk = Retroalimentacion.objects.get().pk
        revision = {'pistas': [{'id': 'p1', 'paso': 'contexto', 'mensaje': 'Editada'}]}
        profesor = self.cliente(self.profesor)
        estudiante = self.cliente(self.estudiante)

        editada = profesor.patch(
            f'/api/retroalimentaciones/{pk}/',
            {'revision_docente': revision, 'estado': 'edited'},
            format='json',
        )
        self.assertEqual(editada.status_code, 200, editada.data)
        self.assertEqual(estudiante.get(f'/api/retroalimentaciones/{pk}/').data['revision_docente'], {})

        profesor.patch(f'/api/retroalimentaciones/{pk}/', {'estado': 'validated'}, format='json')
        vista = estudiante.get(f'/api/retroalimentaciones/{pk}/').data
        self.assertEqual(vista['revision_docente']['pistas'][0]['mensaje'], 'Editada')

    def test_el_profesor_no_modifica_la_propuesta_original(self):
        self.pedir()
        pk = Retroalimentacion.objects.get().pk

        self.cliente(self.profesor).patch(
            f'/api/retroalimentaciones/{pk}/',
            {'detalle_ia': {'pistas': []}, 'numero_intento': 3},
            format='json',
        )

        guardada = Retroalimentacion.objects.get()
        self.assertEqual(len(guardada.detalle_ia['pistas']), 1)
        self.assertEqual(guardada.numero_intento, 1)


class ProteccionDeIntentosTests(ImpulsoTestCase):
    """Cierra las formas de saltarse el límite de intentos."""

    def setUp(self):
        super().setUp()
        self.detalle = f'/api/reflexiones/{self.reflexion.pk}/'

    def editar(self, **datos):
        return self.cliente(self.estudiante).patch(self.detalle, datos, format='json')

    def test_el_estudiante_no_reinicia_sus_intentos(self):
        self.pedir()

        response = self.editar(intentos_usados=0)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.intentos_usados(), 1)

    def test_una_reflexion_nueva_no_trae_intentos_usados(self):
        self.reflexion.delete()

        response = self.cliente(self.estudiante).post(
            '/api/reflexiones/',
            {'estudiante': self.estudiante.pk, 'taller': self.taller.pk, 'intentos_usados': 3},
            format='json',
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['intentos_usados'], 0)

    def test_el_estudiante_no_elimina_reflexiones(self):
        response = self.cliente(self.estudiante).delete(self.detalle)

        self.assertEqual(response.status_code, 403)
        self.assertTrue(Reflexion.objects.filter(pk=self.reflexion.pk).exists())

    def test_el_estudiante_envia_su_borrador(self):
        response = self.editar(estado='submitted')

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['estado'], 'submitted')

    def test_el_estudiante_no_hace_otros_cambios_de_estado(self):
        for actual, nuevo in (('draft', 'reviewed'), ('submitted', 'draft'), ('submitted', 'reviewed')):
            Reflexion.objects.filter(pk=self.reflexion.pk).update(estado=actual)
            with self.subTest(actual=actual, nuevo=nuevo):
                self.assertEqual(self.editar(estado=nuevo).status_code, 400)
                self.reflexion.refresh_from_db()
                self.assertEqual(self.reflexion.estado, actual)

    def test_una_reflexion_nueva_parte_como_borrador(self):
        self.reflexion.delete()

        response = self.cliente(self.estudiante).post(
            '/api/reflexiones/',
            {'estudiante': self.estudiante.pk, 'taller': self.taller.pk, 'estado': 'reviewed'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Reflexion.objects.exists())

    def test_el_estudiante_no_cambia_el_taller(self):
        otro = Taller.objects.create(
            numero=2, titulo='Taller 2', objetivo='o', actividad='a', producto='p',
        )

        response = self.editar(taller=otro.pk)

        self.assertEqual(response.status_code, 400)
        self.reflexion.refresh_from_db()
        self.assertEqual(self.reflexion.taller, self.taller)


class GenerarImpulsoEndpointTests(ImpulsoTestCase):
    generate_endpoint = '/api/reflexiones/{}/generar-impulso/'

    def generar(self, usuario=None, confirm=True):
        return self.cliente(usuario or self.estudiante).post(
            self.generate_endpoint.format(self.reflexion.pk),
            {'confirmo_anonimizacion': confirm},
            format='json',
        )

    @patch('reflexIA_App.views.generate_pedagogical_guidance')
    def test_requiere_confirmacion_y_no_consumo_un_intento(self, generate):
        response = self.generar(confirm=False)

        self.assertEqual(response.status_code, 400)
        generate.assert_not_called()
        self.assertEqual(self.intentos_usados(), 0)
        self.assertFalse(self.reflexion.retroalimentaciones.exists())

    @patch('reflexIA_App.views.generate_pedagogical_guidance')
    def test_retorna_orientaciones_sin_persistir_ni_consumir_intento(self, generate):
        generate.return_value = {
            'comentario_general': 'Profundiza tu análisis.',
            'pistas': [{
                'id': 'ia-contexto-1',
                'paso': 'contexto',
                'mensaje': '¿Qué antecedentes ayudarían a comprender la situación?',
            }],
        }

        response = self.generar()

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data['pistas']), 1)
        generate.assert_called_once()
        self.assertEqual(self.intentos_usados(), 0)
        self.assertFalse(self.reflexion.retroalimentaciones.exists())

    @patch('reflexIA_App.impulsos_ia.urlopen')
    def test_bloquea_identificadores_antes_de_enviar_al_proveedor(self, urlopen_mock):
        self.reflexion.contexto = 'La estudiante Ana Pérez contó lo ocurrido.'
        self.reflexion.save()

        response = self.generar()

        self.assertEqual(response.status_code, 400)
        urlopen_mock.assert_not_called()
        self.assertEqual(self.intentos_usados(), 0)

    @patch('reflexIA_App.views.generate_pedagogical_guidance')
    def test_restringe_la_generacion_al_estudiante_dueño(self, generate):
        ajeno = self.generar(usuario=self.otro_estudiante)
        docente = self.generar(usuario=self.profesor)

        self.assertEqual(ajeno.status_code, 404)
        self.assertEqual(docente.status_code, 403)
        generate.assert_not_called()
