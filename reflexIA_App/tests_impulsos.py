"""
Pruebas de "El Impulso": POST /api/reflexiones/<id>/pedir-impulso/.

Revisan que la IA evalúe con la rúbrica, que el servidor calcule la nota,
el descuento de intentos y su límite, lo que se revisa antes de llamar a la
IA, quién puede pedirlo y qué datos recibe el estudiante.

La IA se simula: ninguna prueba llama a un proveedor real.
"""

import json
from unittest import mock

from django.core.cache import cache

from .cliente_ia import IANoDisponible
from .models import Reflexion, Retroalimentacion, Taller
from .rubricas import TALLERES
from .tests_permisos import PermisosTestCase
from .views import LimiteImpulsosPorEstudiante

TEXTO = 'Durante la clase, el curso no participó en la actividad grupal que había planificado.'
# Respuestas completas del Taller 1 (sin contexto: su ficha no lo pide).
RESPUESTAS_TALLER_1 = {'guiding-4': TEXTO, 'guiding-5': TEXTO, 'guiding-6': TEXTO}
# Niveles de los 6 criterios del Taller 1: 15 de 24 puntos, nota 4,2.
NIVELES_TALLER_1 = (4, 3, 3, 2, 2, 1)


def respuesta_ia(numero=1, niveles=None, **cambios):
    """JSON como el que devuelve la IA para el taller `numero`."""
    criterios = TALLERES[numero]['criterios']
    niveles = niveles or [3] * len(criterios)
    datos = {
        'criterios': [
            {'criterio': clave, 'nivel': nivel, 'justificacion': f'Justificación de {clave}.'}
            for (clave, _, _), nivel in zip(criterios, niveles)
        ],
        'pistas': [{
            'paso': TALLERES[numero]['preguntas'][0][0],
            'criterio': criterios[0][0],
            'mensaje': '¿Qué otros detalles del entorno ayudarían a comprender la situación?',
        }],
        'comentario_general': 'Tu relato es claro; profundiza en las emociones.',
        'justificacion_docente': 'Buena descripción, análisis emocional incipiente.',
        'datos_personales': [],
    }
    datos.update(cambios)
    return json.dumps(datos, ensure_ascii=False)


class ImpulsoTestCase(PermisosTestCase):
    def setUp(self):
        super().setUp()
        # El límite por tiempo se cuenta en la caché: cada prueba parte de cero.
        cache.clear()
        self.reflexion = Reflexion.objects.create(
            estudiante=self.estudiante,
            taller=self.taller,
            descripcion=TEXTO,
            actores=TEXTO,
            relevancia=TEXTO,
            respuestas=dict(RESPUESTAS_TALLER_1),
        )
        self.endpoint = f'/api/reflexiones/{self.reflexion.pk}/pedir-impulso/'

    def pedir(self, usuario=None, respuesta=None, datos=None):
        """Pide un impulso con la IA simulada. Devuelve (response, simulación)."""
        cliente = self.cliente(usuario or self.estudiante)
        contenido = respuesta or respuesta_ia(niveles=NIVELES_TALLER_1)
        with mock.patch(
            'reflexIA_App.impulsos_ia.llamar_ia', return_value=(contenido, 'modelo-de-prueba'),
        ) as llamar:
            response = cliente.post(
                self.endpoint, datos or {'confirmo_anonimizacion': True}, format='json',
            )
        return response, llamar

    def intentos_usados(self):
        self.reflexion.refresh_from_db()
        return self.reflexion.intentos_usados

    def cambiar(self, **campos):
        """Cambia respuestas del borrador sin tocar los intentos ya usados."""
        Reflexion.objects.filter(pk=self.reflexion.pk).update(**campos)
        self.reflexion.refresh_from_db()


