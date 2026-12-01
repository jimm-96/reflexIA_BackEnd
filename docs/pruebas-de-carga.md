# Pruebas de carga

Informe de las pruebas de carga de la API de ReflexIA (tareas C-1 a C-5). Cómo
prepararlas y correrlas está en [`carga/README.md`](../carga/README.md); la
matriz de escenarios, en la sección 9 de
[`integracion-y-despliegue.md`](./integracion-y-despliegue.md#9-pruebas-de-carga-con-locust-estudiante-3).

Herramienta: **Locust 2.47.0**. Cada usuario simulado inicia sesión como el
frontend (`POST /api/auth/token/`) y luego repite las peticiones de su
escenario, con una pausa de 1 a 5 segundos entre una y otra, como una persona.
Cada fila de la matriz dura **1 minuto**. Los resultados completos (CSV y HTML
de Locust) están en [`carga/resultados/`](../carga/resultados/).

## Escenarios

| Escenario | Clase en `locustfile.py` | Qué hace cada usuario |
|---|---|---|
| E0 Salud | `Salud` | `GET /api/salud/`: línea base, sin base de datos ni autenticación |
| E1 Estudiante consulta | `EstudianteConsulta` | Lee talleres, preguntas e innovaciones |
| E2 Guarda borrador | `EstudianteGuardaBorrador` | `PATCH` repetido de su reflexión (no descuenta intentos) |
| E3 Profesor revisa | `ProfesorRevisa` | Lee las 4 listas del panel docente (estudiantes, reflexiones, evaluaciones, intentos) |
| E4 Login | `Login` | Inicia sesión una y otra vez |

**Métricas:** RPS (peticiones atendidas por segundo), **mediana** (la mitad de
las peticiones tardó menos), **p95** (el 95 % tardó menos: muestra a los peor
atendidos) y **% de errores**.

---

## 1. Local (C-3)

`runserver` de Django con MySQL 8.4, en el mismo equipo que Locust
(Windows 11), el 01-12-2026. Los usuarios entran de a 10 por segundo.

| Escenario | Usuarios | Peticiones | RPS | Mediana (ms) | p95 (ms) | Errores |
|---|---|---|---|---|---|---|
| E0 Salud | 10 | 403 | 6,8 | 4 | 9 | 0 % |
| E0 Salud | 50 | 1.935 | 32,5 | 5 | 11 | 0 % |
| E0 Salud | 100 | 3.670 | 61,7 | 5 | 14 | 0 % |
| E1 Estudiante consulta | 10 | 299 | 5,1 | 42 | 97 | 0 % |
| E1 Estudiante consulta | 50 | 1.421 | 24,3 | 57 | 160 | 0 % |
| E1 Estudiante consulta | 100 | 2.532 | 43,3 | 160 | 680 | 0 % |
| E2 Guarda borrador | 10 | 191 | 3,3 | 77 | 710 | 0 % |
| E2 Guarda borrador | 50 | 902 | 15,5 | 64 | 690 | 0 % |
| E3 Profesor revisa | 10 | 1.114 | 19,0 | 41 | 100 | 0 % |
| E3 Profesor revisa | 50 | 2.990 | 51,2 | 450 | 1.100 | 0 % |
| E4 Login | 10 | 309 | 5,3 | 370 | 570 | 0 % |
| E4 Login | 25 | 713 | 12,0 | 520 | 1.200 | 0 % |

Los totales incluyen el login inicial de cada usuario. Sin él, el guardado de
E2 con 50 usuarios tiene mediana de **61 ms** y p95 de **140 ms**; el p95 de
690 ms viene del login.

**Lectura:**
- **0 % de errores en las 12 filas**, hasta 100 usuarios simultáneos.
- **E0 escala casi lineal** (de 6,8 a 61,7 RPS) con 5 ms de mediana: el
  servidor en sí no es el límite.
- **E3 es la lectura más pesada:** con 50 usuarios, la mediana sube a 450 ms
  (listas con relaciones; `select_related` evita consultas N+1, pero
  `runserver` atiende todo en un solo proceso).
- **E4 (login) es el más caro por petición:** 370 ms de mediana con solo 10
  usuarios, por el hash de la contraseña (ver sección 3).

---

## 2. Producción (C-4)

Render (plan gratuito: 0,1 CPU y 512 MB, `gunicorn` con su configuración por
defecto) y TiDB Cloud Starter, el 01-12-2026 a las 02:17 (hora de Chile), sin
otros usuarios. Cargas bajas, como pide la guía. Render se despertó antes de
medir (22,6 s la primera petición). Los usuarios entran de a 5 por segundo.

| Escenario | Usuarios | Peticiones | RPS | Mediana (ms) | p95 (ms) | Errores |
|---|---|---|---|---|---|---|
| E0 Salud | 5 | 177 | 3,0 | 150 | 190 | 0 % |
| E0 Salud | 10 | 360 | 6,1 | 150 | 180 | 0 % |
| E0 Salud | 20 | 705 | 11,9 | 150 | 160 | 0 % |
| E1 Estudiante consulta | 5 | 81 | 1,4 | 530 | 11.000 | 0 % |
| E1 Estudiante consulta | 10 | 109 | 1,8 | 880 | 28.000 | 30 % |
| E1 Estudiante consulta | 20 | 101 | 1,7 | 240 | 37.000 | 85 % |
| E2 Guarda borrador | 5 | 5 | — | 320 | 480 | 100 %* |
| E2 Guarda borrador | 10 | 42 | 0,7 | 530 | 33.000 | 21 % |
| E3 Profesor revisa | 5 | 146 | 2,5 | 950 | 5.400 | 7 % |
| E3 Profesor revisa | 10 | 176 | 3,0 | 610 | 22.000 | 53 % |
| E4 Login | 5 | 43 | 0,7 | 340 | 18.000 | 67 % |

\* E2 con 5 usuarios empezó mientras Render se reiniciaba tras la fila
anterior: sus 5 logins recibieron 502. Las filas posteriores a E1 con 20
usuarios están afectadas por esos reinicios.

Todos los errores son **502 Bad Gateway** de Render. Al terminar la matriz, el
servicio respondió 502 durante menos de un minuto y **se recuperó solo**
(`/api/salud/` volvió a 200 a las 02:28:44).

### Medición escalonada

Para separar el costo del login del de las consultas, se repitieron E1 y E3
con 10 usuarios **entrando de a uno cada 5 segundos** (como llegarían de
verdad) durante 2 minutos:

| Escenario | Usuarios | Peticiones | RPS | Mediana (ms) | p95 (ms) | Errores | Login (mediana) |
|---|---|---|---|---|---|---|---|
| E1 Estudiante consulta | 10, de a 1 cada 5 s | 261 | 2,2 | 1.200 | 5.200 | **0 %** | 4,6 s |
| E3 Profesor revisa | 10, de a 1 cada 5 s | 293 | 2,5 | 2.300 | 6.600 | **0 %** | 5,2 s |

Entrando de a poco, **no hubo errores**: el problema de la matriz era que los
logins llegaban juntos. Aun así, con 10 usuarios conectados las respuestas se
vuelven lentas (mediana de 1,2 a 2,3 s) y el servicio atiende unas **2,5
peticiones por segundo**: es la capacidad de 0,1 CPU.

---

## 3. Análisis

### El cuello de botella en producción: el login

Un login **solo**, sin carga, tarda unos **4 segundos** en producción (medido
tres veces: 4,19 s, 3,94 s y 4,76 s), contra unos 0,4 s en local. La consulta
de talleres, con el mismo token, tarda 0,35 a 0,44 s.

La causa es intencional: Django 6.1 guarda las contraseñas con **PBKDF2 de
1.500.000 iteraciones**, para que un atacante no pueda probar millones de
contraseñas por segundo. Ese cálculo usa CPU, y el plan gratuito de Render da
**0,1 CPU**.

Con la configuración por defecto, **gunicorn usa un solo proceso que atiende
una petición a la vez**. Si 10 usuarios inician sesión juntos, hacen fila:
10 × 4 s = 40 s. gunicorn corta a los **30 segundos** un proceso que no
responde; Render recibe ese corte como **502** y, si su revisión de salud
falla, reinicia el servicio. Eso explica que E0 (sin login) tenga 0 % de
errores con 20 usuarios mientras que los escenarios con login fallan desde 10.

### Local contra producción

| | Local | Producción |
|---|---|---|
| Salud (E0), mediana | 5 ms | 150 ms (red hasta Render) |
| Login solo | ~0,4 s | ~4 s |
| Usuarios sin errores | 100 (con login simultáneo) | 20 en E0; ~5 con login simultáneo; 10 si entran de a poco |
| Capacidad con usuarios conectados | 43 RPS (E1, 100 usuarios) | ~2,5 RPS (E1 y E3, 10 usuarios) |

La diferencia de E0 (5 ms contra 150 ms) es la **latencia de red** hasta
Render. La del login es la **CPU**: el mismo cálculo, con unas 10 veces menos
procesador.

### Recomendaciones

1. **Configurar gunicorn con hilos y un plazo mayor** (**aplicado el 01-12-2026**),
   en el *Start Command* de Render:
   `gunicorn reflexIA_Proyect.wsgi:application --threads 4 --timeout 120`.
   Los hilos dejan pasar las consultas livianas (y la revisión de salud de
   Render) mientras un login calcula su hash, y el plazo mayor evita que
   gunicorn corte los logins en fila. No agrega CPU, pero evita los 502 y los
   reinicios.
2. **Plan con más CPU** si se usa con un curso completo: el escenario real más
   exigente es el inicio de una clase, con todos los estudiantes iniciando
   sesión a la vez. Con 0,1 CPU, 30 logins juntos tardan unos 2 minutos.
3. **No bajar las iteraciones del hash:** es la protección de las contraseñas.
   La API ya reduce los logins: el token dura 2 horas y se reutiliza mientras
   no venza (B-4).

---

## 4. Hallazgos y cambios

| # | Hallazgo | Cómo se encontró | Qué se hizo |
|---|---|---|---|
| 1 | **Error 500 al crear la misma reflexión dos veces a la vez.** Dos peticiones simultáneas pasaban la validación "una reflexión por taller" y la base rechazaba la segunda con un `IntegrityError` (condición de carrera). | Escenario E2 con 4 usuarios: 3 errores 500 al crear la reflexión inicial. | `ReflexionViewSet.perform_create` atrapa el error y responde **400** con el mensaje de siempre. Prueba `test_reflexion_repetida_al_mismo_tiempo_responde_400`. Repetido E2 tres veces desde cero: **0 errores**. |
| 2 | **`localhost` agregaba 2 segundos en Windows.** Python intenta primero IPv6 (`::1`) y `runserver` solo escucha IPv4. | Todos los escenarios locales tenían máximos de ~2,1 s, incluso E0. Medido: 2,03 s con `localhost` contra 0,004 s con `127.0.0.1`. | La matriz local se repitió con `127.0.0.1` (la primera se descartó) y quedó documentado en `carga/README.md`. Con eso también desaparecieron los rechazos de conexión de `runserver`. |
| 3 | **El login en producción tarda ~4 s y, con varios a la vez, gunicorn se corta (502).** | Matriz de producción (sección 2). | Diagnóstico y recomendaciones en la sección 3. La configuración de gunicorn se cambia en Render, no en el repositorio: aplicada el 01-12-2026 (`--threads 4 --timeout 120`). |

Las consultas a la base no fueron un problema: las listas ya usan
`select_related`, y en local se mantuvieron bajo 200 ms de mediana hasta con
50 usuarios, salvo E3.

---

## 5. Cómo repetirlas

Ver [`carga/README.md`](../carga/README.md). En resumen:

```powershell
cd carga
.\.venv-carga\Scripts\Activate.ps1
$env:LOCUST_PASSWORD = '<contraseña de las cuentas de carga>'
locust -f locustfile.py EstudianteConsulta --headless -u 10 -r 10 -t 1m `
       --host http://127.0.0.1:8000 `
       --csv resultados/local/e1_10 --html resultados/local/e1_10.html
```

En producción: despertar Render antes (`/api/salud/`), cargas bajas y detener
la prueba si aparecen 502 seguidos.
