from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .cuentas import cuenta_de, esta_activada
from .impulsos_ia import MAXIMO_CARACTERES
from .rubricas import TALLERES
from .models import (
    Alternativa,
    Evaluacion,
    Innovacion,
    IntentoCuestionario,
    PasoInnovacion,
    PreguntaTeorica,
    Reflexion,
    Retroalimentacion,
    Taller,
    UsuarioAutorizado,
    validar_correo_institucional,
)


class UsuarioAutorizadoSerializer(serializers.ModelSerializer):
    # Se declara el campo para que la revisión de duplicados ignore
    # mayúsculas: "ANA@ucen.cl" y "ana@ucen.cl" son el mismo correo.
    correo = serializers.EmailField(
        validators=[
            UniqueValidator(
                queryset=UsuarioAutorizado.objects.all(),
                lookup='iexact',
                message='Este correo ya está autorizado.',
            ),
        ]
    )
    # True si la cuenta ya creó su contraseña; false = invitación pendiente.
    cuenta_activada = serializers.SerializerMethodField()
    # Resultado de la invitación que envió esta misma petición (al autorizar,
    # restablecer o corregir el correo): {"enviada": true}, o el error con
    # el formato de docs/errores.md y "enviada": false. null si no se envió.
    invitacion = serializers.SerializerMethodField()

    class Meta:
        model = UsuarioAutorizado
        fields = '__all__'
        read_only_fields = ('fecha_registro',)

    def validate_correo(self, correo):
        # El dominio se revisa aquí y no en `validators`: DRF llama a este
        # método solo si el formato del correo ya es válido, así un correo mal
        # escrito recibe un único mensaje y no dos.
        try:
            validar_correo_institucional(correo)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages)
        return correo

    def get_cuenta_activada(self, usuario):
        # Al listar, la vista ya lo calculó para todos en una sola consulta.
        if hasattr(usuario, 'tiene_contrasena'):
            return usuario.tiene_contrasena
        return esta_activada(cuenta_de(usuario.correo))

    def get_invitacion(self, usuario):
        return getattr(usuario, 'invitacion', None)


class NombrePropioSerializer(serializers.ModelSerializer):
    """
    PATCH /api/auth/yo/: el nombre de quien tiene la sesión iniciada.

    Solo tiene `nombre`, así nadie cambia su propio rol, estado o correo.
    Se quitan los espacios del inicio y del final; vacío no se acepta.
    """

    nombre = serializers.CharField(max_length=150)

    class Meta:
        model = UsuarioAutorizado
        fields = ('nombre',)


# Contraseñas (docs/correo-brevo.md). Las contraseñas no se recortan: un
# espacio al inicio o al final es parte de la contraseña.


class CrearContrasenaSerializer(serializers.Serializer):
    """POST /api/auth/crear-contrasena/: los datos del enlace y la contraseña nueva."""

    uid = serializers.CharField()
    token = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False, style={'input_type': 'password'})


class RecuperarContrasenaSerializer(serializers.Serializer):
    """POST /api/auth/recuperar/: el correo que olvidó su contraseña."""

    correo = serializers.EmailField()


class CambiarContrasenaSerializer(serializers.Serializer):
    """POST /api/auth/cambiar-contrasena/: la contraseña actual y la nueva."""

    password_actual = serializers.CharField(trim_whitespace=False, style={'input_type': 'password'})
    password_nueva = serializers.CharField(trim_whitespace=False, style={'input_type': 'password'})


class EstudianteSerializer(serializers.ModelSerializer):
    """
    Estudiante tal como lo ve el profesor guía (tarea B-8).

    Solo entrega lo que necesita el panel docente: no muestra el rol, el
    estado ni las fechas de la whitelist, que son del administrador.
    """

    class Meta:
        model = UsuarioAutorizado
        fields = ('id', 'correo', 'nombre')


class TallerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Taller
        fields = '__all__'


class AlternativaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Alternativa
        fields = ('id', 'texto', 'es_correcta')


class PreguntaTeoricaSerializer(serializers.ModelSerializer):
    # Cada pregunta trae sus alternativas dentro del mismo JSON.
    # Son de solo lectura: por ahora se cargan desde el admin.
    alternativas = AlternativaSerializer(many=True, read_only=True)

    class Meta:
        model = PreguntaTeorica
        fields = ('id', 'enunciado', 'activa', 'alternativas')


class AlternativaEstudianteSerializer(serializers.ModelSerializer):
    """Alternativa sin `es_correcta`: el estudiante no debe ver la respuesta."""

    class Meta:
        model = Alternativa
        fields = ('id', 'texto')