class PedirImpulsoTests(ImpulsoTestCase):
    def test_guarda_el_impulso_y_descuenta_un_intento(self):
        response, _ = self.pedir()

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['intentos_usados'], 1)
        self.assertEqual(response.data['intentos_maximos'], 3)
        self.assertEqual(self.intentos_usados(), 1)
        guardada = Retroalimentacion.objects.get(reflexion=self.reflexion)
        self.assertEqual(guardada.estado, 'pending')
        self.assertEqual(guardada.numero_intento, 1)
        self.assertEqual(guardada.propuesta_ia, 'Tu relato es claro; profundiza en las emociones.')

    def test_el_servidor_calcula_la_nota_con_la_rubrica(self):
        self.pedir()

        detalle = Retroalimentacion.objects.get().detalle_ia
        self.assertEqual(detalle['puntaje'], 15)
        self.assertEqual(detalle['puntaje_maximo'], 24)
        self.assertEqual(detalle['nota_sugerida'], 4.2)
        self.assertEqual(detalle['modelo'], 'modelo-de-prueba')
        self.assertEqual(detalle['justificacion_nota'], 'Buena descripción, análisis emocional incipiente.')
        primero = detalle['rubrica'][0]
        self.assertEqual(
            primero,
            {
                'numero': 1, 'clave': 'descripcion', 'etiqueta': 'Descripción del hecho',
                'nivel': 4, 'nivel_nombre': 'Destacado', 'puntos_maximos': 4,
                'justificacion': 'Justificación de descripcion.', 'conservado': False,
            },
        )
        self.assertEqual([c['nivel'] for c in detalle['rubrica']], list(NIVELES_TALLER_1))
        self.assertEqual(detalle['version_rubrica'], 1)

    def test_las_pistas_indican_la_pregunta_y_el_criterio(self):
        self.pedir()

        pista = Retroalimentacion.objects.get().detalle_ia['pistas'][0]
        self.assertEqual(pista['id'], 'descripcion-1')
        self.assertEqual(pista['paso'], 'descripcion')
        self.assertEqual(pista['criterio'], 'descripcion')

    def test_el_taller_1_no_necesita_contexto(self):
        # Su ficha no pide contexto: antes, el impulso se rechazaba por eso.
        self.assertEqual(self.reflexion.contexto, '')

        response, _ = self.pedir()

        self.assertEqual(response.status_code, 201, response.data)

    def test_guarda_una_copia_de_las_respuestas(self):
        self.pedir()
        self.reflexion.descripcion = 'Texto cambiado después'
        self.reflexion.respuestas = {'guiding-4': 'Otra versión'}
        self.reflexion.save()

        relato = Retroalimentacion.objects.get().relato
        self.assertEqual(relato['descripcion'], TEXTO)
        self.assertEqual(relato['respuestas'], RESPUESTAS_TALLER_1)

    def test_evalua_un_taller_que_responde_en_respuestas(self):
        taller = Taller.objects.create(
            numero=2, titulo='Análisis', objetivo='Analizar el incidente', actividad='a', producto='p',
        )
        claves = [clave for clave, _, _ in TALLERES[2]['preguntas']]
        reflexion = Reflexion.objects.create(
            estudiante=self.estudiante, taller=taller, respuestas={clave: TEXTO for clave in claves},
        )
        self.endpoint = f'/api/reflexiones/{reflexion.pk}/pedir-impulso/'

        response, llamar = self.pedir(respuesta=respuesta_ia(2, niveles=[4] * 10))

        self.assertEqual(response.status_code, 201, response.data)
        detalle = Retroalimentacion.objects.get(reflexion=reflexion).detalle_ia
        self.assertEqual(len(detalle['rubrica']), 10)
        self.assertEqual(detalle['nota_sugerida'], 7.0)
        # La IA recibe las preguntas del taller con las respuestas.
        mensajes, nombre, esquema, modelos = llamar.call_args.args
        self.assertEqual(nombre, 'impulso')
        self.assertEqual(len(esquema['properties']['criterios']['items']['properties']['criterio']['enum']), 10)
        contenido = json.loads(mensajes[1]['content'])
        self.assertEqual(contenido['taller']['objetivo'], 'Analizar el incidente')
        self.assertEqual(len(contenido['rubrica']), 10)
        self.assertEqual(contenido['respuestas_del_estudiante'][0]['pregunta'], '¿Qué planifiqué?')
        self.assertEqual(contenido['respuestas_del_estudiante'][0]['respuesta'], TEXTO)

    def test_las_rutas_antiguas_ya_no_existen(self):
        cliente = self.cliente(self.estudiante)
        for ruta in ('generar-impulso', 'impulsos'):
            with self.subTest(ruta=ruta):
                response = cliente.post(
                    f'/api/reflexiones/{self.reflexion.pk}/{ruta}/', {}, format='json',
                )
                self.assertEqual(response.status_code, 404)


