import logging
import math

from django.contrib.auth import get_user_model, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import filters, viewsets
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import action
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.exceptions import ErrorDetail, NotFound, PermissionDenied, Throttled, ValidationError
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle, UserRateThrottle
from rest_framework.views import APIView

from .authentication import esta_vencido, vencimiento
from .bloqueo_login import (
    CuentaBloqueada,
    desbloquear,
    limpiar_fallos,
    mensaje_de_fallo,
    registrar_fallo,
    segundos_de_bloqueo,
)
from .calificacion import aprueba, calcular_nota
from .correos import (
    AccesoRevocado,
    CorreoNoEnviado,
    CuentaYaActivada,
    EnlaceInvalido,
    enviar_invitacion,
    enviar_recuperacion,
)
from .cuentas import (
    anotar_cuenta_activada,
    cuenta_de,
    es_administrada_a_mano,
    esta_activada,
    obtener_o_crear_cuenta,
)
from .datos_sensibles import revisar_textos
from .impulsos_ia import evaluacion_anterior, evaluar_taller, revisar_antes_de_enviar, revisar_cambios
from .models import (
    Evaluacion,
    Innovacion,
    IntentoCuestionario,
    PreguntaTeorica,
    Reflexion,
    Retroalimentacion,
    Taller,
    UsuarioAutorizado,
)
from .rubricas import TALLERES
from .permissions import (
    EsAdministrador,
    EsEstudiante,
    EstaEnWhitelist,
    PermisoPorRol,
    es_superusuario,
    obtener_usuario_reflexia,
)
from .serializers import (
    CambiarContrasenaSerializer,
    CrearContrasenaSerializer,
    EstudianteSerializer,
    EvaluacionSerializer,
    InnovacionSerializer,
    IntentoCuestionarioSerializer,
    NombrePropioSerializer,
    PreguntaTeoricaEstudianteSerializer,
    PreguntaTeoricaSerializer,
    RecuperarContrasenaSerializer,
    ReflexionSerializer,
    RendirCuestionarioSerializer,
    RetroalimentacionSerializer,
    RevisarDatosSerializer,
    TallerSerializer,
    UsuarioAutorizadoSerializer,
)

logger = logging.getLogger(__name__)

# Roles de la whitelist (UsuarioAutorizado.ROL_CHOICES).
ESTUDIANTE = 'student'
PROFESOR = 'teacher'
ADMINISTRADOR = 'admin'


# ─────────────────────────────────────────────
# Bases con permisos
# ─────────────────────────────────────────────


class ViewSetConRoles(viewsets.ModelViewSet):
    """
    ModelViewSet que exige whitelist activa y un rol permitido (RN-01, RN-02).

    Cada ViewSet hijo declara qué roles pueden leer, crear y editar. Los
    roles siguen la matriz de permisos del frontend
    (docs/especificacion/03-actores-y-permisos.md). Los superusuarios de
    Django pueden hacer todo, igual que en el panel de administración.
    """

    permission_classes = [EstaEnWhitelist, PermisoPorRol]
    roles_lectura = frozenset()
    roles_creacion = frozenset()
    roles_edicion = frozenset()

    @property
    def usuario_reflexia(self):
        return obtener_usuario_reflexia(self.request)

    def es_estudiante(self):
        if es_superusuario(self.request):
            return False
        usuario = self.usuario_reflexia
        return usuario is not None and usuario.rol == ESTUDIANTE


class RegistrosPropiosMixin:
    """
    Un estudiante solo ve y modifica sus propios registros.

    - Al listar o ver el detalle, solo recibe los suyos; los de otro
      estudiante responden 404, como si no existieran.
    - Al crear o modificar, no puede asignar el registro a otro estudiante.

    `campo_estudiante` es el camino desde el modelo hasta el estudiante
    dueño del registro (por ejemplo, 'reflexion__estudiante').
    """

    campo_estudiante = 'estudiante'
    mensaje_ajeno = 'Solo puedes registrar datos a tu nombre.'

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.es_estudiante():
            queryset = queryset.filter(**{self.campo_estudiante: self.usuario_reflexia})
        return queryset

    def validar_dueno(self, serializer):
        if not self.es_estudiante():
            return
        estudiante = serializer.validated_data.get('estudiante')
        if estudiante is not None and estudiante != self.usuario_reflexia:
            raise PermissionDenied(self.mensaje_ajeno)

    def perform_create(self, serializer):
        self.validar_dueno(serializer)
        serializer.save()

    def perform_update(self, serializer):
        self.validar_dueno(serializer)
        serializer.save()