class PreguntaTeoricaEstudianteSerializer(serializers.ModelSerializer):
    """
    Pregunta tal como la ve un estudiante que rinde el cuestionario.

    Igual que `PreguntaTeoricaSerializer`, pero sus alternativas no dicen
    cuál es la correcta. El frontend aplica la misma regla a la estructura
    de los talleres (`answerKeyPrivate`, src/models/workshopStructure.ts).
    """

    alternativas = AlternativaEstudianteSerializer(many=True, read_only=True)

    class Meta:
        model = PreguntaTeorica
        fields = ('id', 'enunciado', 'alternativas')


class IntentoCuestionarioSerializer(serializers.ModelSerializer):
    # El estudiante se recibe por su id; el correo se agrega en la
    # respuesta para que se lea quién rindió sin buscar el id.
    correo_estudiante = serializers.EmailField(source='estudiante.correo', read_only=True)
    # Tope de nota del bloque del intento (DEC-15). Se calcula a partir de
    # `numero_intento`; equivale a `maxGrade` del frontend.
    nota_maxima = serializers.DecimalField(
        max_digits=2,
        decimal_places=1,
        coerce_to_string=False,
        read_only=True,
    )

    class Meta:
        model = IntentoCuestionario
        fields = (
            'id',
            'estudiante',
            'correo_estudiante',
            'numero_intento',
            'respuestas_correctas',
            'nota',
            'nota_maxima',
            'aprobado',
            'estado',
            'fecha',
        )
        read_only_fields = ('fecha',)
        extra_kwargs = {
            # La nota sale como número (6.6) y no como texto ("6.6"),
            # igual que la usa el frontend.
            'nota': {'coerce_to_string': False},
            # Un profesor existe, pero no puede tener intentos: el mensaje
            # por defecto ("objeto no existe") confundiría.
            'estudiante': {
                'error_messages': {
                    'does_not_exist': 'No existe un estudiante con id {pk_value}.',
                },
            },
        }


class RespuestaCuestionarioSerializer(serializers.Serializer):
    """Una respuesta del estudiante: la pregunta y la alternativa que eligió."""

    # Solo se responden preguntas activas: una inactiva ya no está en el banco.
    pregunta = serializers.PrimaryKeyRelatedField(
        queryset=PreguntaTeorica.objects.filter(activa=True),
        error_messages={'does_not_exist': 'No existe una pregunta activa con id {pk_value}.'},
    )
    # null (o sin el campo) = pregunta sin responder; cuenta como error.
    alternativa = serializers.PrimaryKeyRelatedField(
        queryset=Alternativa.objects.all(),
        allow_null=True,
        default=None,
        error_messages={'does_not_exist': 'No existe una alternativa con id {pk_value}.'},
    )

    def validate(self, datos):
        alternativa = datos['alternativa']
        if alternativa is not None and alternativa.pregunta_id != datos['pregunta'].pk:
            raise serializers.ValidationError(
                {'alternativa': 'La alternativa no pertenece a la pregunta.'}
            )
        return datos


class RendirCuestionarioSerializer(serializers.Serializer):
    """
    Lo que envía el estudiante al rendir el cuestionario (tarea B-Q1).

    Solo valida la forma del envío; la nota la calcula el servidor en la
    acción `rendir` de `IntentoCuestionarioViewSet`.
    """

    respuestas = RespuestaCuestionarioSerializer(many=True)
    tiempo_agotado = serializers.BooleanField(default=False)

    def validate_respuestas(self, respuestas):
        cantidad = IntentoCuestionario.PREGUNTAS_POR_INTENTO
        if len(respuestas) != cantidad:
            raise serializers.ValidationError(
                f'Se deben enviar exactamente {cantidad} respuestas.'
            )
        ids = [respuesta['pregunta'].pk for respuesta in respuestas]
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError('Las preguntas no pueden repetirse.')
        return respuestas


# Límites de `respuestas`: el taller con más preguntas tiene 10, y cada texto
# admite lo mismo que en el frontend.
MAXIMO_RESPUESTAS = 30
MAXIMO_CLAVE_RESPUESTA = 60
MAXIMO_TEXTO_RESPUESTA = 12000