class AntesDeLlamarALaIATests(ImpulsoTestCase):
    """Lo que se rechaza sin gastar una llamada a la IA ni un intento."""

    def assertRechazado(self, response, llamar, status=400):
        self.assertEqual(response.status_code, status, response.data)
        llamar.assert_not_called()
        self.assertEqual(self.intentos_usados(), 0)
        self.assertFalse(Retroalimentacion.objects.exists())

    def test_requiere_confirmar_la_anonimizacion(self):
        response, llamar = self.pedir(datos={'confirmo_anonimizacion': False})

        self.assertRechazado(response, llamar)
        self.assertIn('confirmo_anonimizacion', response.data['campos'])

    def test_rechaza_respuestas_cortas_y_dice_cuales(self):
        self.reflexion.respuestas = {**RESPUESTAS_TALLER_1, 'guiding-5': 'Corto'}
        self.reflexion.save()

        response, llamar = self.pedir()

        self.assertRechazado(response, llamar)
        self.assertIn('"¿Qué querían los estudiantes?"', response.data['mensaje'])
        self.assertNotIn('¿Qué ocurrió?', response.data['mensaje'])

    def test_rechaza_respuestas_demasiado_largas(self):
        self.reflexion.descripcion = 'a' * 15000
        self.reflexion.save()

        response, llamar = self.pedir()

        self.assertRechazado(response, llamar)
        self.assertIn('la IA revisa hasta 15000', response.data['mensaje'])

    def test_rechaza_datos_sensibles(self):
        self.reflexion.actores = TEXTO + ' Participó el estudiante Juan Pérez.'
        self.reflexion.save()

        response, llamar = self.pedir()

        self.assertRechazado(response, llamar)
        self.assertEqual(response.data['error'], 'datos_sensibles')
        self.assertIn('"¿Quiénes participaron?"', response.data['mensaje'])
        self.assertIn('el nombre de un estudiante', response.data['mensaje'])

    def test_rechaza_pedir_mas_impulsos_que_el_limite_del_taller(self):
        self.taller.intentos_maximos = 2
        self.taller.save()
        for version in range(3):
            # Cada impulso con una respuesta distinta: sin cambios se rechaza antes.
            self.cambiar(descripcion=f'{TEXTO} Versión {version}.')
            response, llamar = self.pedir()

        self.assertEqual(response.status_code, 400)
        self.assertIn('Ya usaste los 2 intentos', response.data['mensaje'])
        llamar.assert_not_called()
        self.assertEqual(self.intentos_usados(), 2)
        self.assertEqual(Retroalimentacion.objects.count(), 2)


