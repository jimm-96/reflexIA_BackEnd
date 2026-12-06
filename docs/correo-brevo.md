# Correo con Brevo: limitaciones y configuración

ReflexIA envía correos para que cada persona cree su contraseña (invitación),
la recupere si la olvida y la cambie con la sesión iniciada. Este documento
explica por qué se usa Brevo, qué limitaciones tiene y cómo configurarlo.

> **Estado al 06-12-2026:** backend implementado (sección 7), falta el
> frontend. En Render faltan las variables de la sección 3.6.

## 1. Decisiones

| Tema | Decisión |
|---|---|
| Proveedor | **Brevo**, por su API HTTPS, conectado a Django con `django-anymail`. |
| Por qué no SMTP (Gmail u otro) | El plan gratuito de Render bloquea la salida a los puertos SMTP 25, 465 y 587 desde septiembre de 2025. Las API HTTPS usan el puerto 443, que no está bloqueado. |
| Remitente | `reflexia.devs@gmail.com`, una cuenta del proyecto. |
| Vigencia del enlace | **72 horas**, y sirve una sola vez. |
| Cuándo se envía la invitación | **Apenas se autoriza el correo** en la whitelist, uno por uno o en carga masiva. El administrador no confirma nada. |
| Reenviar invitación | Botón de respaldo en la whitelist, para cuentas que aún no crean su contraseña: enlace vencido, envío fallido o cupo diario agotado. |
| Cambiar contraseña | Incluido, con la sesión iniciada. |

### Por qué la invitación sale sola

Al principio se pensó enviarla con un botón. Se cambió por el envío inmediato porque, con las limitaciones de la sección 2, el botón no aporta:

- **Mantiene viva la clave** (limitación 8): cada correo autorizado es un envío real, sin que nadie tenga que acordarse.
- **El cupo diario alcanza** (limitación 2): un curso de práctica son decenas de estudiantes, no cientos. El botón no ahorraba envíos, solo agregaba un paso.
- **Evita olvidos:** con el botón, un correo autorizado y no invitado deja a la persona sin poder entrar.

### Reglas del envío inmediato

1. **El correo se envía después de guardar** la autorización (`transaction.on_commit`): si el guardado falla, no sale nada.
2. **Un envío fallido no deshace la autorización.** La cuenta queda creada y la whitelist la muestra como "invitación pendiente", con el botón para reenviar.
3. **Solo se invita a quien no tiene contraseña.** Restablecer un correo revocado vuelve a invitar únicamente si esa cuenta nunca creó su contraseña.
4. **Carga masiva: un correo por petición.** El backend no tiene una ruta para cargar varios correos: el frontend envía un `POST /usuarios/` por cada correo, de 5 en 5, y cada petición envía su propia invitación. Así, la carga uno por uno, la carga masiva y `/admin/` usan el mismo camino, y un envío fallido solo deja pendiente ese correo. Cada petición tarda un poco más, pero es espera de red y no de CPU; en un curso de unos 40 estudiantes son algunos segundos más, y mientras tanto la whitelist muestra un estado de carga. Si algún día se cargan cientos de correos a la vez, se puede agregar una ruta de carga masiva que envíe en lote, sin cambiar el correo.
5. **Más de 300 en un día:** los que no alcanzan a salir quedan pendientes y se reenvían al día siguiente con el botón.

## 2. Limitaciones de Brevo

