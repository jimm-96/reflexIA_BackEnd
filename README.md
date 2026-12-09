# ReflexIA: Backend

API REST en Django y Django REST Framework para **ReflexIA**, la plataforma de práctica profesional pedagógica de la Universidad Central.

El proyecto completo tiene tres partes:

1. **Frontend** en React + TypeScript: listo, en el repo [`reflexIA`](https://github.com/gvbr-iel/reflexIA).
2. **Backend** en Django: este repositorio.
3. **Integración** entre ambos mediante la API: en curso para la EVA3. Ver [docs/integracion-y-despliegue.md](./docs/integracion-y-despliegue.md).

**URL pública:** **https://reflexia-backend.onrender.com** (Render, con la base en TiDB Cloud). La raíz `/` presenta el servicio; la API está en `/api/`. Detalle en [Producción](#producción-render--tidb).

**Frontend publicado:** **https://reflex-ia-iota.vercel.app** (Vercel, repositorio `reflexIA`).

> **Estado:** construcción de la EVA2 terminada (etapas 0 a 9 y formato uniforme de errores; ver [docs/plan-incremental.md](./docs/plan-incremental.md)). Los ocho recursos de la API están completos y protegidos: cada petición exige sesión, un correo activo en la whitelist y un rol permitido. **EVA3:** MySQL, HTTPS y despliegue en Render listos, con los textos reales de los talleres y las preguntas del marco teórico cargados en producción. En curso: conexión con el frontend sin Firebase, pruebas de carga y despliegue del frontend, según [docs/integracion-y-despliegue.md](./docs/integracion-y-despliegue.md).

---

## Tecnologías

* **Python:** 3.13
* **Django:** 6.1
* **Django REST Framework:** 3.18
* **Configuración y producción:** `python-decouple` (lee el `.env`), `django-cors-headers` (permite llamadas desde el frontend), `whitenoise` (archivos estáticos) y `gunicorn` (servidor en Render).
* **Despliegue:** **Render** (plan gratuito) para este backend; el frontend va en **Vercel**. Pasos en [docs/integracion-y-despliegue.md](./docs/integracion-y-despliegue.md) (B-6 y F-9).
* **Base de datos:** **MySQL** (8.4 en local y TiDB Cloud Starter, compatible con MySQL, en producción). Se elige con `DB_ENGINE` en el `.env`: `mysql`, `tidb` o `sqlite`. El conector es PyMySQL.

---

## Estructura

```
reflexIA_BackEnd/
├── reflexIA_Proyect/     # Proyecto Django
│   ├── settings.py       # Configuración (apps instaladas, idioma, base de datos)
│   ├── tidb/             # Backend de base de datos para TiDB (columnas JSON sin valor por defecto)
│   └── urls.py           # Rutas raíz: /, /admin/, /api/ y /api-auth/
├── reflexIA_App/         # Aplicación principal
│   ├── models.py         # Modelos (tablas)
│   ├── serializers.py    # Conversión de modelos a JSON
│   ├── views.py          # ViewSets de la API, con los roles de cada uno
│   ├── permissions.py    # Permisos: whitelist activa y rol
│   ├── authentication.py # Token con vencimiento (TOKEN_HORAS)
│   ├── bloqueo_login.py  # Bloqueo del login tras contraseñas incorrectas
│   ├── signals.py        # Crea y borra la cuenta de Django junto con la whitelist, y envía la invitación
│   ├── correos.py        # Correos de contraseña (invitación y recuperación) por Brevo
│   ├── cuentas.py        # Cuenta de Django de cada correo y si ya creó su contraseña
│   ├── cliente_ia.py     # Llamada al proveedor de IA (Groq)
│   ├── datos_sensibles.py # Detección de datos sensibles: reglas locales y revisión con IA
│   ├── impulsos_ia.py    # El Impulso: evaluación con IA según la rúbrica
│   ├── rubricas.py       # Rúbricas de los talleres, preguntas de cada criterio y escala de notas
│   ├── management/       # Comando medir_impulsos (mide la IA con casos fijos) y sus casos
│   ├── templates/correos/ # Textos de los correos (texto plano y HTML)
│   ├── exceptions.py     # Formato uniforme de las respuestas de error
│   ├── urls.py           # Router de DRF con los recursos y rutas de autenticación
│   ├── admin.py          # Registro de modelos en el panel de administración
│   ├── tests.py          # Pruebas automáticas de datos y validaciones
│   ├── tests_permisos.py # Pruebas automáticas de autenticación y permisos
│   ├── tests_errores.py  # Pruebas automáticas del formato de errores
│   ├── tests_configuracion.py # Pruebas de la raíz, la salud, CORS, HTTPS y el backend de TiDB
│   ├── tests_cuentas.py  # Pruebas de cuentas, cierre, vencimiento y bloqueo del login
│   ├── tests_contrasenas.py # Pruebas de las contraseñas por correo
│   ├── tests_datos_iniciales.py # Pruebas de los fixtures
│   ├── tests_impulsos.py # Pruebas de El Impulso y la protección de intentos
│   ├── tests_rubricas.py # Pruebas de la escala de notas, las rúbricas y la llamada a la IA
│   ├── tests_medicion.py # Pruebas del comando medir_impulsos (IA simulada)
│   ├── tests_datos_sensibles.py # Pruebas de la detección de datos sensibles
│   ├── tests_respuestas.py # Pruebas de las respuestas de los formularios (B-10)
│   └── fixtures/         # Datos iniciales: talleres, preguntas e innovaciones
├── docs/                 # Documentación
├── datos_privados/       # Datos que no se suben a GitHub (preguntas reales); ignorada por Git
├── build.sh              # Construcción en Render: dependencias, estáticos y migraciones
├── .env.example          # Plantilla de variables de entorno (copiar como .env)
├── manage.py
└── requirements.txt
```

---

## Instalación y ejecución local

### 1. Clonar el repositorio
```bash
git clone https://github.com/jimm-96/reflexIA_BackEnd.git
cd reflexIA_BackEnd
```

### 2. Crear y activar el entorno virtual

* **En Windows (PowerShell):**
  ```powershell
  py -3.13 -m venv .venv
  .\.venv\Scripts\Activate.ps1
  ```
  `py -3.13` asegura Python 3.13 aunque el `python` del sistema sea otra versión.
  Si PowerShell bloquea el script: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
* **En Linux / macOS:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  ```

### 3. Instalar las dependencias
```bash
pip install -r requirements.txt
```

### 4. Configurar las variables de entorno
La configuración (clave secreta, modo depuración, dominios) se lee de un archivo `.env`, que no se sube a GitHub. Copiar la plantilla:

* **En Windows (PowerShell):** `Copy-Item .env.example .env`
* **En Linux / macOS:** `cp .env.example .env`

Luego, en el `.env`, reemplazar `DJANGO_SECRET_KEY` por una clave propia, generada con:
```bash
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

> Sin el `.env`, Django no arranca y muestra `DJANGO_SECRET_KEY not found`. La plantilla deja `DJANGO_DEBUG=True` para trabajar en local; en producción va en `False`.

`CORS_ALLOWED_ORIGINS` indica qué frontends pueden llamar a la API desde el navegador, separados por coma y sin `/` al final. La plantilla trae el de Vite en local (`http://localhost:5173`); en producción se agrega la URL de Vercel. Si el frontend corre en otro puerto, hay que cambiarlo aquí o el navegador bloqueará las llamadas.

`TOKEN_HORAS` (2) es cuánto dura una sesión. `LOGIN_INTENTOS_MAXIMOS` (5) y `LOGIN_BLOQUEO_MINUTOS` (6) controlan el bloqueo del login tras contraseñas incorrectas. Los tres tienen valor por defecto, así que pueden faltar en el `.env`.

`BREVO_API_KEY` es la clave para enviar los correos de contraseña. En local puede quedar vacía: los correos se muestran en la consola de `runserver`, con el enlace. Si se pone, se envían de verdad. Ver [docs/correo-brevo.md](./docs/correo-brevo.md).

`IA_API_KEY` es la clave de la IA de "El Impulso" y de la revisión de datos sensibles (por defecto, el plan gratuito de Groq). Sin ella, pedir un impulso responde `503` y no descuenta intentos, y la revisión de datos queda solo con las reglas locales; las pruebas no la necesitan. Ver [docs/ia-impulso.md](./docs/ia-impulso.md).

### 5. Crear la base de datos MySQL
La base del proyecto es **MySQL 8.4**. Se prepara una sola vez por computador:

> **Si ya tenías un `.env` de antes**, cópiale el bloque `# ── Base de datos ──` de `.env.example` (las líneas `DB_*`) y completa `DB_PASSWORD` con la clave del punto 3. Si no vas a instalar MySQL, basta con agregar `DB_ENGINE=sqlite`.

1. Instalar **MySQL Community Server 8.4 LTS** (en Windows, el instalador MSI de dev.mysql.com). En el configurador: *Development Computer*, puerto `3306`, servicio de Windows `MySQL84`, y una contraseña para `root`. No uses XAMPP: trae MariaDB 10.4, que Django 6.1 no acepta.
2. Abrir la consola como `root`:
   * **PowerShell:** `& "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe" -u root -p`
   * **Git Bash:** `"/c/Program Files/MySQL/MySQL Server 8.4/bin/mysql.exe" -u root -p`
3. Crear la base y el usuario del proyecto, con una clave propia:
   ```sql
   CREATE DATABASE reflexia CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
   CREATE USER 'reflexia'@'localhost' IDENTIFIED BY 'una-clave-propia';
   GRANT ALL PRIVILEGES ON reflexia.* TO 'reflexia'@'localhost';
   GRANT ALL PRIVILEGES ON test_reflexia.* TO 'reflexia'@'localhost';
   FLUSH PRIVILEGES;
   ```
4. Poner esa misma clave en `DB_PASSWORD` del `.env`.

> `utf8mb4_0900_ai_ci` hace que las búsquedas ignoren mayúsculas y tildes ("evaluacion" encuentra "evaluación"). Si Django responde `Access denied for user 'reflexia'@'localhost'`, la clave del `.env` no coincide: cámbiala como `root` con `ALTER USER 'reflexia'@'localhost' IDENTIFIED BY '<la clave del .env>';`.
>
> **Sin MySQL**, se puede trabajar con SQLite poniendo `DB_ENGINE=sqlite` en el `.env`. La demostración y el despliegue usan MySQL. En producción, la base es TiDB Cloud (`DB_ENGINE=tidb`, [B-2](./docs/integracion-y-despliegue.md#b-2-mysql-local-y-tidb-producción)).

### 6. Aplicar las migraciones
```bash
python manage.py migrate
```

### 7. Crear un superusuario para el panel de administración
```bash
python manage.py createsuperuser
```

### 8. Ejecutar el servidor de desarrollo
```bash
python manage.py runserver
```

| Dirección | Qué hay |
|---|---|
| `http://127.0.0.1:8000/` | Presentación del servicio (JSON con las rutas principales) |
| `http://127.0.0.1:8000/admin/` | Panel de administración de Django |
| `http://127.0.0.1:8000/api/` | Raíz de la API (interfaz navegable de DRF) |

### 9. Cargar los datos iniciales
```bash
python manage.py loaddata talleres preguntas innovaciones
```
| Fixture | Qué carga | Ids |
|---|---|---|
| `talleres` | Los 4 talleres con el título, el objetivo, la actividad y el producto de los documentos de la profesora; sin fecha límite y con 3 intentos. | 1 a 4 |
| `preguntas` | Las 30 preguntas **de ejemplo** del cuestionario, con 4 alternativas cada una y la correcta marcada. Las reales no están en el repositorio (ver abajo). | 1 a 30 y alternativas 1 a 120 |
| `innovaciones` | Los 5 casos ilustrativos de la biblioteca con sus pasos. | 1 a 5 y pasos 1 a 20 |

Si esos ids ya existen, `loaddata` los sobrescribe. La whitelist no va en un fixture: se carga a mano en `/admin/`.

Las **preguntas reales** de la profesora tampoco van en el repositorio, que es público, porque mostrarían la respuesta correcta. Se guardan en `datos_privados/preguntas_reales.json` (ignorada por Git), con los mismos ids que las de ejemplo, y se cargan solo en la base que las necesite: `python manage.py loaddata datos_privados/preguntas_reales.json`.

### 10. Ejecutar las pruebas
```bash
python manage.py test
```

Catálogo de las 366 pruebas, cómo correr un archivo, una clase o una prueba, y cómo escribir una nueva: [docs/pruebas.md](./docs/pruebas.md).

### 11. Crear cuentas para probar cada rol
La API exige iniciar sesión. Para probarla con un rol de ReflexIA:

1. En `/admin/` → **Usuarios autorizados**: autorizar el correo con su rol (por ejemplo, `profesor@ucen.cl` como Profesor guía). Su cuenta de Django **se crea sola**, sin contraseña, y recibe la invitación por correo. Sin `BREVO_API_KEY`, el correo con el enlace aparece en la consola de `runserver`.
2. Crear la contraseña con ese enlace, o en `/admin/` → **Usuarios** (de Django): abrir la cuenta con ese correo y ponerle una contraseña (enlace "este formulario", bajo el campo Contraseña).
3. En la API navegable, usar **Log in** (arriba a la derecha) con esa cuenta.

**Cuentas de prueba con correos que no existen:** autorizar un correo envía una invitación real si hay `BREVO_API_KEY`. Para no enviar a una dirección inexistente (rebota y gasta el cupo diario), crear primero en `/admin/` → **Usuarios** la cuenta de Django con ese correo como nombre de usuario y su contraseña, y después autorizar el correo: una cuenta que ya tiene contraseña no recibe invitación.

El superusuario del paso 7 puede hacer todo, sin rol de ReflexIA. Detalle en [docs/autenticacion-y-permisos.md](./docs/autenticacion-y-permisos.md).

---

## Producción (Render + TiDB)

| | |
|---|---|
| URL | https://reflexia-backend.onrender.com |
| Frontend | https://reflex-ia-iota.vercel.app (Vercel) |
| Servicio | Render, Web Service gratuito (Virginia). Tras 15 minutos sin visitas se duerme: la primera petición puede tardar cerca de un minuto. |
| Base de datos | TiDB Cloud Starter (compatible con MySQL), base `reflexia`, con TLS |
| Build Command | `./build.sh` (instala dependencias, `collectstatic` y `migrate`) |
| Start Command | `gunicorn reflexIA_Proyect.wsgi:application --threads 4 --timeout 120` (hilos y plazo mayor por las pruebas de carga) |
| Health Check | `/api/salud/` |

| Dirección | Qué hay |
|---|---|
| [`/`](https://reflexia-backend.onrender.com/) | Presentación del servicio (pública) |
| [`/api/salud/`](https://reflexia-backend.onrender.com/api/salud/) | Salud (pública) |
| [`/api/`](https://reflexia-backend.onrender.com/api/) | La API: pide sesión (`401` sin token) |
| [`/admin/`](https://reflexia-backend.onrender.com/admin/) | Panel de administración |

Por HTTP redirige a HTTPS (salvo `/api/salud/`) y envía HSTS por una hora.

### Variables en Render

Se cargan en **Environment** del servicio; los valores secretos no están en el repositorio.

| Variable | Valor |
|---|---|
| `PYTHON_VERSION` | `3.13.17` (solo en Render) |
| `DJANGO_SECRET_KEY` | Clave propia de producción, distinta de las locales |
| `DJANGO_DEBUG` | `False` |
| `DJANGO_ALLOWED_HOSTS` | `reflexia-backend.onrender.com` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://reflexia-backend.onrender.com` |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,https://reflex-ia-iota.vercel.app` |
| `DB_ENGINE` | `tidb` |
| `DB_NAME` | `reflexia` |
| `DB_USER`, `DB_PASSWORD`, `DB_HOST` | Los del botón **Connect** del cluster de TiDB |
| `DB_PORT` | `4000` |
| `DB_SSL` | `True` |
| `BREVO_API_KEY` | La clave de la API de Brevo ([docs/correo-brevo.md](./docs/correo-brevo.md), paso 3.4) |
| `DEFAULT_FROM_EMAIL` | `ReflexIA <reflexia.devs@gmail.com>` |
| `FRONTEND_URL` | `https://reflex-ia-iota.vercel.app` (para el enlace de los correos) |
| `PASSWORD_RESET_TIMEOUT` | `259200` (72 horas) |
| `IA_API_KEY` | La clave de la IA de "El Impulso" ([docs/ia-impulso.md](./docs/ia-impulso.md)) |

`TOKEN_HORAS`, `LOGIN_INTENTOS_MAXIMOS` y `LOGIN_BLOQUEO_MINUTOS` usan su valor por defecto. Si se regenera la contraseña de TiDB, hay que actualizar `DB_PASSWORD` en Render.

### Publicar una versión nueva

El servicio está conectado como repositorio público, así que **no se despliega solo**: después de cada merge a `main`, en Render → **Manual Deploy → Deploy latest commit**. `build.sh` aplica las migraciones nuevas; si algo falla, Render mantiene la versión anterior.

### Cargar datos en producción

Desde el computador, apuntando el `.env` a TiDB (con el bloque de TiDB de `.env.example` y los datos reales):

```bash
python manage.py loaddata talleres preguntas innovaciones   # primera vez
python manage.py loaddata datos_privados/preguntas_reales.json  # preguntas reales (archivo que no está en GitHub)
python manage.py createsuperuser
```

Luego volver el `.env` a MySQL. **No correr `python manage.py test` apuntando a TiDB.** La whitelist se carga a mano en `/admin/` de producción (paso 11).

---

## Autenticación y permisos

Todas las rutas de `/api/` (salvo `/api/salud/`) exigen, en este orden (la raíz `/` también es pública):

1. **Sesión iniciada:** un token (`Authorization: Token <token>`) o la sesión de Django. Sin ella, la API responde `401`.
2. **Correo activo en la whitelist** (`/api/usuarios/`). Si no está o fue revocado, responde `403`.
3. **Rol permitido** para esa acción. Si no, responde `403`.

Un estudiante solo ve y modifica sus propios registros, y no ve qué alternativa de una pregunta es la correcta.

| Método | Ruta | Qué hace |
| :--- | :--- | :--- |
| POST | `/api/auth/token/` | Recibe `username` y `password` y devuelve `{"token": "...", "vence": "..."}`. No requiere sesión. Tras 5 contraseñas incorrectas, el correo queda bloqueado 6 minutos (`429`). |
| GET | `/api/auth/yo/` | Devuelve `id`, `correo`, `nombre`, `rol` y `es_superusuario` de quien hace la petición. `id` es el de la whitelist. |
| PATCH | `/api/auth/yo/` | Recibe `nombre` y cambia el nombre propio ("Mi cuenta"). Responde lo mismo que el `GET`. Otros campos se ignoran. |
| POST | `/api/auth/salir/` | Cierra la sesión: borra el token. |
| POST | `/api/auth/crear-contrasena/` | Recibe `uid`, `token` (del enlace del correo) y `password`, y guarda la contraseña. **Pública**. |
| POST | `/api/auth/recuperar/` | Recibe `correo` y envía un enlace para crear una nueva contraseña. Siempre responde lo mismo. **Pública**, con límite de pedidos. |
| POST | `/api/auth/cambiar-contrasena/` | Recibe `password_actual` y `password_nueva`, y devuelve un token nuevo. |
| POST | `/api/usuarios/<id>/invitar/` | Reenvía la invitación por correo. Solo administrador. |
| — | `/api-auth/login/` | Login de sesión para la API navegable. |
| GET | `/api/salud/` | Devuelve `{"estado": "ok"}` si la API está en línea. **Pública**: no requiere sesión. La usan Render y las pruebas de carga. |
| GET | `/` | Devuelve el nombre del servicio, `"estado": "ok"` y dónde están la API, la salud y el admin. **Pública**. |

Quién puede hacer qué (**L** leer · **C** crear · **E** editar y eliminar):

| Recurso | Estudiante | Profesor guía | Administrador |
|---|---|---|---|
| Usuarios autorizados | — | — | L C E |
| Talleres | L | L C E | — |
| Preguntas teóricas | L (sin la respuesta correcta) | L C E | — |
| Intentos de cuestionario | L C (los suyos) | L | — |
| Reflexiones | L C E (las suyas) | L | — |
| Retroalimentaciones | L (las de sus reflexiones) | L C E | — |
| Evaluaciones | L (las suyas) | L C E | — |
| Innovaciones | L (solo publicadas) | L C E | — |

Las sesiones duran `TOKEN_HORAS` (2 horas por defecto): después, la API responde `401` con el código `sesion_vencida` y hay que volver a iniciar sesión.

Explicación completa, decisiones y pendientes: [docs/autenticacion-y-permisos.md](./docs/autenticacion-y-permisos.md).

---

## Formato de los errores

Todas las respuestas de error de la API tienen la misma forma; el código HTTP (400, 401, 403, 404…) indica el tipo de error:

```json
{
  "error": "validacion",
  "mensaje": "Revisa los datos enviados: hay campos con errores.",
  "campos": {
    "nota": ["Debe ser un número entre 1.0 y 7.0, con un decimal como máximo."]
  }
}
```

* `error`: código corto (`validacion`, `json_invalido`, `no_autenticado`, `credenciales_invalidas`, `sesion_vencida`, `cuenta_bloqueada`, `sin_permiso`, `no_encontrado`, `metodo_no_permitido`, `tipo_no_soportado`, `error_servidor`).
* `mensaje`: texto general, listo para mostrar.
* `campos`: errores de cada campo; vacío si el error no es de un campo.

Cuando la sección de cada recurso dice que la API responde `400 Bad Request` con el motivo, el motivo llega en `campos` (o en `mensaje`, si no es de un campo). Códigos, ejemplos y decisiones: [docs/errores.md](./docs/errores.md).

---

## Endpoints

Esta sección se completa en cada etapa. Los permisos de cada recurso están en la tabla de [Autenticación y permisos](#autenticación-y-permisos).

### 1. Recurso: Usuarios autorizados (`/api/usuarios/`)

Whitelist de correos que pueden ingresar a ReflexIA (HU-01).

| Método | Ruta | Acción |
| :--- | :--- | :--- |
| GET | `/api/usuarios/` | Lista todos los usuarios autorizados |
| POST | `/api/usuarios/` | Autoriza un correo nuevo |
| GET | `/api/usuarios/<id>/` | Muestra un usuario |
| PUT / PATCH | `/api/usuarios/<id>/` | Modifica un usuario (por ejemplo, revoca su acceso) |
| DELETE | `/api/usuarios/<id>/` | Elimina un usuario definitivamente |

* **Payload esperado (JSON):**
  ```json
  {
    "correo": "ana.perez@ucen.cl",
    "nombre": "Ana Pérez",
    "rol": "student"
  }
  ```
* **Valores permitidos:** `rol` = `student`, `teacher` o `admin`; `estado` = `active` o `revoked`.
* **Validaciones:** el correo debe terminar en `@ucen.cl` y no puede repetirse (sin importar mayúsculas). Si no se cumple, la API responde `400 Bad Request` con el motivo.

### 2. Recurso: Talleres (`/api/talleres/`)

Los cuatro talleres de la práctica, con su plazo y su límite de intentos (HU-03, HU-06, HU-09).

| Método | Ruta | Acción |
| :--- | :--- | :--- |
| GET | `/api/talleres/` | Lista los talleres, ordenados por número |
| POST | `/api/talleres/` | Crea un taller |
| GET | `/api/talleres/<id>/` | Muestra un taller |
| PUT / PATCH | `/api/talleres/<id>/` | Modifica un taller (por ejemplo, su plazo o sus intentos) |
| DELETE | `/api/talleres/<id>/` | Elimina un taller |
| POST | `/api/talleres/<id>/revisar-datos/` | Busca datos sensibles en las respuestas que el estudiante tiene en pantalla, sin guardarlas (solo estudiantes) |

* **Payload esperado (JSON):**
  ```json
  {
    "numero": 1,
    "titulo": "Identificación del incidente",
    "objetivo": "Reconocer un incidente crítico ocurrido en el aula.",
    "actividad": "Describir el contexto, el hecho, los actores y su relevancia.",
    "producto": "Relato del incidente crítico.",
    "fecha_limite": "2026-12-04",
    "intentos_maximos": 3
  }
  ```
* **Opcionales:** `fecha_limite` (por defecto sin plazo) e `intentos_maximos` (por defecto 3).
* **Validaciones:** `numero` es único y va de 1 a 4; `intentos_maximos` va de 1 a 3; `fecha_limite` debe ser una fecha real en formato `AAAA-MM-DD`. Si no se cumple, la API responde `400 Bad Request` con el motivo.

**Revisar datos sensibles (`POST /api/talleres/<id>/revisar-datos/`).** Para el botón "Detectar datos sensibles": recibe `{"textos": {"descripcion": "...", "guiding-4": "..."}}` con las claves de las preguntas del taller. Primero aplica las reglas locales; si no encuentran nada, revisa la IA, que atrapa nombres sueltos ("mikzulat no quiso trabajar"). Una respuesta ya revisada no se vuelve a enviar a la IA. Responde `revision` (`reglas`, `completa` o `solo_reglas` si la IA no estaba disponible), `hallazgos` (pregunta, fragmento, tipo y posición) y `mensaje`. Máximo 20 por hora. Detalles en [docs/ia-impulso.md](./docs/ia-impulso.md).

### 3. Recurso: Preguntas teóricas (`/api/preguntas/`)

Banco de preguntas del cuestionario del marco teórico, cada una con sus alternativas (HU-04).

| Método | Ruta | Acción |
| :--- | :--- | :--- |
| GET | `/api/preguntas/` | Lista las preguntas, cada una con sus alternativas |
| POST | `/api/preguntas/` | Crea una pregunta |
| GET | `/api/preguntas/<id>/` | Muestra una pregunta con sus alternativas |
| PUT / PATCH | `/api/preguntas/<id>/` | Modifica una pregunta (por ejemplo, la desactiva) |
| DELETE | `/api/preguntas/<id>/` | Elimina una pregunta junto con sus alternativas |

* **Payload esperado (JSON):**
  ```json
  {
    "enunciado": "¿Qué es un incidente crítico en el contexto de la práctica docente?",
    "activa": true
  }
  ```
* **Respuesta (GET):** cada pregunta incluye la lista `alternativas`, con `id`, `texto` y `es_correcta`.
* **Opcionales:** `activa` (por defecto `true`).
* **Validaciones:** `enunciado` no puede estar vacío. Si no se cumple, la API responde `400 Bad Request` con el motivo.
* **Alternativas:** por ahora se cargan desde el panel de administración, en la misma pantalla de la pregunta. En la API son de solo lectura.

### 4. Recurso: Intentos de cuestionario (`/api/intentos-cuestionario/`)

Cada vez que un estudiante rinde el cuestionario del marco teórico, con su resultado (HU-04).

| Método | Ruta | Acción |
| :--- | :--- | :--- |
| GET | `/api/intentos-cuestionario/` | Lista los intentos, del más reciente al más antiguo |
| POST | `/api/intentos-cuestionario/` | Registra un intento |
| GET | `/api/intentos-cuestionario/<id>/` | Muestra un intento |
| PUT / PATCH | `/api/intentos-cuestionario/<id>/` | Modifica un intento |
| DELETE | `/api/intentos-cuestionario/<id>/` | Elimina un intento |

* **Payload esperado (JSON):**
  ```json
  {
    "estudiante": 1,
    "numero_intento": 4,
    "respuestas_correctas": 9,
    "nota": 5.0,
    "aprobado": true,
    "estado": "completed"
  }
  ```
* **Respuesta:** incluye además `correo_estudiante`, `nota_maxima` y `fecha`, que son de solo lectura. `nota_maxima` es la nota máxima del bloque del intento (DEC-15): 7.0 en los intentos 1 a 3, 5.0 en los 4 a 6 y 4.0 en los 7 a 9. La fecha se llena sola al crear el intento.
* **Valores permitidos:** `estado` = `completed` (Completado) o `timed-out` (Tiempo agotado), los mismos del frontend.
* **Opcionales:** `aprobado` (por defecto `false`) y `estado` (por defecto `completed`).
* **Validaciones:** `estudiante` es el id de un usuario autorizado con rol `student`; `numero_intento` va de 1 a 9 y no se repite para un mismo estudiante; `respuestas_correctas` va de 0 a 10; `nota` va de 1.0 a 7.0, con un decimal. Si no se cumple, la API responde `400 Bad Request` con el motivo.
* **Pendiente (tarea B-Q1):** por ahora la nota y `aprobado` los envía quien registra el intento. El cálculo en el servidor y el rechazo de intentos después de aprobar o de usar los 9 se agregan con el endpoint `rendir`.

### 5. Recurso: Reflexiones (`/api/reflexiones/`)

El análisis de un incidente crítico que cada estudiante escribe en un taller (HU-03): cuatro textos del relato y, en `respuestas`, las preguntas propias de cada taller.

| Método | Ruta | Acción |
| :--- | :--- | :--- |
| GET | `/api/reflexiones/` | Lista las reflexiones, por estudiante y número de taller |
| POST | `/api/reflexiones/` | Crea una reflexión (por ejemplo, un borrador) |
| GET | `/api/reflexiones/<id>/` | Muestra una reflexión |
| PUT / PATCH | `/api/reflexiones/<id>/` | Modifica una reflexión (por ejemplo, la envía) |
| DELETE | `/api/reflexiones/<id>/` | Elimina una reflexión (el estudiante no puede) |
| POST | `/api/reflexiones/<id>/pedir-impulso/` | "El Impulso": la IA evalúa el taller con su rúbrica, se guarda y descuenta un intento (solo el estudiante dueño) |

* **Payload esperado (JSON):**
  ```json
  {
    "estudiante": 1,
    "taller": 1,
    "contexto": "Curso de 30 estudiantes de segundo básico, sala con proyector.",
    "descripcion": "Durante una actividad grupal, un estudiante se negó a participar.",
    "actores": "La docente en formación, el estudiante y su grupo.",
    "relevancia": "Muestra la importancia de anticipar la dinámica de los grupos.",
    "respuestas": {"guiding-4": "Sentí inseguridad al no saber cómo responder."}
  }
  ```
* **Respuesta:** incluye además `correo_estudiante`, `numero_taller`, `intentos_usados`, `fecha_creacion` y `fecha_actualizacion`, que son de solo lectura. `fecha_actualizacion` cambia cada vez que se guarda.
* **Valores permitidos:** `estado` = `draft` (borrador), `submitted` (enviada) o `reviewed` (revisada).
* **Opcionales:** los cuatro textos (por defecto vacíos, para guardar borradores incompletos), `respuestas` (por defecto `{}`) y `estado` (por defecto `draft`).
* **`respuestas`:** objeto `{"clave": "texto"}` con las preguntas del formulario de cada taller; las claves las define el frontend. Admite hasta 30 respuestas, claves de hasta 60 caracteres y textos de hasta 12.000. En un PATCH, si no se envía se conserva; si se envía, reemplaza a la anterior.
* **Validaciones:** `estudiante` es el id de un usuario autorizado con rol `student`; `taller` es el id de un taller existente; un estudiante tiene una sola reflexión por taller. Si no se cumple, la API responde `400 Bad Request` con el motivo.
* **Reglas del estudiante:** la reflexión nace como `draft`, solo puede pasar a `submitted`, no puede cambiar de taller ni eliminarse. Guardar un borrador nunca descuenta intentos.

**El Impulso (`POST /api/reflexiones/<id>/pedir-impulso/`).** La IA evalúa las respuestas guardadas del taller con la rúbrica de la profesora: un nivel del 1 al 4 por criterio y pistas para el estudiante. El servidor calcula la nota sugerida (escala del 60 %), guarda el impulso con una copia de las respuestas y descuenta un intento. Desde el segundo impulso, solo se reevalúan los criterios cuyas respuestas cambiaron, y si no cambió ninguna responde `400` sin descontar. Hay que guardar el borrador antes de pedirlo. Detalles y formato completo en [docs/ia-impulso.md](./docs/ia-impulso.md).

```json
{"confirmo_anonimizacion": true}
```

* **Respuesta 201:** `retroalimentacion`, `intentos_usados` e `intentos_maximos`. La retroalimentación trae el comentario general en `propuesta_ia` y las pistas en `detalle_ia.pistas` (`paso` = campo del relato o `guiding-N`, y `criterio`).
* **Antes de llamar a la IA, sin descontar:** 400 si falta la confirmación, si alguna respuesta tiene menos de 50 caracteres (dice cuáles), si todas suman más de 15.000, si ya se usaron los intentos, o `datos_sensibles` si detecta un nombre, RUT, correo, teléfono o establecimiento.
* **Otros rechazos:** 503 `ia_no_disponible` si la IA no respondió (tampoco descuenta); 429 con más de 10 pedidos por hora; 403 si no es estudiante; 404 si la reflexión es de otro.

### 6. Recurso: Retroalimentaciones (`/api/retroalimentaciones/`)

Propuesta de la IA y comentario docente asociados a una reflexión (HU-02).

| Método | Ruta | Acción |
| :--- | :--- | :--- |
| GET | `/api/retroalimentaciones/` | Lista las retroalimentaciones |
| POST | `/api/retroalimentaciones/` | Registra una retroalimentación |
| GET | `/api/retroalimentaciones/<id>/` | Muestra una retroalimentación |
| PUT / PATCH | `/api/retroalimentaciones/<id>/` | Modifica su comentario o estado |
| DELETE | `/api/retroalimentaciones/<id>/` | Elimina una retroalimentación |

* **Payload esperado (JSON):**
  ```json
  {
    "reflexion": 1,
    "propuesta_ia": "Considera describir con más detalle la reacción del grupo.",
    "comentario_docente": "Buen análisis; profundiza en las causas.",
    "estado": "edited"
  }
  ```
* **Respuesta:** incluye `correo_estudiante` y `numero_taller` de la reflexión, y los datos del impulso (`detalle_ia`, `relato`, `numero_intento`, `fecha`); son de solo lectura.
* **Revisión docente:** `revision_docente` guarda las pistas editadas (`pistas`) y `notas_calificacion`.
* **Lo que no ve el estudiante:** la evaluación con la rúbrica (`nota_sugerida`, `justificacion_nota`, `rubrica`, `puntaje`, `puntaje_maximo` y `modelo`); `revision_docente` solo cuando el estado es `validated`.
* **Valores permitidos:** `estado` = `pending` (pendiente), `edited` (editada) o `validated` (validada).
* **Opcionales:** `comentario_docente` (por defecto vacío) y `estado` (por defecto `pending`).
* **Validaciones:** `reflexion` debe ser el id de una reflexión existente. La propuesta de IA es obligatoria.

### 7. Recurso: Evaluaciones (`/api/evaluaciones/`)

Nota y resultado oficial de un estudiante en un taller (HU-02, panel docente).

| Método | Ruta | Acción |
| :--- | :--- | :--- |
| GET | `/api/evaluaciones/` | Lista las evaluaciones |
| POST | `/api/evaluaciones/` | Registra una evaluación |
| GET | `/api/evaluaciones/<id>/` | Muestra una evaluación |
| PUT / PATCH | `/api/evaluaciones/<id>/` | Modifica la nota (el resultado se recalcula) |
| DELETE | `/api/evaluaciones/<id>/` | Elimina una evaluación |

* **Payload esperado (JSON):**
  ```json
  {
    "estudiante": 1,
    "taller": 1,
    "nota": 6.0
  }
  ```
* **Respuesta:** incluye `correo_estudiante`, `numero_taller`, `resultado` y `fecha`; son de solo lectura.
* **Resultado:** lo calcula el servidor desde la nota; si se envía, se ignora.
* **Valores posibles:** `resultado` = `approved` (aprobado) o `failed` (reprobado).
* **Validaciones:** el estudiante debe tener rol `student`; la nota va de 1.0 a 7.0, con un decimal; existe una sola evaluación por estudiante y taller. Desde 4,0 queda aprobado.

**Estudiantes (`/api/estudiantes/`).** Lista de solo lectura para el profesor guía (panel docente): los usuarios activos con rol `student`, con `id`, `correo` y `nombre`. Incluye a quienes aún no tienen actividad. `GET /api/estudiantes/<id>/` muestra uno. La gestión de la whitelist sigue en `/api/usuarios/`, solo para el administrador.

### 8. Recurso: Innovaciones (`/api/innovaciones/`)

Biblioteca de actuaciones mejoradas e innovaciones pedagógicas, cada una con sus pasos de implementación (HU-07).

| Método | Ruta | Acción |
| :--- | :--- | :--- |
| GET | `/api/innovaciones/` | Lista las innovaciones, por categoría y título |
| GET | `/api/innovaciones/?categoria=formative` | Filtra por categoría |
| GET | `/api/innovaciones/?publicada=true` | Filtra por estado de publicación (`true` o `false`) |
| GET | `/api/innovaciones/?search=coevaluación` | Busca en título, resumen, contexto y etiquetas |
| POST | `/api/innovaciones/` | Crea una innovación |
| GET | `/api/innovaciones/<id>/` | Muestra una innovación con sus pasos |
| PUT / PATCH | `/api/innovaciones/<id>/` | Modifica una innovación (por ejemplo, la publica) |
| DELETE | `/api/innovaciones/<id>/` | Elimina una innovación junto con sus pasos |

* **Payload esperado (JSON):**
  ```json
  {
    "titulo": "Retroalimentación entre pares con pauta breve",
    "categoria": "formative",
    "resumen": "Propone usar criterios explícitos para que cada estudiante entregue una sugerencia concreta.",
    "contexto": "Procesos de escritura, resolución de problemas o elaboración de productos revisables.",
    "desafio": "La revisión suele llegar tarde o centrarse en impresiones generales.",
    "actuacion": "Incorporar una pausa de revisión por pares con criterios observables.",
    "impacto_esperado": "Se espera que el alumnado comprenda mejor los criterios.",
    "etiquetas": ["coevaluación", "criterios", "escritura"],
    "autor": 2,
    "publicada": true
  }
  ```
* **Respuesta:** incluye además `pasos` (lista con `id`, `orden` y `texto`), `correo_autor`, `fecha_creacion` y `fecha_actualizacion`, que son de solo lectura.
* **Valores permitidos:** `categoria` = `teaching` (Estrategias de enseñanza), `formative` (Evaluación formativa), `inclusion` (Inclusión y participación) o `community` (Vinculación con el entorno).
* **Opcionales:** `etiquetas` (por defecto lista vacía), `autor` (por defecto sin autor) y `publicada` (por defecto `false`).
* **Validaciones:** `autor` es el id de un usuario autorizado con rol `teacher` o `admin`; `etiquetas` es una lista de textos sin comas; un filtro `?categoria=` o `?publicada=` con un valor no permitido responde `400 Bad Request`.
* **Pasos:** por ahora se cargan desde el panel de administración, en la misma pantalla de la innovación. En la API son de solo lectura.

---

## Flujo de trabajo incremental

La configuración inicial (etapa 0) está en `main`. Cada etapa siguiente se desarrolla en su propia rama y se integra a `main` mediante un Pull Request:

```bash
git switch main
git pull
git switch -c recurso-<nombre>     # por ejemplo, recurso-talleres
# ... commits de la etapa ...
git push -u origin recurso-<nombre>
```

Dentro de cada rama, el recurso se agrega en commits pequeños, con este orden:

1. Modelo en `models.py` y su migración.
2. Registro en `admin.py` y prueba desde el panel.
3. Serializer en `serializers.py`.
4. ViewSet en `views.py`.
5. Ruta en `urls.py` y prueba en `/api/`.
6. Pruebas en `tests.py` (`python manage.py test`).

El detalle de cada etapa y los mensajes de commit sugeridos están en [docs/plan-incremental.md](./docs/plan-incremental.md).