class IANoDisponibleTests(ImpulsoTestCase):
    def test_si_la_ia_no_responde_no_descuenta(self):
        with mock.patch(
            'reflexIA_App.impulsos_ia.llamar_ia',
            side_effect=IANoDisponible('La IA está recibiendo muchas solicitudes.'),
        ):
            response = self.cliente(self.estudiante).post(
                self.endpoint, {'confirmo_anonimizacion': True}, format='json',
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data['error'], 'ia_no_disponible')
        self.assertEqual(self.intentos_usados(), 0)
        self.assertFalse(Retroalimentacion.objects.exists())

    def test_reintenta_una_vez_si_la_respuesta_no_sirve(self):
        valida = (respuesta_ia(niveles=NIVELES_TALLER_1), 'modelo-de-prueba')
        with mock.patch(
            'reflexIA_App.impulsos_ia.llamar_ia', side_effect=[('esto no es JSON', 'm'), valida],
        ) as llamar, self.assertLogs('reflexIA_App.impulsos_ia', 'WARNING'):
            response = self.cliente(self.estudiante).post(
                self.endpoint, {'confirmo_anonimizacion': True}, format='json',
            )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(llamar.call_count, 2)
        self.assertEqual(self.intentos_usados(), 1)

    def test_dos_respuestas_que_no_sirven_no_descuentan(self):
        # Le falta un criterio: no se puede calcular la nota.
        incompleta = respuesta_ia(niveles=NIVELES_TALLER_1)
        datos = json.loads(incompleta)
        datos['criterios'].pop()

        with self.assertLogs('reflexIA_App.impulsos_ia', 'WARNING') as registro:
            response, llamar = self.pedir(respuesta=json.dumps(datos))

        self.assertEqual(response.status_code, 503)
        self.assertIn('Faltan criterios por evaluar', registro.output[0])
        self.assertIn('formato inesperado', response.data['mensaje'])
        self.assertEqual(llamar.call_count, 2)
        self.assertEqual(self.intentos_usados(), 0)


class DatosPersonalesEnElImpulsoTests(ImpulsoTestCase):
    """La IA revisa, en la misma llamada, lo que las reglas locales no vieron."""

    def test_si_la_ia_encuentra_un_nombre_no_guarda_ni_descuenta(self):
        self.reflexion.descripcion = TEXTO + ' Después mikzulat se negó a trabajar.'
        self.reflexion.save()
        respuesta = respuesta_ia(niveles=NIVELES_TALLER_1, datos_personales=[
            {'paso': 'descripcion', 'fragmento': 'Mikzulat', 'tipo': 'estudiante'},
        ])

        response, _ = self.pedir(respuesta=respuesta)

        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data['error'], 'datos_sensibles')
        self.assertIn('"¿Qué ocurrió?"', response.data['mensaje'])
        # El fragmento se muestra tal como está en el texto.
        self.assertIn('("mikzulat")', response.data['mensaje'])
        self.assertEqual(self.intentos_usados(), 0)
        self.assertFalse(Retroalimentacion.objects.exists())

    def test_ignora_un_dato_que_no_esta_en_el_texto(self):
        respuesta = respuesta_ia(niveles=NIVELES_TALLER_1, datos_personales=[
            {'paso': 'descripcion', 'fragmento': 'Mikzulat', 'tipo': 'estudiante'},
        ])

        response, _ = self.pedir(respuesta=respuesta)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.intentos_usados(), 1)