| # | Limitación | Qué significa para ReflexIA | Cómo manejarla |
|---|---|---|---|
| 1 | **Reemplaza los remitentes `@gmail.com`.** Brevo no puede autenticar dominios gratuitos (Gmail, Yahoo), así que cambia el remitente por una dirección suya, del tipo `reflexia.devs@<número>.t-sender-sib.com`. | Quien reciba el correo no verá `reflexia.devs@gmail.com` como remitente, sino una dirección rara. Puede desconfiar o el filtro puede mandarlo a spam. | Configurar `reflexia.devs@gmail.com` como dirección de respuesta (`Reply-To`). La solución completa es un dominio propio (sección 6). |
| 2 | **Máximo 300 correos al día** en el plan gratuito. El cupo se reinicia cada día y no se acumula. | Alcanza para las invitaciones de un curso y las recuperaciones. Si en un día se autorizan más de 300 correos, los que pasan el cupo no se envían. | Quedan como "invitación pendiente" y se reenvían al día siguiente con el botón; o repartir la carga en varios días. |
| 3 | **Sello "Sent with Brevo"** en todos los correos del plan gratuito. | Los correos muestran la marca de Brevo. | Se quita solo con un plan pagado. |
| 4 | **Bloqueo de IP de la API.** Brevo acepta solo las IP que reconoce: cuando pasan 30 días sin IP nuevas, rechaza las llamadas desde cualquier otra. | Render gratis no tiene IP fija: usa rangos compartidos por región que pueden cambiar (los cambió en octubre de 2025). Un día los correos pueden dejar de salir sin que cambie el código. | **Desactivar el bloqueo de IP** (paso 3.5) y proteger la clave (limitación 7). |
| 5 | **Los correos pueden llegar a spam**, sobre todo en `@ucen.cl`, cuyo filtro no controlamos. | Una invitación en spam parece que nunca llegó. | Probar con una cuenta `@ucen.cl` real antes de invitar al curso, y avisar a los estudiantes que revisen spam. |
| 6 | **Es un servicio externo** (Brevo, empresa francesa, bajo el RGPD europeo). | Recibe el correo institucional de cada persona y el enlace para crear su contraseña. Es tratamiento de datos personales por un tercero (Ley 21.719). | Enviar solo lo mínimo (correo y enlace, sin nombres ni notas). Activar la verificación en dos pasos en Gmail y en Brevo. Mencionarlo a la cliente. |
| 7 | **La clave de la API da acceso a enviar correos a nombre del proyecto.** | Este repositorio es **público**: si la clave se sube, cualquiera puede usarla. | La clave va solo en las variables de Render y en el `.env` local, que no se sube. Si se filtra, se revoca en Brevo y se crea otra. |
| 8 | **La clave puede desactivarse si pasa 90 días sin uso**, aunque se haya creado "sin vencimiento". Brevo lo describe para las claves SMTP; para las de API no se pudo confirmar (ver abajo). | Lo que cuenta es que **salga algún correo**: una invitación, un "olvidé mi contraseña" o una prueba. Como autorizar un correo envía la invitación, cada carga a la whitelist reinicia el contador. En vacaciones de verano pueden pasar más de 90 días sin envíos. | Enviar un correo de prueba cada 2 meses y revisar la clave antes de cada semestre (ver abajo). |

### Limitación 8: la clave inactiva

**Qué se sabe.** Al crear la clave se puede elegir una fecha de vencimiento o "sin vencimiento"; la de ReflexIA se creó sin vencimiento, así que **no vence por fecha**. Aparte, las notas de versión de Brevo dicen que una clave sin fecha **se desactiva sola tras 90 días sin uso**. Su centro de ayuda lo explica para las claves SMTP; si aplica igual a las de API no se pudo comprobar, porque Brevo no deja leer esas páginas de forma automática. Para salir de la duda, revisar en **SMTP & API** → **API Keys** qué dice Brevo sobre el vencimiento de `reflexia-render`.

**Qué pasa si se desactiva:**

- Brevo sigue funcionando: la cuenta y el remitente no cambian; solo se desactiva **esa clave**.
- ReflexIA no puede enviar correos (invitaciones ni recuperaciones) hasta cargar una clave nueva. El resto de la app funciona igual: login, talleres, panel docente.
- La whitelist muestra "No se pudo enviar la invitación" y queda el respaldo de poner la contraseña en `/admin/` de Django.
- Arreglarlo toma unos 5 minutos: crear otra clave (paso 3.4) y cambiar `BREVO_API_KEY` en Render.

**Cómo evitarlo:**

1. **Cada 2 meses**, alguien del equipo usa "olvidé mi contraseña" con su propia cuenta. Eso envía un correo real y reinicia el contador. Conviene dejarlo como recordatorio en un calendario compartido.
2. **Antes de cada semestre**, antes de invitar al curso, revisar en Brevo que la clave siga activa; si no, crear otra.
3. La clave actual se creó el 06-12-2026: el primer envío real tiene que ocurrir **antes de principios de marzo de 2027**.

### La peor: el reemplazo del remitente Gmail

De las ocho, la limitación 1 es la más grave:

- **Afecta a todos los correos**, no a algunos.
- **Pega en lo más importante.** Sin la invitación, la persona no crea su contraseña y no puede entrar. Un remitente que no reconoce tiene más probabilidad de terminar en spam o de no abrirse, y se suma a la limitación 5.
- **No se arregla configurando.** Se necesita un dominio propio o un subdominio de la UCEN (sección 6), es decir, plata o un trámite.

Las demás se resuelven sin costo: la 4 desactivando el bloqueo, la 8 con un envío de prueba cada 2 meses, la 2 no afecta con el tamaño de un curso y la 3 es solo estética.

