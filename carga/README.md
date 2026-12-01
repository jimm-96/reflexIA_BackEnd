# Pruebas de carga con Locust

Pruebas de carga de la API de ReflexIA (tareas C-1 a C-5). El detalle y la
matriz de escenarios están en la sección 9 de
[`docs/integracion-y-despliegue.md`](../docs/integracion-y-despliegue.md#9-pruebas-de-carga-con-locust-estudiante-3).

Locust tiene su propio entorno virtual y su propio `requirements-carga.txt`,
separados del backend: así Render no lo instala al desplegar.

## Preparar el entorno

Desde `reflexIA_BackEnd/carga/`, con Python 3.13:

```powershell
py -3.13 -m venv .venv-carga
.\.venv-carga\Scripts\Activate.ps1
pip install -r requirements-carga.txt
locust --version
```

`.venv-carga/` está en `.gitignore`.

## Cuentas de carga

Locust inicia sesión como el frontend (`POST /api/auth/token/`), con dos
cuentas que deben existir **en local y en producción**:

| Correo | Rol | Para qué |
|---|---|---|
| `carga-estudiante@ucen.cl` | Estudiante | E1, E2 y E4 |
| `carga-profesor@ucen.cl` | Profesor guía | E3 |

1. Agregar el correo a la whitelist (en `/admin/`, "Usuarios autorizados"). La
   cuenta de Django se crea sola, sin contraseña.
2. Definir su contraseña: en local con
   `python manage.py changepassword <correo>`; en producción, en `/admin/`,
   "Usuarios" → el correo → "Cambiar contraseña".
3. Usar **la misma contraseña** en las dos cuentas. Se entrega a Locust por la
   variable de entorno `LOCUST_PASSWORD`; **nunca** se escribe en un archivo.
4. E2 (guardar borrador) necesita que `carga-estudiante` tenga **una reflexión**
   creada (por ejemplo, entrando a la app y guardando un borrador del Taller 1).

El bloqueo tras 5 contraseñas incorrectas (B-4) no afecta a E4: solo cuenta
las contraseñas **incorrectas**, y E4 usa la correcta. La API tampoco limita
la cantidad de peticiones (no hay *throttling*), así que no hay que cambiar
ningún límite para medir.

## Correr un escenario

Con el entorno activado y el backend encendido:

```powershell
$env:LOCUST_PASSWORD = '<contraseña de las cuentas de carga>'
locust -f locustfile.py EstudianteConsulta --headless -u 10 -r 10 -t 1m `
       --host http://127.0.0.1:8000 `
       --csv resultados/local/e1_10 --html resultados/local/e1_10.html
```

**En local usen `127.0.0.1`, no `localhost`.** En Windows, Python intenta
primero `localhost` por IPv6 (`::1`), pero `runserver` escucha solo en IPv4:
cada conexión nueva espera unos 2 segundos antes de usar IPv4 (medido: 2,03 s
contra 0,004 s). Con `localhost`, todos los tiempos salen inflados.

Para mostrarlo en vivo, la interfaz web se ve mejor:
`locust -f locustfile.py --host http://127.0.0.1:8000` y abrir
`http://localhost:8089`.