class ConservarNivelesTests(ImpulsoTestCase):
    """Desde el segundo impulso, solo se reevalúa lo que cambió."""

    def evaluacion_de(self, criterios):
        """Respuesta de la IA que evalúa solo `criterios` ({clave: nivel})."""
        datos = json.loads(respuesta_ia(niveles=NIVELES_TALLER_1))
        datos['criterios'] = [
            {'criterio': clave, 'nivel': nivel, 'justificacion': f'Nueva justificación de {clave}.'}
            for clave, nivel in criterios.items()
        ]
        return json.dumps(datos, ensure_ascii=False)

    def test_sin_cambios_no_llama_a_la_ia_ni_descuenta(self):
        self.pedir()

        response, llamar = self.pedir()

        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data['error'], 'validacion')
        self.assertIn('No cambiaste ninguna respuesta', response.data['mensaje'])
        llamar.assert_not_called()
        self.assertEqual(self.intentos_usados(), 1)

    def test_los_espacios_y_saltos_de_linea_no_cuentan_como_cambio(self):
        self.pedir()
        self.cambiar(
            descripcion='  ' + TEXTO.replace(' ', '   ') + '\n\n',
            respuestas={**RESPUESTAS_TALLER_1, 'guiding-4': TEXTO.replace(', ', ',\n')},
        )

        response, llamar = self.pedir()

        self.assertEqual(response.status_code, 400, response.data)
        llamar.assert_not_called()

    def test_conserva_los_criterios_cuyas_respuestas_no_cambiaron(self):
        self.pedir()
        # Solo cambia "¿Qué emociones generó?", que evalúa el criterio emociones.
        self.cambiar(respuestas={**RESPUESTAS_TALLER_1, 'guiding-4': TEXTO + ' Sentí frustración.'})

        response, llamar = self.pedir(respuesta=self.evaluacion_de({'emociones': 4}))

        self.assertEqual(response.status_code, 201, response.data)
        # La IA evalúa solo emociones y recibe los demás niveles como dados.
        mensajes, _, esquema, _ = llamar.call_args.args
        self.assertEqual(esquema['properties']['criterios']['items']['properties']['criterio']['enum'], ['emociones'])
        rubrica_enviada = json.loads(mensajes[1]['content'])['rubrica']
        self.assertEqual(rubrica_enviada[0]['nivel_conservado'], 4)
        self.assertEqual(rubrica_enviada[0]['justificacion_conservada'], 'Justificación de descripcion.')
        self.assertNotIn('nivel_conservado', rubrica_enviada[3])

        detalle = Retroalimentacion.objects.get(numero_intento=2).detalle_ia
        niveles = [(c['clave'], c['nivel'], c['conservado']) for c in detalle['rubrica']]
        self.assertEqual(niveles, [
            ('descripcion', 4, True), ('actores', 3, True), ('relevancia', 3, True),
            ('emociones', 4, False), ('comprension', 2, True), ('prompts', 1, True),
        ])
        self.assertEqual(detalle['rubrica'][0]['justificacion'], 'Justificación de descripcion.')
        self.assertEqual(detalle['rubrica'][3]['justificacion'], 'Nueva justificación de emociones.')
        # 15 puntos del primero, con emociones de 2 a 4.
        self.assertEqual(detalle['puntaje'], 17)

    def test_el_segundo_impulso_mantiene_las_pistas_de_lo_que_no_cambio(self):
        # Primer impulso: actores en nivel 3, con una pista.
        primera = json.loads(respuesta_ia(niveles=NIVELES_TALLER_1))
        primera['pistas'] = [{'paso': 'actores', 'criterio': 'actores', 'mensaje': '¿Qué rol tuvo cada participante?'}]
        self.pedir(respuesta=json.dumps(primera))
        self.cambiar(respuestas={**RESPUESTAS_TALLER_1, 'guiding-4': TEXTO + ' Sentí frustración.'})
        # Segundo: la IA reevalúa emociones y no deja pistas.
        segunda = json.loads(self.evaluacion_de({'emociones': 4}))
        segunda['pistas'] = []

        response, _ = self.pedir(respuesta=json.dumps(segunda))

        pistas = response.data['retroalimentacion']['detalle_ia']['pistas']
        self.assertEqual([(p['paso'], p['mensaje']) for p in pistas], [('actores', '¿Qué rol tuvo cada participante?')])

    def test_un_impulso_del_formato_antiguo_no_se_conserva(self):
        # Retroalimentación de prueba anterior a la rúbrica 1 a 4, mismo texto.
        Retroalimentacion.objects.create(
            reflexion=self.reflexion, numero_intento=1, propuesta_ia='Antiguo',
            detalle_ia={'pistas': [], 'rubrica': [{'clave': 'descripcion', 'cumplido': True, 'puntos': 2}]},
            relato={'descripcion': TEXTO, 'actores': TEXTO, 'relevancia': TEXTO, 'respuestas': RESPUESTAS_TALLER_1},
        )
        self.cambiar(intentos_usados=1)

        response, llamar = self.pedir()

        self.assertEqual(response.status_code, 201, response.data)
        esquema = llamar.call_args.args[2]
        self.assertEqual(len(esquema['properties']['criterios']['items']['properties']['criterio']['enum']), 6)

    def test_otra_version_de_la_rubrica_reevalua_todo(self):
        self.pedir()

        # Mismo texto, pero la rúbrica cambió: no se rechaza ni se conserva nada.
        with mock.patch('reflexIA_App.impulsos_ia.VERSION_RUBRICA', 2):
            response, llamar = self.pedir()

        self.assertEqual(response.status_code, 201, response.data)
        detalle = Retroalimentacion.objects.get(numero_intento=2).detalle_ia
        self.assertFalse(any(c['conservado'] for c in detalle['rubrica']))
        self.assertEqual(detalle['version_rubrica'], 2)