# ─────────────────────────────────────────────
# Sesión
# ─────────────────────────────────────────────


class UsuarioActualView(GenericAPIView):
    """
    GET /api/auth/yo/: quién soy y con qué rol (HU-08).

    Equivale a `verifyUserAccess` del frontend: confirma que el correo de
    la sesión está activo en la whitelist y devuelve su rol, para que el
    frontend sepa a qué panel redirigir.

    `id` es el de `UsuarioAutorizado` (no el de la cuenta de Django): es el
    que el frontend envía como `estudiante` al crear una reflexión o un
    intento. Un superusuario sin whitelist recibe `null`.

    PATCH /api/auth/yo/: cambia el nombre propio ("Mi cuenta" y el modal de
    bienvenida). Recibe solo `nombre`: si vienen `correo`, `rol` o `estado`,
    se ignoran. Responde lo mismo que GET, con el nombre nuevo.
    """

    permission_classes = [EstaEnWhitelist]
    serializer_class = NombrePropioSerializer

    def get_object(self):
        # El registro de la whitelist de quien hace la petición. La API
        # navegable lo usa para llenar el formulario con el nombre actual.
        return obtener_usuario_reflexia(self.request)

    def get(self, request):
        return Response(self._datos(request, self.get_object()))

    def patch(self, request):
        usuario = self.get_object()
        if usuario is None:
            # Un superusuario sin correo en la whitelist no tiene dónde guardarlo.
            raise PermissionDenied(
                'Tu cuenta no tiene un correo en la whitelist: no hay dónde guardar el nombre.'
            )

        serializer = self.get_serializer(usuario, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(self._datos(request, usuario))

    def _datos(self, request, usuario):
        return {
            'id': usuario.id if usuario else None,
            'correo': usuario.correo if usuario else request.user.email,
            'nombre': usuario.nombre if usuario else request.user.get_full_name(),
            'rol': usuario.rol if usuario else None,
            'es_superusuario': es_superusuario(request),
        }


class IniciarSesionView(ObtainAuthToken):
    """
    POST /api/auth/token/: recibe `username` y `password` y entrega el token.

    Igual que la vista de DRF, pero si el token guardado ya venció
    (authentication.py), lo reemplaza por uno nuevo: sin esto, el login
    entregaría un token que la API rechaza de inmediato. La respuesta
    incluye `vence`, la fecha y hora en que hay que volver a entrar.

    Tras LOGIN_INTENTOS_MAXIMOS contraseñas incorrectas, el correo queda
    bloqueado LOGIN_BLOQUEO_MINUTOS (bloqueo_login.py). Cada fallo avisa
    cuántos intentos quedan.
    """

    def post(self, request, *args, **kwargs):
        correo = request.data.get('username', '') if hasattr(request.data, 'get') else ''

        segundos = segundos_de_bloqueo(correo)
        if segundos:
            raise CuentaBloqueada(segundos)

        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except ValidationError as error:
            # Solo cuenta como intento una contraseña incorrecta, no un
            # formulario incompleto (por ejemplo, sin contraseña).
            generales = error.detail.get('non_field_errors', []) if isinstance(error.detail, dict) else []
            if not any(getattr(e, 'code', None) == 'authorization' for e in generales):
                raise
            restantes = registrar_fallo(correo)
            if restantes == 0:
                raise CuentaBloqueada(segundos_de_bloqueo(correo))
            raise ValidationError(
                {'non_field_errors': [ErrorDetail(mensaje_de_fallo(restantes), code='intentos_restantes')]}
            )

        usuario = serializer.validated_data['user']
        limpiar_fallos(correo)

        token, _ = Token.objects.get_or_create(user=usuario)
        if esta_vencido(token):
            token.delete()
            token = Token.objects.create(user=usuario)

        return Response({'token': token.key, 'vence': vencimiento(token)})


class CerrarSesionView(APIView):
    """
    POST /api/auth/salir/: cierra la sesión borrando el token.

    DRF entrega un solo token por cuenta, así que se cierra la sesión en
    todos los equipos donde se haya iniciado. El próximo login entrega un
    token nuevo. También cierra la sesión de Django de la API navegable.

    Basta con haber iniciado sesión: un correo revocado también puede salir.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        logout(request)
        return Response({'mensaje': 'Sesión cerrada.'})


# ─────────────────────────────────────────────
# Contraseñas por correo (docs/correo-brevo.md)
# ─────────────────────────────────────────────


def _validar_contrasena(password, cuenta, campo):
    """Aplica los validadores de Django (largo, muy común, solo números, parecida al correo)."""
    try:
        validate_password(password, user=cuenta)
    except DjangoValidationError as error:
        raise ValidationError({campo: error.messages})


def _cuenta_del_enlace(uid, token):
    """La cuenta del enlace del correo. Si el enlace no sirve, 400 `enlace_invalido`."""
    try:
        cuenta = get_user_model().objects.get(pk=force_str(urlsafe_base64_decode(uid)))
    except (TypeError, ValueError, OverflowError, DjangoValidationError, get_user_model().DoesNotExist):
        raise EnlaceInvalido()
    if es_administrada_a_mano(cuenta) or not default_token_generator.check_token(cuenta, token):
        raise EnlaceInvalido()
    return cuenta


class CrearContrasenaView(GenericAPIView):
    """
    POST /api/auth/crear-contrasena/: crea la contraseña con el enlace del correo.

    Recibe `uid` y `token` (vienen en el enlace de la invitación o de la
    recuperación) y `password`. Es pública: quien tiene el enlace aún no
    puede iniciar sesión.

    - Enlace inválido, ya usado o vencido (72 horas): 400 `enlace_invalido`.
    - Contraseña que no cumple los validadores de Django: 400 `validacion`,
      con los motivos en `campos.password`.

    Al guardarla, el enlace deja de servir y se cierran las sesiones abiertas
    de esa cuenta: si alguien conocía la contraseña anterior, queda fuera.
    También se borra el bloqueo del login por contraseñas incorrectas: quien
    lo recuperó puede entrar de inmediato con la nueva.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = CrearContrasenaSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data

        cuenta = _cuenta_del_enlace(datos['uid'], datos['token'])
        _validar_contrasena(datos['password'], cuenta, 'password')

        cuenta.set_password(datos['password'])
        cuenta.save(update_fields=['password'])
        Token.objects.filter(user=cuenta).delete()
        desbloquear(cuenta.username)
        return Response({'mensaje': 'Tu contraseña quedó guardada. Ya puedes iniciar sesión con tu correo.'})


class LimiteRecuperarPorIP(AnonRateThrottle):
    # 10 pedidos por hora desde una misma IP (settings.DEFAULT_THROTTLE_RATES).
    scope = 'recuperar_ip'


class LimiteRecuperarPorCorreo(SimpleRateThrottle):
    """3 pedidos por hora para un mismo correo, aunque lleguen de varias IP."""

    scope = 'recuperar_correo'

    def get_cache_key(self, request, view):
        correo = request.data.get('correo') if hasattr(request.data, 'get') else None
        if not isinstance(correo, str) or not correo.strip():
            return None  # Sin correo no se cuenta: la vista responde 400.
        return self.cache_format % {'scope': self.scope, 'ident': correo.strip().lower()}


class RecuperarContrasenaView(GenericAPIView):
    """
    POST /api/auth/recuperar/: envía un enlace para crear una nueva contraseña.

    Recibe `correo`. **Siempre responde lo mismo**, exista o no el correo,
    para no revelar quién está en la whitelist. Solo envía el correo si está
    activo en la whitelist y su cuenta no se administra a mano:

    - si la cuenta ya tenía contraseña, el correo de recuperación;
    - si aún no la creó, la invitación (sirve igual para crearla).

    Un envío fallido solo queda en el log: la respuesta no puede decirlo sin
    revelar que el correo existe.

    Límites (cada pedido puede gastar un correo del cupo diario de Brevo):
    10 por hora desde una IP y 3 por hora para un mismo correo. Al pasarlos,
    429 `demasiadas_peticiones`.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = RecuperarContrasenaSerializer
    throttle_classes = [LimiteRecuperarPorIP, LimiteRecuperarPorCorreo]

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        correo = serializer.validated_data['correo'].strip().lower()

        autorizado = UsuarioAutorizado.objects.filter(correo=correo, estado='active').exists()
        cuenta = cuenta_de(correo) if autorizado else None
        if cuenta is not None and not es_administrada_a_mano(cuenta):
            try:
                if esta_activada(cuenta):
                    enviar_recuperacion(cuenta)
                else:
                    enviar_invitacion(cuenta)
            except Exception:
                logger.exception('No se pudo enviar el correo de recuperación a la cuenta %s', cuenta.pk)

        return Response({
            'mensaje': (
                'Si el correo está autorizado en ReflexIA, te enviamos un enlace para '
                'crear una nueva contraseña. Revisa también la carpeta de spam.'
            ),
        })

    def throttled(self, request, wait):
        minutos = max(1, math.ceil((wait or 60) / 60))
        unidad = 'minuto' if minutos == 1 else 'minutos'
        raise Throttled(
            wait,
            detail=f'Pediste demasiados enlaces. Vuelve a intentarlo en {minutos} {unidad}.',
        )


class CambiarContrasenaView(GenericAPIView):
    """
    POST /api/auth/cambiar-contrasena/: cambia la contraseña con la sesión iniciada.

    Recibe `password_actual` y `password_nueva`. La nueva pasa por los
    validadores de Django.

    Responde un **token nuevo** (`token` y `vence`, como el login): la
    contraseña nueva cierra la sesión en los otros equipos, y el frontend
    sigue con el token nuevo en este.
    """

    permission_classes = [EstaEnWhitelist]
    serializer_class = CambiarContrasenaSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data
        cuenta = request.user

        if not cuenta.check_password(datos['password_actual']):
            raise ValidationError({'password_actual': ['La contraseña actual no es correcta.']})
        _validar_contrasena(datos['password_nueva'], cuenta, 'password_nueva')

        cuenta.set_password(datos['password_nueva'])
        cuenta.save(update_fields=['password'])

        Token.objects.filter(user=cuenta).delete()
        token = Token.objects.create(user=cuenta)
        # En la API navegable (sesión de Django), mantiene la sesión abierta.
        if isinstance(request.successful_authenticator, SessionAuthentication):
            update_session_auth_hash(request, cuenta)

        return Response({
            'mensaje': 'Tu contraseña cambió.',
            'token': token.key,
            'vence': vencimiento(token),
        })


class RutaNoEncontradaView(APIView):
    """
    Responde 404 en JSON a cualquier ruta de /api/ que no existe.

    Sin esta vista, Django devolvería su página HTML de error, y el
    frontend esperaría JSON. No exige sesión: una ruta inexistente responde
    lo mismo a todos.
    """

    authentication_classes = []
    permission_classes = []

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        raise NotFound(f'La ruta {request.path} no existe en la API.')


class SaludView(APIView):
    """
    GET /api/salud/: responde 200 si la API está en línea.

    Es la única ruta pública de la API. Render la consulta para saber si el
    servicio está vivo, y Locust la usa en las pruebas de carga. No revisa
    credenciales: un token inválido o vencido no la hace fallar.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({'estado': 'ok'})


class InicioView(APIView):
    """
    GET /: presenta el servicio y dice dónde están la API, la salud y el admin.

    Antes la raíz respondía "Not Found", y es lo primero que abre quien
    visita la URL pública. Igual que `SaludView`, no pide credenciales.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            'nombre': 'API de ReflexIA',
            'estado': 'ok',
            'api': '/api/',
            'salud': '/api/salud/',
            'admin': '/admin/',
        })


# ─────────────────────────────────────────────
# Recursos
# ─────────────────────────────────────────────


class UsuarioAutorizadoViewSet(ViewSetConRoles):
    # Gestión de la whitelist: solo el administrador (HU-01).
    queryset = UsuarioAutorizado.objects.all()
    serializer_class = UsuarioAutorizadoSerializer
    roles_lectura = {ADMINISTRADOR}
    roles_creacion = {ADMINISTRADOR}
    roles_edicion = {ADMINISTRADOR}

    def get_queryset(self):
        # `cuenta_activada` de todos los correos en una sola consulta.
        return anotar_cuenta_activada(super().get_queryset())

    @action(detail=True, methods=['post'], permission_classes=[EstaEnWhitelist, EsAdministrador])
    def invitar(self, request, pk=None):
        """
        POST /api/usuarios/<id>/invitar/: reenvía la invitación por correo.

        Es el respaldo del envío automático: para un enlace vencido, un envío
        fallido o el cupo diario agotado. Un enlace nuevo no anula el anterior.

        - Cuenta que ya creó su contraseña: 409 `cuenta_activada`.
        - Correo revocado: 409 `acceso_revocado`.
        - Brevo no envía el correo: 503 `correo_no_enviado`.
        """
        usuario = self.get_object()
        if usuario.estado != 'active':
            raise AccesoRevocado()

        cuenta = obtener_o_crear_cuenta(usuario.correo)
        if es_administrada_a_mano(cuenta) or esta_activada(cuenta):
            raise CuentaYaActivada()

        try:
            enviar_invitacion(cuenta)
        except Exception:
            logger.exception('No se pudo reenviar la invitación al usuario autorizado %s', usuario.pk)
            raise CorreoNoEnviado()

        return Response({'mensaje': f'Invitación enviada a {usuario.correo}.'})


class EstudianteViewSet(ViewSetConRoles):
    # El profesor guía ve a todos los estudiantes activos, también a los que
    # aún no tienen actividad (panel docente, tarea B-8). Es de solo lectura:
    # la whitelist se sigue gestionando en /api/usuarios/.
    queryset = UsuarioAutorizado.objects.filter(rol='student', estado='active')
    serializer_class = EstudianteSerializer
    http_method_names = ['get', 'head', 'options']
    roles_lectura = {PROFESOR}


class LimiteRevisionesPorEstudiante(UserRateThrottle):
    # 20 revisiones por hora por estudiante (settings.DEFAULT_THROTTLE_RATES):
    # cada una puede llamar a la IA.
    scope = 'revisar_datos'


class TallerViewSet(ViewSetConRoles):
    # El estudiante consulta los talleres; el profesor guía define su
    # estructura, plazo e intentos (HU-06, HU-09).
    queryset = Taller.objects.all()
    serializer_class = TallerSerializer
    roles_lectura = {ESTUDIANTE, PROFESOR}
    roles_creacion = {PROFESOR}
    roles_edicion = {PROFESOR}

    @action(
        detail=True,
        methods=['post'],
        url_path='revisar-datos',
        permission_classes=[EstaEnWhitelist, EsEstudiante],
        throttle_classes=[LimiteRevisionesPorEstudiante],
    )
    def revisar_datos(self, request, pk=None):
        """
        POST /api/talleres/<id>/revisar-datos/: busca datos sensibles en las
        respuestas que el estudiante tiene en pantalla, sin guardarlas (HU-05).

        Primero las reglas locales; si no encuentran nada, la IA. Responde
        `revision` (reglas, completa o solo_reglas), `hallazgos` y `mensaje`.
        Detalles en docs/ia-impulso.md.
        """
        taller = self.get_object()
        if taller.numero not in TALLERES:
            raise ValidationError('Este taller no tiene preguntas para revisar.')
        serializer = RevisarDatosSerializer(data=request.data, context={'taller': taller})
        serializer.is_valid(raise_exception=True)
        return Response(revisar_textos(taller.numero, serializer.validated_data['textos']))

    def throttled(self, request, wait):
        # Solo `revisar-datos` tiene límite por tiempo en este ViewSet.
        minutos = max(1, math.ceil((wait or 60) / 60))
        unidad = 'minuto' if minutos == 1 else 'minutos'
        raise Throttled(
            wait,
            detail=f'Revisaste demasiadas veces seguidas. Vuelve a intentarlo en {minutos} {unidad}.',
        )


class PreguntaTeoricaViewSet(ViewSetConRoles):
    # prefetch_related trae todas las alternativas en una sola consulta,
    # en vez de hacer una consulta por cada pregunta.
    queryset = PreguntaTeorica.objects.prefetch_related('alternativas')
    serializer_class = PreguntaTeoricaSerializer
    roles_lectura = {ESTUDIANTE, PROFESOR}
    roles_creacion = {PROFESOR}
    roles_edicion = {PROFESOR}

    def get_queryset(self):
        queryset = super().get_queryset()
        # El estudiante solo recibe las preguntas que están en uso.
        if self.es_estudiante():
            queryset = queryset.filter(activa=True)
        return queryset

    def get_serializer_class(self):
        # El estudiante no debe ver qué alternativa es la correcta.
        if self.es_estudiante():
            return PreguntaTeoricaEstudianteSerializer
        return super().get_serializer_class()


class IntentoCuestionarioViewSet(RegistrosPropiosMixin, ViewSetConRoles):
    # select_related trae el estudiante de cada intento en la misma
    # consulta, porque la respuesta incluye su correo.
    queryset = IntentoCuestionario.objects.select_related('estudiante')
    serializer_class = IntentoCuestionarioSerializer
    # El estudiante ve sus intentos; el profesor guía los ve todos para el
    # seguimiento. El estudiante registra un intento solo con `rendir`, que
    # calcula la nota en el servidor: el POST normal queda para el
    # superusuario (B-Q1). Un intento rendido no se modifica: queda como
    # registro (solo un superusuario puede corregirlo).
    roles_lectura = {ESTUDIANTE, PROFESOR}
    roles_creacion = frozenset()
    roles_edicion = frozenset()
    mensaje_ajeno = 'Solo puedes registrar tus propios intentos.'

    @action(detail=False, methods=['post'], permission_classes=[EstaEnWhitelist, EsEstudiante])
    def rendir(self, request):
        """
        POST /api/intentos-cuestionario/rendir/: corrige el cuestionario y
        guarda el intento (tarea B-Q1).

        El estudiante envía solo sus respuestas; el número de intento, los
        aciertos, la nota y la aprobación los calcula el servidor con las
        reglas de `calificacion.py`, así no se pueden manipular.
        """
        # EsEstudiante deja pasar al superusuario, pero sin whitelist no
        # tiene a nombre de quién guardar el intento.
        if not self.es_estudiante():
            raise PermissionDenied('Solo un estudiante puede rendir el cuestionario.')
        envio = RendirCuestionarioSerializer(data=request.data)
        envio.is_valid(raise_exception=True)
        respuestas = envio.validated_data['respuestas']
        # Una pregunta sin responder (alternativa null) cuenta como incorrecta.
        correctas = sum(
            1 for respuesta in respuestas
            if respuesta['alternativa'] is not None and respuesta['alternativa'].es_correcta
        )

        with transaction.atomic():
            # Bloquea la fila del estudiante: dos envíos a la vez (doble clic)
            # se atienden en orden y no repiten el número de intento.
            estudiante = UsuarioAutorizado.objects.select_for_update().get(
                pk=self.usuario_reflexia.pk
            )
            anteriores = IntentoCuestionario.objects.filter(estudiante=estudiante)
            if anteriores.filter(aprobado=True).exists():
                raise ValidationError('Ya aprobaste la evaluación.')
            maximo = IntentoCuestionario.MAXIMO_INTENTOS
            usados = anteriores.count()
            if usados >= maximo:
                raise ValidationError(
                    f'Usaste los {maximo} intentos sin aprobar y la evaluación quedó bloqueada.'
                )
            numero_intento = usados + 1
            intento = IntentoCuestionario.objects.create(
                estudiante=estudiante,
                numero_intento=numero_intento,
                respuestas_correctas=correctas,
                nota=calcular_nota(correctas, numero_intento),
                aprobado=aprueba(correctas),
                estado='timed-out' if envio.validated_data['tiempo_agotado'] else 'completed',
            )

        return Response(IntentoCuestionarioSerializer(intento).data, status=201)


# Mismo mensaje que la restricción del modelo (una reflexión por taller).
MENSAJE_REFLEXION_REPETIDA = next(
    restriccion.violation_error_message
    for restriccion in Reflexion._meta.constraints
    if restriccion.name == 'reflexion_unica_por_taller'
)


class LimiteImpulsosPorEstudiante(UserRateThrottle):
    # 10 pedidos por hora por estudiante (settings.DEFAULT_THROTTLE_RATES):
    # cada uno llama a la IA, y su plan gratuito tiene un cupo diario.
    scope = 'impulsos'


class ReflexionViewSet(RegistrosPropiosMixin, ViewSetConRoles):
    # select_related trae el estudiante y el taller de cada reflexión en
    # la misma consulta, porque la respuesta incluye el correo y el número.
    queryset = Reflexion.objects.select_related('estudiante', 'taller')
    serializer_class = ReflexionSerializer
    # El estudiante escribe sus reflexiones; el profesor guía las lee
    # para revisarlas (HU-02, HU-03).
    roles_lectura = {ESTUDIANTE, PROFESOR}
    roles_creacion = {ESTUDIANTE}
    roles_edicion = {ESTUDIANTE}
    mensaje_ajeno = 'Solo puedes escribir tus propias reflexiones.'

    # Reglas del estudiante (tarea B-I2): sin ellas podría saltarse el
    # límite de intentos o marcar su reflexión como revisada.

    def perform_create(self, serializer):
        if self.es_estudiante() and serializer.validated_data.get('estado', 'draft') != 'draft':
            raise ValidationError({'estado': ['Una reflexión nueva parte como borrador.']})
        try:
            # El punto de guardado deja la transacción usable si la base rechaza la fila.
            with transaction.atomic():
                super().perform_create(serializer)
        except IntegrityError:
            # Dos peticiones simultáneas (doble clic al guardar el primer
            # borrador) pasan las dos la validación de "una reflexión por
            # taller", y la base rechaza la segunda. Sin esto respondía 500;
            # lo encontró la prueba de carga E2 (C-2).
            raise ValidationError(MENSAJE_REFLEXION_REPETIDA)

    def perform_update(self, serializer):
        if self.es_estudiante():
            actual = serializer.instance
            nuevo = serializer.validated_data.get('estado', actual.estado)
            if nuevo != actual.estado and (actual.estado, nuevo) != ('draft', 'submitted'):
                raise ValidationError({'estado': ['Solo puedes enviar un borrador.']})
            # Mover la reflexión a otro taller dejaría crear una nueva en el
            # original, con los intentos en cero.
            if serializer.validated_data.get('taller', actual.taller) != actual.taller:
                raise ValidationError({'taller': ['No puedes cambiar el taller de una reflexión.']})
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        # Eliminarla borraría sus impulsos y devolvería los intentos.
        if self.es_estudiante():
            raise PermissionDenied('No puedes eliminar tus reflexiones.')
        instance.delete()

    # Permisos propios: sin ellos, una acción extra usaría `roles_lectura`
    # y el profesor guía también podría pedir impulsos.
    @action(
        detail=True,
        methods=['post'],
        url_path='pedir-impulso',
        permission_classes=[EstaEnWhitelist, EsEstudiante],
        throttle_classes=[LimiteImpulsosPorEstudiante],
    )
    def pedir_impulso(self, request, pk=None):
        """
        POST /api/reflexiones/<id>/pedir-impulso/: "El Impulso" con IA.

        La IA evalúa el taller con la rúbrica de la profesora; el servidor
        calcula la nota sugerida, guarda el impulso con una copia de las
        respuestas y descuenta un intento de revisión. Es la única forma de
        gastar intentos: guardar un borrador nunca los descuenta (HU-03).

        Si algo falla antes de guardar (respuestas cortas, datos sensibles,
        IA no disponible), no se descuenta nada. Detalles en docs/ia-impulso.md.
        """
        # Aplica el filtro de registros propios: la de otro estudiante es 404.
        propia = self.get_object()
        if request.data.get('confirmo_anonimizacion') is not True:
            raise ValidationError(
                {'confirmo_anonimizacion': ['Confirma que revisaste y anonimizaste los datos sensibles.']}
            )
        self._revisar_intentos(propia)
        respuestas = revisar_antes_de_enviar(propia)
        # El impulso anterior: sin cambios no se gasta un intento, y los
        # criterios con respuestas iguales conservan su nivel.
        ultimo = (
            propia.retroalimentaciones.filter(numero_intento__isnull=False)
            .order_by('-numero_intento').first()
        )
        anterior = evaluacion_anterior(ultimo, propia.taller.numero)
        revisar_cambios(anterior, respuestas)
        # Las respuestas tal como las evaluó la IA.
        relato = {
            campo: getattr(propia, campo)
            for campo in ('contexto', 'descripcion', 'actores', 'relevancia', 'respuestas')
        }

        # La IA puede tardar varios segundos: se llama fuera de la
        # transacción, para no dejar la fila bloqueada mientras tanto.
        resultado = evaluar_taller(propia, respuestas, anterior)

        with transaction.atomic():
            # Bloquea la fila: dos peticiones a la vez (doble clic) se
            # atienden en orden y no pueden pasar el límite.
            reflexion = Reflexion.objects.select_for_update().get(pk=propia.pk)
            maximos = self._revisar_intentos(reflexion)
            reflexion.intentos_usados += 1
            reflexion.save(update_fields=['intentos_usados', 'fecha_actualizacion'])
            retroalimentacion = Retroalimentacion.objects.create(
                reflexion=reflexion,
                propuesta_ia=resultado['comentario_general'],
                detalle_ia=resultado['detalle_ia'],
                relato=relato,
                numero_intento=reflexion.intentos_usados,
            )

        return Response(
            {
                'retroalimentacion': RetroalimentacionSerializer(
                    retroalimentacion,
                    context={'ocultar_datos_docentes': self.es_estudiante()},
                ).data,
                'intentos_usados': reflexion.intentos_usados,
                'intentos_maximos': maximos,
            },
            status=201,
        )

    def _revisar_intentos(self, reflexion):
        """Rechaza el pedido si ya no quedan intentos; devuelve el máximo del taller."""
        maximos = reflexion.taller.intentos_maximos
        if reflexion.intentos_usados >= maximos:
            raise ValidationError(f'Ya usaste los {maximos} intentos de revisión de este taller.')
        return maximos

    def throttled(self, request, wait):
        # Solo `pedir-impulso` tiene límite por tiempo en este ViewSet.
        minutos = max(1, math.ceil((wait or 60) / 60))
        unidad = 'minuto' if minutos == 1 else 'minutos'
        raise Throttled(
            wait,
            detail=f'Pediste demasiados impulsos seguidos. Vuelve a intentarlo en {minutos} {unidad}.',
        )


class RetroalimentacionViewSet(RegistrosPropiosMixin, ViewSetConRoles):
    queryset = Retroalimentacion.objects.select_related(
        'reflexion',
        'reflexion__estudiante',
        'reflexion__taller',
    )
    serializer_class = RetroalimentacionSerializer
    # El profesor guía revisa y valida la retroalimentación; el estudiante
    # solo lee la de sus propias reflexiones (HU-02).
    roles_lectura = {ESTUDIANTE, PROFESOR}
    roles_creacion = {PROFESOR}
    roles_edicion = {PROFESOR}
    campo_estudiante = 'reflexion__estudiante'

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        contexto['ocultar_datos_docentes'] = self.es_estudiante()
        return contexto


class EvaluacionViewSet(RegistrosPropiosMixin, ViewSetConRoles):
    queryset = Evaluacion.objects.select_related('estudiante', 'taller')
    serializer_class = EvaluacionSerializer
    # Solo el profesor guía escribe notas oficiales; el estudiante ve
    # las suyas.
    roles_lectura = {ESTUDIANTE, PROFESOR}
    roles_creacion = {PROFESOR}
    roles_edicion = {PROFESOR}


class InnovacionViewSet(ViewSetConRoles):
    # select_related trae el autor en la misma consulta y prefetch_related
    # trae los pasos de todas las innovaciones en una sola consulta.
    queryset = Innovacion.objects.select_related('autor').prefetch_related('pasos')
    serializer_class = InnovacionSerializer
    # ?search=<texto> busca en los mismos campos que el buscador del
    # frontend; la categoría se filtra aparte con ?categoria=.
    filter_backends = [filters.SearchFilter]
    search_fields = ['titulo', 'resumen', 'contexto', 'etiquetas']
    # El estudiante consulta la biblioteca; el profesor guía revisa,
    # anonimiza y publica (HU-07, DEC-14).
    roles_lectura = {ESTUDIANTE, PROFESOR}
    roles_creacion = {PROFESOR}
    roles_edicion = {PROFESOR}

    def get_queryset(self):
        queryset = super().get_queryset()
        parametros = self.request.query_params

        # El estudiante solo ve los casos publicados.
        if self.es_estudiante():
            queryset = queryset.filter(publicada=True)

        # ?categoria=<valor> deja solo los casos de esa categoría (HU-07).
        categoria = parametros.get('categoria')
        if categoria:
            categorias = dict(Innovacion.CATEGORIA_CHOICES)
            if categoria not in categorias:
                opciones = ', '.join(categorias)
                raise ValidationError({
                    'categoria': [f'"{categoria}" no es una categoría válida. Usa una de estas: {opciones}.'],
                })
            queryset = queryset.filter(categoria=categoria)

        # ?publicada=true|false separa los casos publicados de los borradores.
        publicada = parametros.get('publicada')
        if publicada:
            if publicada.lower() not in ('true', 'false'):
                raise ValidationError({'publicada': ['Debe ser "true" o "false".']})
            queryset = queryset.filter(publicada=publicada.lower() == 'true')

        return queryset
