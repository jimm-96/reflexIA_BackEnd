from django.urls import path, include, re_path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register(r'usuarios', views.UsuarioAutorizadoViewSet)
# Usa el mismo modelo que `usuarios`: necesita su propio nombre de ruta.
router.register(r'estudiantes', views.EstudianteViewSet, basename='estudiante')
router.register(r'talleres', views.TallerViewSet)
router.register(r'preguntas', views.PreguntaTeoricaViewSet)
router.register(r'intentos-cuestionario', views.IntentoCuestionarioViewSet)
router.register(r'reflexiones', views.ReflexionViewSet)
router.register(r'retroalimentaciones', views.RetroalimentacionViewSet)
router.register(r'evaluaciones', views.EvaluacionViewSet)
router.register(r'innovaciones', views.InnovacionViewSet)

urlpatterns = [
    # Autenticación (HU-08): obtener un token y consultar la sesión actual.
    path('auth/token/', views.IniciarSesionView.as_view(), name='auth-token'),
    path('auth/yo/', views.UsuarioActualView.as_view(), name='auth-yo'),
    path('auth/salir/', views.CerrarSesionView.as_view(), name='auth-salir'),
    # Contraseñas por correo (docs/correo-brevo.md). Las dos primeras son
    # públicas: quien las usa aún no puede iniciar sesión.
    path('auth/crear-contrasena/', views.CrearContrasenaView.as_view(), name='auth-crear-contrasena'),
    path('auth/recuperar/', views.RecuperarContrasenaView.as_view(), name='auth-recuperar'),
    path('auth/cambiar-contrasena/', views.CambiarContrasenaView.as_view(), name='auth-cambiar-contrasena'),
    # Ruta pública para Render y Locust: responde 200 si la API está en línea.
    path('salud/', views.SaludView.as_view(), name='salud'),
    path('', include(router.urls)),
    # Debe ir al final: cualquier otra ruta de /api/ responde 404 en JSON.
    # Solo atrapa rutas terminadas en "/", así /api/talleres (sin "/")
    # sigue redirigiendo a /api/talleres/ (APPEND_SLASH).
    re_path(r'^.*/$', views.RutaNoEncontradaView.as_view(), name='ruta-no-encontrada'),
]