**Qué hacer:** probar apenas esté el código con una cuenta `@ucen.cl` real (paso 3.8). Si la invitación llega a la bandeja principal, basta con Gmail. Si cae en spam, conseguir un dominio; el código no cambia, solo `DEFAULT_FROM_EMAIL` y los registros DNS. Mientras tanto, avisar a los estudiantes que revisen spam.

## 3. Configuración paso a paso

### 3.1 Cuenta de Gmail

1. Crear `reflexia.devs@gmail.com`.
2. Activar la verificación en dos pasos.
3. Guardar el acceso donde el equipo lo pueda recuperar, sin escribirlo en el repositorio.

### 3.2 Cuenta de Brevo

1. Registrarse en [brevo.com](https://www.brevo.com) con `reflexia.devs@gmail.com` y elegir el plan gratuito.
2. Confirmar el correo y completar el perfil que pide Brevo.
3. Activar la verificación en dos pasos en la configuración de seguridad de la cuenta.

### 3.3 Remitente

1. En Brevo, ir a **Senders, Domains & Dedicated IPs** → **Senders** → **Add a sender**.
2. Nombre: `ReflexIA`. Correo: `reflexia.devs@gmail.com`.
3. Confirmar con el código o enlace que llega a Gmail.

Brevo avisará que el remitente es gratuito y se reemplazará (limitación 1). Es esperado.

### 3.4 Clave de la API

1. Ir a **SMTP & API** → **API Keys** → **Generate a new API key**.
2. Nombre: `reflexia-render`.
3. Acceso **Restricted**: en **Transactional emails** elegir **All** (es lo que permite enviar) y dejar todo lo demás en **None**.
4. **MCP** desactivado: sirve para conectar asistentes de IA a la cuenta y ReflexIA no lo usa.
5. Vencimiento: **sin vencimiento**. Igual puede desactivarse tras 90 días sin uso (limitación 8).
6. Copiar la clave apenas aparece: Brevo no la vuelve a mostrar. Pasarla a Render (paso 3.6) sin guardarla en archivos del proyecto ni en chats; para enviarla a otra persona, usar un enlace temporal cifrado que venza.

### 3.5 Desactivar el bloqueo de IP

Render gratis no tiene IP fija, así que se desactiva el bloqueo para que los envíos no dependan de que Render mantenga sus rangos:

1. En Brevo, ir a **Settings** → **Security** → **Authorized IPs**.
2. Desactivar el bloqueo de IP desconocidas. Brevo advierte que baja la seguridad: lo compensa que la clave esté solo en Render y que ambas cuentas tengan verificación en dos pasos.

**Alternativa más segura, pero frágil:** dejar el bloqueo y autorizar los rangos de salida de Render. Están en el servicio del backend → menú **Connect** (arriba a la derecha) → pestaña **Outbound**, y se pegan en Brevo uno por línea. Si Render cambia sus rangos, Brevo rechaza los envíos ("IP not authorized") hasta que alguien actualice la lista.

### 3.6 Variables en Render

En el servicio del backend → **Environment**, agregar:

| Variable | Valor |
|---|---|
| `BREVO_API_KEY` | La clave del paso 3.4. |
| `DEFAULT_FROM_EMAIL` | `ReflexIA <reflexia.devs@gmail.com>` |
| `FRONTEND_URL` | `https://reflex-ia-iota.vercel.app` (para armar el enlace del correo). |
| `PASSWORD_RESET_TIMEOUT` | `259200` (72 horas, en segundos). |

`DEFAULT_FROM_EMAIL`, `FRONTEND_URL` y `PASSWORD_RESET_TIMEOUT` tienen valor por defecto, pero `FRONTEND_URL` apunta a `localhost`: en Render hay que ponerla, o los enlaces de los correos no abrirán la página.

### 3.7 En local

No hace falta la clave: en desarrollo (`DEBUG=True`) los correos se muestran en la consola de `runserver`, con el enlace incluido. Para probar un envío real desde local, poner `BREVO_API_KEY` en el `.env` (nunca en `.env.example`).

### 3.8 Prueba antes de invitar al curso

Cuando el código esté desplegado:

1. Autorizar en la whitelist un correo personal del equipo y uno `@ucen.cl`: la invitación sale sola. Probar también el botón "Reenviar invitación".
2. Revisar en cada bandeja: si llegó, si cayó en spam, qué remitente se ve y si el enlace abre la página para crear la contraseña.
3. Crear la contraseña, iniciar sesión, y probar "olvidé mi contraseña" y "cambiar contraseña".
4. En Brevo, revisar **Transactional** → **Logs** para ver que los envíos figuren como entregados.

## 4. ¿Funcionará por un año?

No se puede garantizar: depende de dos servicios gratuitos que pueden cambiar sus reglas (Render ya lo hizo en 2025 con el SMTP). **No funciona sin tocarlo:** como mínimo hay que enviar un correo cada menos de 90 días para que la clave no se desactive (limitación 8). Con eso y el bloqueo de IP desactivado, lo más probable es que funcione el año.

| Riesgo | Probabilidad | Cómo se notaría | Qué hacer |
|---|---|---|---|
| La clave se desactiva por 90 días sin envíos | **Media**: pasa si nadie envía correos en vacaciones | Las invitaciones y recuperaciones dejan de salir; la whitelist muestra el error | Prueba cada 2 meses; si ya pasó, crear otra clave y cambiarla en Render |
| Render cambia sus rangos de IP | Baja, pero ya ocurrió | Solo importa si se mantuvo el bloqueo: las invitaciones dejan de salir | Desactivar el bloqueo (paso 3.5) |
| Brevo cambia el plan gratuito | Baja | Aviso por correo a `reflexia.devs@gmail.com` | Revisar sus condiciones o cambiar de proveedor |
| Se filtra la clave de la API | Baja si solo está en Render | Envíos extraños en **Transactional** → **Logs** | Revocar la clave en Brevo y crear otra |
| Google elimina la cuenta de Gmail por inactividad | Nula en un año (lo hace tras 2 años sin uso) | — | Entrar a la cuenta de vez en cuando |

**Para que una falla no pase inadvertida:**

1. **El error se muestra.** Si Brevo rechaza un envío, el administrador ve "No se pudo enviar la invitación" en la whitelist, en vez de una falla silenciosa, y la cuenta queda como "invitación pendiente" para reenviarla.
2. **Siempre hay respaldo.** Si Brevo falla, un superusuario puede seguir poniendo la contraseña en `/admin/` de Django, como hasta ahora.
3. **Alguien revisa la bandeja** de `reflexia.devs@gmail.com`, donde Brevo manda sus avisos.

## 5. Variables de entorno

| Variable | Por defecto | Uso |
|---|---|---|
| `BREVO_API_KEY` | (vacía) | Clave de la API de Brevo. Sin ella, en local los correos se muestran en la consola de `runserver`; en producción, el envío falla con un error en el log y la whitelist lo muestra. |
| `DEFAULT_FROM_EMAIL` | `ReflexIA <reflexia.devs@gmail.com>` | Remitente y nombre que se muestra. También es el `Reply-To`. |
| `FRONTEND_URL` | `http://localhost:5173` | Dirección del frontend para el enlace del correo. En Render, la de Vercel. |
| `PASSWORD_RESET_TIMEOUT` | `259200` | Vigencia del enlace en segundos (72 horas). |

Si `BREVO_API_KEY` está en el `.env` local, `runserver` envía correos reales y gasta el cupo diario.

## 6. Más adelante: dominio propio

Para que el remitente no se reemplace (limitación 1) y los correos lleguen mejor, se necesita un dominio propio (por ejemplo, `reflexia.cl`) o un subdominio que entregue la universidad. Brevo lo autentica con registros DNS (código de Brevo, DKIM y DMARC) y desde ahí se envía como `no-responder@<dominio>`. Implica comprar el dominio o pedirlo a la UCEN.

## 7. Cómo funciona en el backend

**Archivos:** `correos.py` (enlace, textos y envío), `cuentas.py` (cuenta de cada correo y si está activada), `signals.py` (envío automático), `views.py` (endpoints) y los textos en `templates/correos/`. Pruebas en `tests_contrasenas.py` ([pruebas.md](./pruebas.md)).

**El enlace.** Invitación y recuperación llevan el mismo: `<FRONTEND_URL>/crear-contrasena?uid=<uid>&token=<token>`. El token es el de Django (`default_token_generator`): no se guarda en la base, vence a las 72 horas y deja de servir apenas la cuenta cambia su contraseña, inicia sesión o cambia su correo. Un enlace nuevo no anula uno anterior que siga vigente.

**Envío automático.** Al guardar un correo de la whitelist, después de confirmar el guardado (`transaction.on_commit`), se invita a la cuenta si no tiene contraseña usable, no es de un superusuario o del staff, está activa y el correo:

- se acaba de autorizar (API, carga masiva o `/admin/`);
- se restableció después de estar revocado;
- se corrigió (cambió la dirección).

Un fixture (`loaddata`) no envía invitaciones. Desde `/admin/` el resultado no se muestra; si falla, queda en el log.

### Endpoints

| Método | Ruta | Sesión | Qué hace |
|---|---|---|---|
| POST | `/api/auth/crear-contrasena/` | No | Recibe `uid`, `token` y `password`. Guarda la contraseña, cierra las sesiones abiertas de esa cuenta y quita el bloqueo del login por contraseñas incorrectas. |
| POST | `/api/auth/recuperar/` | No | Recibe `correo`. Siempre responde `200` con el mismo mensaje. Solo envía si el correo está activo en la whitelist: a una cuenta con contraseña, el correo de recuperación; a una sin contraseña, la invitación. Límite: 10 por hora por IP y 3 por hora por correo. |
| POST | `/api/auth/cambiar-contrasena/` | Sí | Recibe `password_actual` y `password_nueva`. Responde `token` y `vence` nuevos, como el login: el token anterior deja de servir. |
| POST | `/api/usuarios/<id>/invitar/` | Administrador | Reenvía la invitación. `409` si la cuenta ya tiene contraseña (`cuenta_activada`) o el correo está revocado (`acceso_revocado`); `503` si Brevo falla (`correo_no_enviado`). |

Las contraseñas pasan por los validadores de Django: al menos 8 caracteres, no muy común, no solo números y no parecida al correo. Si no cumple, `400` con los motivos en `campos.password` (o `campos.password_nueva`). Un enlace inválido, usado o vencido responde `400` con `enlace_invalido`.

### Campos nuevos en `/api/usuarios/`

| Campo | Qué dice |
|---|---|
| `cuenta_activada` | `true` si la cuenta ya creó su contraseña. `false` con estado `active` = **invitación pendiente**: la whitelist muestra el botón "Reenviar invitación". |
| `invitacion` | Resultado de la invitación que envió **esa misma petición** (`POST` o `PATCH`): `{"enviada": true}`, o el error con el formato de [errores.md](./errores.md) más `"enviada": false`. `null` si la petición no invitaba a nadie, y siempre `null` al listar. |

Un envío fallido no deshace la autorización: la respuesta sigue siendo `201` o `200`, y el error viene en `invitacion`.

### Para el frontend

- Página `/crear-contrasena`: lee `uid` y `token` de la URL y envía la contraseña. Con `enlace_invalido`, ofrecer "¿Olvidaste tu contraseña?".
- Página `/recuperar-contrasena`, enlazada desde el login: envía el correo y muestra siempre el mismo mensaje.
- Cambiar la contraseña con la sesión iniciada: guardar el `token` nuevo de la respuesta.
- Whitelist: mostrar "Invitación pendiente" cuando `cuenta_activada` es `false`, el botón "Reenviar invitación" y el `mensaje` de `invitacion` cuando `enviada` es `false`.

## Fuentes

- Render: [salida a puertos SMTP bloqueada en el plan gratuito](https://render.com/changelog/free-web-services-will-no-longer-allow-outbound-traffic-to-smtp-ports) y [cómo enviar correo desde Render](https://render.com/articles/can-i-send-email-over-smtp-from-render).
- Render: [IP de salida](https://render.com/docs/outbound-ip-addresses) y [cambio de rangos de octubre de 2025](https://render.com/changelog/adopting-new-outbound-ip-ranges-for-all-regions.md).
- Brevo: [límites del plan gratuito](https://help.brevo.com/hc/en-us/articles/208580669) y [API de correo, 300 al día](https://www.brevo.com/features/email-api/).
- Brevo: [requisitos de Gmail, Yahoo y Microsoft y reemplazo de remitentes gratuitos](https://help.brevo.com/hc/en-us/articles/14925263522578-Comply-with-Gmail-Yahoo-and-Microsoft-s-requirements-for-email-senders) y [foro: remitente `t-sender-sib.com` en transaccionales](https://community.brevo.com/t/sender-information-from-parameter-being-t-sender-sib-com/973).
- Brevo: [crear y administrar claves de API](https://help.brevo.com/hc/en-us/articles/209467485), [claves SMTP y su vencimiento por inactividad](https://help.brevo.com/hc/en-us/articles/7959631848850) y [notas de versión: vencimiento de las claves](https://www.brevo.com/releases/api-expiry-dates/).
- Brevo: [autorizar y bloquear IP de la API](https://help.brevo.com/hc/en-us/articles/5740111683858) y [seguridad de IP para desarrolladores](https://developers.brevo.com/docs/ip-security).
- Google: [política de cuentas inactivas](https://support.google.com/accounts/answer/12418290).