class ReflexionSerializer(serializers.ModelSerializer):
    # El estudiante y el taller se reciben por su id; la respuesta agrega
    # el correo y el número para leerla sin buscar los ids.
    correo_estudiante = serializers.EmailField(source='estudiante.correo', read_only=True)
    numero_taller = serializers.IntegerField(source='taller.numero', read_only=True)
    # Si no llega en un PATCH, se conserva; si llega, reemplaza a la anterior.
    respuestas = serializers.DictField(
        child=serializers.CharField(allow_blank=True, max_length=MAXIMO_TEXTO_RESPUESTA),
        required=False,
    )

    def validate_respuestas(self, respuestas):
        if len(respuestas) > MAXIMO_RESPUESTAS:
            raise serializers.ValidationError(
                f'Se admiten hasta {MAXIMO_RESPUESTAS} respuestas.'
            )
        if any(len(clave) > MAXIMO_CLAVE_RESPUESTA for clave in respuestas):
            raise serializers.ValidationError(
                f'Cada clave admite hasta {MAXIMO_CLAVE_RESPUESTA} caracteres.'
            )
        return respuestas

    class Meta:
        model = Reflexion
        fields = (
            'id',
            'estudiante',
            'correo_estudiante',
            'taller',
            'numero_taller',
            'contexto',
            'descripcion',
            'actores',
            'relevancia',
            'respuestas',
            'estado',
            'intentos_usados',
            'fecha_creacion',
            'fecha_actualizacion',
        )
        # `intentos_usados` solo cambia con POST .../pedir-impulso/.
        read_only_fields = ('intentos_usados', 'fecha_creacion', 'fecha_actualizacion')
        extra_kwargs = {
            # Igual que en los intentos: un profesor existe, pero no puede
            # tener reflexiones.
            'estudiante': {
                'error_messages': {
                    'does_not_exist': 'No existe un estudiante con id {pk_value}.',
                },
            },
            'taller': {
                'error_messages': {
                    'does_not_exist': 'No existe un taller con id {pk_value}.',
                },
            },
        }


# ─────────────────────────────────────────────
# Impulso de la IA (docs/ia-impulso.md)
# ─────────────────────────────────────────────

# Datos de `detalle_ia` que el estudiante no recibe: la evaluación con la
# rúbrica es solo para el profesor guía.
DETALLE_SOLO_DOCENTE = (
    'nota_sugerida', 'justificacion_nota', 'rubrica', 'puntaje', 'puntaje_maximo', 'modelo',
    'version_rubrica',
)


class PistaSerializer(serializers.Serializer):
    """Una orientación sobre una pregunta del taller."""

    id = serializers.CharField(max_length=60)
    # Un campo del relato o una pregunta guardada en `respuestas`.
    paso = serializers.RegexField(
        r'^(contexto|descripcion|actores|relevancia|guiding-\d{1,2})$',
        max_length=60,
        error_messages={
            'invalid': 'El paso debe ser un campo del relato o una pregunta del taller (guiding-N).',
        },
    )
    # Clave del criterio de la rúbrica al que apunta (rubricas.py).
    criterio = serializers.CharField(max_length=60, required=False)
    mensaje = serializers.CharField(max_length=1000)


class RevisionDocenteSerializer(serializers.Serializer):
    """Lo que el profesor guía cambia sobre la propuesta de la IA."""

    pistas = PistaSerializer(many=True, max_length=30)
    notas_calificacion = serializers.CharField(max_length=2000, required=False, allow_blank=True)


class RevisarDatosSerializer(serializers.Serializer):
    """
    Petición de POST /api/talleres/<id>/revisar-datos/: las respuestas que
    el estudiante tiene en pantalla, sin guardarlas.

    `textos` es {paso: texto}, con las claves de las preguntas del taller
    (campos del relato o `guiding-N`, como en `respuestas`).
    """

    textos = serializers.DictField(
        child=serializers.CharField(allow_blank=True, trim_whitespace=False, max_length=12000),
        allow_empty=False,
    )

    def validate_textos(self, textos):
        taller = self.context['taller']
        pasos = {clave for clave, _, _ in TALLERES[taller.numero]['preguntas']}
        ajenas = sorted(set(textos) - pasos)
        if ajenas:
            raise serializers.ValidationError(
                f'Estas claves no son preguntas del Taller {taller.numero}: {", ".join(ajenas)}.'
            )
        total = sum(len(texto) for texto in textos.values())
        if total > MAXIMO_CARACTERES:
            raise serializers.ValidationError(
                f'Las respuestas suman {total} caracteres y se revisan hasta {MAXIMO_CARACTERES}.'
            )
        return textos