class LimitePorTiempoTests(ImpulsoTestCase):
    def test_limita_los_pedidos_seguidos(self):
        with mock.patch.object(LimiteImpulsosPorEstudiante, 'THROTTLE_RATES', {'impulsos': '2/hour'}):
            # También cuentan los pedidos rechazados.
            for _ in range(2):
                self.pedir(datos={'confirmo_anonimizacion': False})
            response, llamar = self.pedir()

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data['error'], 'demasiadas_peticiones')
        self.assertIn('Pediste demasiados impulsos seguidos', response.data['mensaje'])
        llamar.assert_not_called()


class ImpulsoPermisosTests(ImpulsoTestCase):
    def test_otro_estudiante_recibe_404(self):
        response, llamar = self.pedir(self.otro_estudiante)

        self.assertEqual(response.status_code, 404)
        llamar.assert_not_called()

    def test_profesor_y_administrador_no_piden_impulsos(self):
        for usuario in (self.profesor, self.administrador):
            with self.subTest(rol=usuario.rol):
                response, llamar = self.pedir(usuario)
                self.assertEqual(response.status_code, 403)
                llamar.assert_not_called()
        self.assertEqual(self.intentos_usados(), 0)

    def test_el_estudiante_no_recibe_la_nota_sugerida_ni_la_rubrica(self):
        respuestas = (
            self.pedir()[0].data['retroalimentacion'],
            self.cliente(self.estudiante).get('/api/retroalimentaciones/').data[0],
        )

        for datos in respuestas:
            self.assertEqual(list(datos['detalle_ia']), ['pistas'])

        profesor = self.cliente(self.profesor).get('/api/retroalimentaciones/').data[0]
        self.assertEqual(profesor['detalle_ia']['nota_sugerida'], 4.2)
        self.assertEqual(len(profesor['detalle_ia']['rubrica']), 6)
        self.assertEqual(profesor['detalle_ia']['puntaje'], 15)

    def test_el_estudiante_ve_la_revision_solo_cuando_esta_validada(self):
        self.pedir()
        pk = Retroalimentacion.objects.get().pk
        revision = {'pistas': [
            {'id': 'p1', 'paso': 'guiding-4', 'criterio': 'emociones', 'mensaje': 'Editada'},
        ]}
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

    def test_la_revision_rechaza_un_paso_que_no_existe(self):
        self.pedir()
        pk = Retroalimentacion.objects.get().pk
        revision = {'pistas': [{'id': 'p1', 'paso': 'otro', 'mensaje': 'x'}]}

        response = self.cliente(self.profesor).patch(
            f'/api/retroalimentaciones/{pk}/', {'revision_docente': revision}, format='json',
        )

        self.assertEqual(response.status_code, 400)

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

    def test_guardar_un_borrador_nunca_descuenta_intentos(self):
        response = self.editar(descripcion='Otro texto')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.intentos_usados(), 0)
        self.assertFalse(Retroalimentacion.objects.exists())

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
