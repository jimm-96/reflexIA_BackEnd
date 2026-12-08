# Autenticación y permisos por rol

Etapa 9 del [plan incremental](./plan-incremental.md). Rama: `autenticacion-permisos` (PR #13).

## Por qué

Hasta la etapa 8, la API respondía a cualquiera, sin iniciar sesión. Las reglas de acceso existían solo en el frontend:

- `authService.signInUser`: correo `@ucen.cl`, contraseña correcta y correo **activo** en la whitelist.
- La guarda de rutas `RequireAuth`: cada rol entra solo a su área (`/admin`, `/docente`, `/estudiante`).

Una regla que vive solo en el navegador se puede saltar llamando a la API directamente. Desde esta etapa el backend aplica las mismas reglas por su cuenta.

## Cómo funciona

Cada petición pasa por tres controles, en orden:

| # | Control | Si falla | Dónde |
|---|---|---|---|
| 1 | **Autenticación**: la petición trae un token válido o una sesión iniciada. | `401 Unauthorized` | `REST_FRAMEWORK` en `settings.py` |
| 2 | **Whitelist**: el correo de la cuenta está en `UsuarioAutorizado` con estado `active` (RN-01). | `403` "Tu correo no está autorizado en ReflexIA o su acceso fue revocado." | `EstaEnWhitelist` en `permissions.py` |
| 3 | **Rol**: el rol de la whitelist puede hacer esa acción en ese recurso (RN-02). | `403` "Tu rol no tiene permiso para realizar esta acción." | `PermisoPorRol` en `permissions.py` y los roles de cada ViewSet en `views.py` |

Además, un estudiante solo ve y modifica **sus propios** registros (ver más abajo).

Los mensajes de error llegan en el campo `mensaje` del [formato uniforme de errores](./errores.md), con `error` = `no_autenticado` (401) o `sin_permiso` (403).

### Enlace entre la cuenta y la whitelist

El login lo hace una cuenta de usuario de Django (`django.contrib.auth`), y el rol sale de la whitelist. Se enlazan **por correo**: el `email` de la cuenta (o su nombre de usuario, si el email está vacío) debe coincidir con el `correo` de `UsuarioAutorizado`, sin importar mayúsculas.

Así la whitelist sigue siendo la única fuente del rol, igual que en el frontend. Revocar a alguien en la whitelist le corta el acceso a la API en la siguiente petición, aunque su token siga vigente.

### Superusuarios

Un superusuario de Django (`createsuperuser`) puede hacer todo, aunque su correo no esté en la whitelist, igual que en `/admin/`. Sirve para administrar el sistema y para las pruebas de datos (`tests.py`). No tiene rol de ReflexIA: `/api/auth/yo/` devuelve `"rol": null`.

## Matriz de permisos

Sigue la matriz del frontend (`reflexIA/docs/especificacion/03-actores-y-permisos.md`). **L** leer (GET) · **C** crear (POST) · **E** editar y eliminar (PUT, PATCH, DELETE) · — sin acceso.

| Recurso | Estudiante (`student`) | Profesor guía (`teacher`) | Administrador (`admin`) |
|---|---|---|---|
| `/api/usuarios/` (whitelist) | — | — | L C E |
| `/api/estudiantes/` | — | L | — |
| `/api/talleres/` | L | L C E | — |
| `/api/talleres/<id>/revisar-datos/` | C (máximo 20 por hora) | — | — |
| `/api/preguntas/` | L (solo activas, **sin** `es_correcta`) | L C E | — |
| `/api/intentos-cuestionario/` | L C (solo los suyos) | L | — |
| `/api/reflexiones/` | L C E (solo las suyas, **sin eliminar**) | L | — |
| `/api/reflexiones/<id>/pedir-impulso/` | C (solo las suyas, máximo 10 por hora) | — | — |
| `/api/retroalimentaciones/` | L (solo las de sus reflexiones) | L C E | — |
| `/api/evaluaciones/` | L (solo las suyas) | L C E | — |
| `/api/innovaciones/` | L (solo publicadas) | L C E | — |
| `/api/auth/yo/` | L | L | L |

Decisiones de la matriz:

- **El administrador solo gestiona la whitelist**, como en el frontend (`/admin/whitelist`). Si además debe ver talleres o notas, se le agrega el rol en el ViewSet correspondiente.
- **Un intento de cuestionario no se modifica ni se elimina** una vez registrado: es el respaldo de la nota. Solo un superusuario puede corregirlo.
- **El profesor guía no escribe reflexiones**: las lee para revisarlas. La retroalimentación y la nota las registra en sus propios recursos.
- **Solo el profesor guía escribe notas oficiales** (`/api/evaluaciones/`), igual que en el frontend.

## Registros propios del estudiante

`RegistrosPropiosMixin` (en `views.py`) aplica dos reglas a intentos, reflexiones, retroalimentaciones y evaluaciones:

- **Al leer**, el estudiante recibe solo sus registros. Pedir el de otro estudiante por id responde `404`, como si no existiera, para no revelar que existe.
- **Al crear o modificar**, no puede asignar el registro a otro estudiante: `403` "Solo puedes registrar tus propios intentos." (o el mensaje del recurso).

## Respuesta correcta oculta

Un estudiante que lista `/api/preguntas/` recibe las alternativas **sin** el campo `es_correcta`: si lo recibiera, vería las respuestas del cuestionario antes de rendirlo. Para eso `PreguntaTeoricaViewSet` usa `PreguntaTeoricaEstudianteSerializer`. El profesor guía sigue viendo el campo para editar el banco de preguntas. Es la misma regla que el frontend aplica a sus talleres (`answerKeyPrivate`).

## Endpoints de autenticación

| Método | Ruta | Qué hace | Requiere sesión |
| :--- | :--- | :--- | :--- |
| POST | `/api/auth/token/` | Recibe `username` y `password` y devuelve el token y cuándo vence. | No |
| GET | `/api/auth/yo/` | Devuelve `id` (de la whitelist), correo, nombre y rol de quien hace la petición. Equivale a `restoreSession` del frontend (`authService.ts`). | Sí |
| PATCH | `/api/auth/yo/` | Recibe `nombre` (obligatorio, hasta 150 caracteres, sin espacios al inicio ni al final) y cambia el nombre propio. Responde lo mismo que el `GET`. Si vienen `correo`, `rol` o `estado`, se ignoran. Un superusuario sin correo en la whitelist recibe `403`. | Sí |
| POST | `/api/auth/salir/` | Cierra la sesión: borra el token. | Sí (basta la sesión; no exige whitelist) |
| POST | `/api/auth/crear-contrasena/` | Recibe `uid`, `token` (del enlace del correo) y `password`, y guarda la contraseña. | No |
| POST | `/api/auth/recuperar/` | Recibe `correo` y envía un enlace para crear una nueva contraseña. Siempre responde lo mismo, exista o no el correo. | No (10 por hora por IP, 3 por hora por correo) |
| POST | `/api/auth/cambiar-contrasena/` | Recibe `password_actual` y `password_nueva`, y devuelve un token nuevo. | Sí |
| — | `/api-auth/login/` | Login de sesión para la API navegable de DRF (botón "Log in"). | No |

Al autorizar un correo, su cuenta recibe una invitación para crear la contraseña. El flujo completo por correo está en [correo-brevo.md](./correo-brevo.md), sección 7.

Ejemplo:

```bash
# 1. Obtener el token
curl -X POST http://127.0.0.1:8000/api/auth/token/ \
     -H "Content-Type: application/json" \
     -d '{"username": "profesor@ucen.cl", "password": "una-clave-segura"}'
# → {"token": "9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b", "vence": "2026-11-28T18:30:00-03:00"}

# 2. Usarlo en cada petición
curl http://127.0.0.1:8000/api/auth/yo/ \
     -H "Authorization: Token 9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b"
# → {"id": 2, "correo": "profesor@ucen.cl", "nombre": "", "rol": "teacher", "es_superusuario": false}

# 3. Cerrar sesión
curl -X POST http://127.0.0.1:8000/api/auth/salir/ \
     -H "Authorization: Token 9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b"
# → {"mensaje": "Sesión cerrada."}
```

## Cuentas y sesiones (tarea B-4)

Lo necesario para usar el login en producción. Rama: `cuentas-sesiones` (issue #20).

### La cuenta se crea con la whitelist

Autorizar un correo no bastaba para entrar: también había que crear a mano su cuenta de Django. Ahora `signals.py` las mantiene juntas, se use la API, `/admin/` o un fixture:

| En la whitelist | En la cuenta de Django |
|---|---|
| Autorizar un correo | Se crea: nombre de usuario y email = el correo en minúsculas, **sin contraseña**. Si ya existía una cuenta con ese correo, se usa esa. |
| Cambiar el correo | Se renombra y conserva su contraseña. |
| Revocar o restaurar | Nada: `EstaEnWhitelist` ya corta el acceso. |
| Eliminar | Se borra, con su token. Si el correo se vuelve a autorizar, parte de cero. |

Nunca se toca la cuenta de un superusuario o de alguien del staff.

**Contraseña:** al autorizar el correo, la cuenta recibe una invitación por correo para crearla ([correo-brevo.md](./correo-brevo.md)). Como respaldo, un superusuario puede ponerla en `/admin/` → **Usuarios**.

**Cuentas de prueba con correos que no existen:** autorizar un correo envía una invitación real si hay `BREVO_API_KEY`. Para no enviar a una dirección inexistente (rebota y gasta el cupo diario), crear primero en `/admin/` → **Usuarios** la cuenta de Django con ese correo como nombre de usuario y su contraseña, y después autorizar el correo: una cuenta que ya tiene contraseña no recibe invitación.

Las señales solo actúan al guardar o eliminar. Los correos que ya estaban en la whitelist antes de este cambio no tienen cuenta automática: basta con abrirlos en `/admin/` y guardarlos una vez.

### Vencimiento de la sesión

El token de DRF no vencía nunca. Ahora dura `TOKEN_HORAS` (2 horas por defecto, en el `.env`) **desde que se inicia sesión**, aunque la persona siga usando la app (`authentication.py`):

- Pasado el plazo, la API responde `401` con `"error": "sesion_vencida"` y borra el token. El frontend debe mandar al login.
- El login entrega un token nuevo si el guardado venció, y responde `vence` para que el frontend sepa cuándo.
- Iniciar sesión de nuevo antes del plazo devuelve el mismo token: no cierra la sesión en otros equipos.

Como el plazo es fijo, conviene que el frontend guarde los borradores seguido.

### Cierre de sesión

`POST /api/auth/salir/` borra el token. DRF entrega **un token por cuenta**, así que se cierra la sesión en todos los equipos de esa persona. Un correo revocado también puede salir.

### Bloqueo por contraseñas incorrectas

Sin límite, un programa podía probar miles de contraseñas (`bloqueo_login.py`):

| Intento | Respuesta |
|---|---|
| 1.º a 4.º fallido | `400`: "Usuario o contraseña incorrectos. Te quedan N intentos antes de que tu cuenta se bloquee por 6 minutos." |
| 5.º fallido | `429` con `"error": "cuenta_bloqueada"` y el encabezado `Retry-After`. |
| Durante el bloqueo | `429` aunque la contraseña sea correcta, con los minutos que faltan. |

- Se configura con `LOGIN_INTENTOS_MAXIMOS` (5) y `LOGIN_BLOQUEO_MINUTOS` (6).
- Se cuenta **por correo**, no por IP: en el laboratorio varios computadores comparten IP. Contra: quien conozca un correo puede bloquearlo 6 minutos.
- Se cuentan también los correos que no existen, para no revelar cuáles sí.
- Un login correcto reinicia el contador. Un formulario incompleto (sin contraseña) no cuenta.
- Crear una contraseña nueva con el enlace del correo ([correo-brevo.md](./correo-brevo.md)) quita el bloqueo: quien la recuperó entra de inmediato.
- Los contadores viven en la caché en memoria: se pierden al reiniciar el servidor, y con varios procesos de gunicorn cada uno lleva su cuenta. Basta para Render gratuito, que usa uno; con más tráfico, usar una caché compartida (Redis).

### Archivos y commits de B-4

| # | Archivos | Mensaje |
|---|---|---|
| 1 | `views.py`, `tests_permisos.py` | `feat: devuelve el id de la whitelist en /api/auth/yo/` |
| 2 | `signals.py`, `apps.py`, `tests_permisos.py`, `tests_errores.py` | `feat: crea y borra la cuenta de Django junto con la whitelist` |
| 3 | `tests_cuentas.py` | `test: agrega pruebas de la cuenta creada con la whitelist` |
| 4 | `views.py`, `urls.py` | `feat: agrega POST /api/auth/salir/ para cerrar la sesión` |
| 5 | `tests_cuentas.py` | `test: agrega pruebas del cierre de sesión` |
| 6 | `authentication.py`, `exceptions.py`, `views.py`, `urls.py`, `settings.py`, `.env.example` | `feat: hace vencer el token a las TOKEN_HORAS de iniciar sesión` |
| 7 | `tests_cuentas.py` | `test: agrega pruebas del vencimiento del token` |
| 8 | `bloqueo_login.py`, `views.py`, `exceptions.py`, `settings.py`, `.env.example`, `tests_errores.py` | `feat: bloquea el login por 6 minutos tras 5 contraseñas incorrectas` |
| 9 | `tests_cuentas.py` | `test: agrega pruebas del bloqueo del login` |
| 10 | `README.md`, `docs/` | `docs: documenta cuentas, cierre, vencimiento y bloqueo del login` |

Las pruebas de `tests_cuentas.py` usan un hash de contraseñas rápido (MD5), porque inician sesión muchas veces; la aplicación sigue usando el normal.

## Cómo probarlo

1. `python manage.py migrate` (crea la tabla de tokens de `rest_framework.authtoken`).
2. En `/admin/` → **Usuarios autorizados**: crear `estudiante@ucen.cl` (Estudiante) y `profesor@ucen.cl` (Profesor guía). Sus cuentas de Django se crean solas (B-4).
3. En `/admin/` → **Usuarios** (de Django): abrir esas dos cuentas y ponerles una contraseña. No necesitan ser staff.
4. Ir a `/api/talleres/` sin sesión: responde `401`.
5. Con **Log in** (arriba a la derecha de la API navegable), entrar como el estudiante:
   - `/api/auth/yo/` muestra `"rol": "student"`.
   - `/api/talleres/` lista los talleres, pero el formulario para crear responde `403`.
   - `/api/preguntas/` no muestra `es_correcta`.
   - `/api/usuarios/` responde `403`.
6. Entrar como el profesor y comprobar que sí puede crear un taller.
7. En `/admin/` → **Usuarios autorizados**, revocar al estudiante y comprobar que su sesión ya no puede leer `/api/talleres/` (`403`).
8. `python manage.py test`: al cerrar esta etapa pasaban las 61 pruebas (30 de ellas en `tests_permisos.py`); con B-4 son 118.
9. **B-4:** escribir mal la contraseña del estudiante en `/api/auth/token/` y ver el aviso de intentos restantes; al quinto, el `429`. Con el token del profesor, `POST /api/auth/salir/` y comprobar que ese token ya responde `401`.

## Archivos y commits

| # | Archivos | Mensaje sugerido |
|---|---|---|
| 1 | `reflexIA_App/tests.py` | `test: autentica como superusuario las pruebas existentes de la API` |
| 2 | `reflexIA_App/permissions.py` | `feat: agrega permisos por whitelist activa y rol` |
| 3 | `reflexIA_App/serializers.py` | `feat: agrega serializer de preguntas sin la respuesta correcta para estudiantes` |
| 4 | `reflexIA_App/views.py` | `feat: aplica permisos por rol y registros propios en los ViewSets` |
| 5 | `reflexIA_Proyect/settings.py`, `reflexIA_Proyect/urls.py`, `reflexIA_App/urls.py` | `feat: agrega login por token y sesión y el endpoint /api/auth/yo/` |
| 6 | `reflexIA_App/tests_permisos.py` | `test: agrega pruebas de autenticación y permisos por rol` |
| 7 | `docs/autenticacion-y-permisos.md`, `docs/README.md`, `README.md` | `docs: documenta autenticación y permisos por rol` |
| 8 | `docs/plan-incremental.md` | `docs: restaura el plan incremental perdido en el PR #12 y agrega la etapa 9` |

Cada commit deja las pruebas en verde. El commit 1 va primero porque, desde el commit 4, la API exige sesión: las pruebas existentes se autentican antes como superusuario, ya que revisan datos y no permisos.

## Pendiente

El proyecto dejó Firebase (27-11-2026): el frontend inicia sesión con este mismo login de Django. Lo pendiente está en [integracion-y-despliegue.md](./integracion-y-despliegue.md):

- ~~Cuentas y sesiones (B-4) y CORS (B-3).~~ **Resueltos:** ver [Cuentas y sesiones](#cuentas-y-sesiones-tarea-b-4) y el PR #17.
- ~~Activación de la cuenta por correo (CAM-05).~~ **Resuelto en el backend:** invitación automática, recuperación y cambio de contraseña con Brevo ([correo-brevo.md](./correo-brevo.md)). Falta el frontend.
- ~~Lectura de estudiantes para el profesor guía (B-8).~~ **Resuelto:** `/api/estudiantes/`, de solo lectura; `/api/usuarios/` sigue siendo solo del administrador.
- ~~Permisos por campo (B-I2).~~ **Resuelto:** `intentos_usados` es de solo lectura y el estudiante no elimina reflexiones, no cambia su taller y solo las pasa de `draft` a `submitted`. Marcarlas como `reviewed` sigue sin endpoint para el profesor guía.
- **Auditoría (RN-04, GAP-08):** no se registra quién hizo cada cambio.