class RetroalimentacionSerializer(serializers.ModelSerializer):
    correo_estudiante = serializers.EmailField(
        source='reflexion.estudiante.correo',
        read_only=True,
    )
    numero_taller = serializers.IntegerField(
        source='reflexion.taller.numero',
        read_only=True,
    )

    class Meta:
        model = Retroalimentacion
        fields = (
            'id',
            'reflexion',
            'correo_estudiante',
            'numero_taller',
            'propuesta_ia',
            'comentario_docente',
            'estado',
            'detalle_ia',
            'revision_docente',
            'relato',
            'numero_intento',
            'fecha',
        )
        # Los datos del impulso solo los escribe POST .../pedir-impulso/.
        read_only_fields = ('detalle_ia', 'relato', 'numero_intento', 'fecha')
        extra_kwargs = {
            'reflexion': {
                'error_messages': {
                    'does_not_exist': 'No existe una reflexión con id {pk_value}.',
                },
            },
        }

    def validate_revision_docente(self, valor):
        revision = RevisionDocenteSerializer(data=valor)
        revision.is_valid(raise_exception=True)
        return revision.validated_data

    def to_representation(self, instance):
        datos = super().to_representation(instance)
        if self.context.get('ocultar_datos_docentes'):
            # El estudiante no ve la nota sugerida ni la rúbrica, y la
            # revisión del profesor solo cuando está validada.
            datos['detalle_ia'] = {
                clave: valor
                for clave, valor in datos['detalle_ia'].items()
                if clave not in DETALLE_SOLO_DOCENTE
            }
            if instance.estado != 'validated':
                datos['revision_docente'] = {}
        return datos


class EvaluacionSerializer(serializers.ModelSerializer):
    correo_estudiante = serializers.EmailField(source='estudiante.correo', read_only=True)
    numero_taller = serializers.IntegerField(source='taller.numero', read_only=True)

    class Meta:
        model = Evaluacion
        fields = (
            'id',
            'estudiante',
            'correo_estudiante',
            'taller',
            'numero_taller',
            'nota',
            'resultado',
            'fecha',
        )
        # `resultado` lo calcula el modelo desde la nota: si llega en la
        # petición, se ignora.
        read_only_fields = ('resultado', 'fecha')
        extra_kwargs = {
            'estudiante': {
                'error_messages': {
                    'does_not_exist': 'No existe un estudiante con id {pk_value}.',
                },
            },
            'taller': {
                'error_messages': {
                    'does_not_exist': 'No existe un taller con id {pk_value}.',
                },
            },
            'nota': {'coerce_to_string': False},
        }


class EtiquetasField(serializers.Field):
    """
    Las etiquetas se guardan separadas por coma, pero la API las entrega
    y las recibe como lista, igual que `tags` en el frontend.
    """

    def to_representation(self, value):
        return [etiqueta.strip() for etiqueta in value.split(',') if etiqueta.strip()]

    def to_internal_value(self, data):
        if not isinstance(data, list) or not all(isinstance(etiqueta, str) for etiqueta in data):
            raise serializers.ValidationError('Debe ser una lista de textos.')
        if any(',' in etiqueta for etiqueta in data):
            raise serializers.ValidationError('Una etiqueta no puede contener comas.')
        texto = ', '.join(etiqueta.strip() for etiqueta in data if etiqueta.strip())
        if len(texto) > Innovacion._meta.get_field('etiquetas').max_length:
            raise serializers.ValidationError('Las etiquetas superan el largo permitido.')
        return texto


class PasoInnovacionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PasoInnovacion
        fields = ('id', 'orden', 'texto')


class InnovacionSerializer(serializers.ModelSerializer):
    # Los pasos van dentro del mismo JSON. Son de solo lectura: por ahora
    # se cargan desde el admin, igual que las alternativas.
    pasos = PasoInnovacionSerializer(many=True, read_only=True)
    etiquetas = EtiquetasField(required=False)
    # default=None: el caso puede no tener autor (SET_NULL).
    correo_autor = serializers.EmailField(source='autor.correo', read_only=True, default=None)

    class Meta:
        model = Innovacion
        fields = (
            'id',
            'titulo',
            'categoria',
            'resumen',
            'contexto',
            'desafio',
            'actuacion',
            'pasos',
            'impacto_esperado',
            'etiquetas',
            'autor',
            'correo_autor',
            'publicada',
            'fecha_creacion',
            'fecha_actualizacion',
        )
        read_only_fields = ('fecha_creacion', 'fecha_actualizacion')
        extra_kwargs = {
            # Un estudiante existe, pero no puede ser autor de un caso.
            'autor': {
                'error_messages': {
                    'does_not_exist': 'No existe un profesor guía o administrador con id {pk_value}.',
                },
            },
        }
