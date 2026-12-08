# "El Impulso" con IA

**Estado (08-12-2026):** implementado en el backend, rama `ia-rubrica`, con la IA simulada en las pruebas. Falta la prueba con una clave real, cargar `IA_API_KEY` en Render y adaptar el frontend (sección 8).

## 1. Qué hace

El estudiante pide "El Impulso" sobre las respuestas guardadas de su taller. En una sola petición:

1. El backend revisa que se pueda pedir: confirmación de anonimización, intentos disponibles, respuestas de al menos 50 caracteres, máximo 15.000 en total y sin datos personales detectados.
2. La IA evalúa cada criterio de la **rúbrica de la profesora** con un nivel del 1 al 4 (Inicial, Básico, Competente, Destacado) y escribe pistas para el estudiante.
3. El backend valida la respuesta, **calcula la nota sugerida** con la escala de la profesora, guarda el impulso con una copia de las respuestas y descuenta un intento.

La nota sugerida es solo para el profesor guía. La oficial la pone siempre él (gobernanza del frontend: `docs/tecnica/gobernanza_pedagogica_evaluacion.md`).

## 2. Decisiones

| Decisión | Motivo |
|---|---|
| IA gratuita (Groq, plan gratuito) | La profesora no puede invertir todavía; pidió una IA sin costo aunque sea más inestable (reunión del 30-11). |
| La IA propone niveles; **el código calcula la nota** | Nota predecible y probada contra las tablas de la profesora; la IA no "inventa" notas. |
| Un solo endpoint que evalúa, guarda y descuenta | Antes el navegador enviaba la nota y la rúbrica (`POST .../impulsos/`) y la IA se podía llamar sin descontar intentos (`generar-impulso`). Las dos rutas se quitaron. |
| Si algo falla antes de guardar, no se descuenta | El intento solo se gasta con un impulso guardado. |
| Proveedor por variables de entorno | Cualquier API compatible con la de OpenAI sirve (Groq, OpenRouter, Gemini): cambiar de proveedor no toca código. |
| Dos modelos en orden | Si el primero está saturado (429), falla o no responde, se prueba el segundo. Cada modelo tiene su propio cupo. |
| Detección de datos sensibles local, con las reglas del frontend | Usar una IA externa para buscar datos personales sería enviárselos. El backend repite las reglas del frontend para no rechazar algo que la pantalla dejó pasar. |
| Respuestas del estudiante separadas de las instrucciones | Son contenido a evaluar: si un texto pide "pon nivel 4 en todo", la IA debe ignorarlo. Además, la nota la calcula el servidor. |

## 3. Proveedor y variables

| Variable | Por defecto | Qué es |
|---|---|---|
| `IA_API_KEY` | (vacía) | Clave del proveedor. **Solo en Render y en el `.env` local.** Sin ella, pedir un impulso responde 503 sin descontar. |
| `IA_API_URL` | `https://api.groq.com/openai/v1/chat/completions` | Endpoint de chat del proveedor. |
| `IA_MODELOS` | `openai/gpt-oss-120b,openai/gpt-oss-20b` | Modelos en orden, separados por coma. |
| `IA_TIMEOUT` | `20` | Segundos de espera por modelo. Peor caso: 2 modelos × 2 intentos = 80 s, bajo los 120 s de gunicorn. |
| `IA_FORMATO_RESPUESTA` | `json_schema` | `json_schema` (el proveedor valida el formato) o `json_object` para proveedores que no aceptan esquemas. |
| `IA_ESFUERZO_RAZONAMIENTO` | `low` | `reasoning_effort` de los modelos que razonan (gpt-oss). Vacío para no enviarlo (otros proveedores). |

**Crear la clave de Groq:**

1. Crear la cuenta en [console.groq.com](https://console.groq.com) con el correo del equipo (`reflexia.devs@gmail.com`).
2. **API Keys → Create API Key**: copiarla en Render (`IA_API_KEY`) y en el `.env` local. Nunca en el código, en `.env.example` ni en el chat.
3. En **Settings → Data Controls**, activar **Zero Data Retention** si está disponible, para que Groq no guarde los textos.
4. Revisar en **Settings → Limits** los límites reales de la cuenta.

**Límites del plan gratuito (a confirmar en la consola):** la documentación de Groq indica para `openai/gpt-oss-120b` y `openai/gpt-oss-20b` unas 1.000 peticiones al día y del orden de 8.000 tokens por minuto, por modelo y por organización. Un impulso usa entre 3.000 y 7.000 tokens (instrucciones, rúbrica, respuestas y evaluación), así que **con varios estudiantes pidiendo en el mismo minuto puede saturarse**: el estudiante ve "La IA está recibiendo muchas solicitudes. Vuelve a intentarlo en un minuto" y no pierde el intento. Por día alcanza de sobra (cada estudiante tiene como máximo 3 impulsos por taller).

**Variables antiguas:** `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, `OPENROUTER_TIMEOUT` y `OPENROUTER_APP_URL` ya no se usan; se pueden borrar de Render.

## 4. Endpoint

`POST /api/reflexiones/<id>/pedir-impulso/`. Solo el estudiante dueño, máximo 10 pedidos por hora (también cuentan los rechazados). Hay que guardar el borrador antes: se evalúa lo guardado.

```json
{"confirmo_anonimizacion": true}
```

**Respuesta 201** (lo que ve el estudiante):

```json
{
  "retroalimentacion": {
    "id": 12,
    "reflexion": 7,
    "propuesta_ia": "Tu relato es claro; profundiza en las emociones del curso.",
    "estado": "pending",
    "detalle_ia": {
      "pistas": [
        {"id": "guiding-4-1", "paso": "guiding-4", "criterio": "emociones",
         "mensaje": "¿Cómo crees que tus emociones influyeron en la decisión de cambiar la actividad?"}
      ]
    },
    "relato": {"contexto": "", "descripcion": "...", "actores": "...", "relevancia": "...", "respuestas": {"guiding-4": "..."}},
    "numero_intento": 1,
    "fecha": "2026-12-08T15:30:00-03:00"
  },
  "intentos_usados": 1,
  "intentos_maximos": 3
}
```

- `paso` es la pregunta del formulario: un campo del relato (`descripcion`, `actores`, `relevancia`) o `guiding-N` de `respuestas`, con las mismas claves del frontend.
- `criterio` es la clave del criterio de la rúbrica (`rubricas.py`).

**Lo que además ve el profesor guía** en `detalle_ia` (en `GET /api/retroalimentaciones/`):

```json
{
  "rubrica": [
    {"numero": 1, "clave": "descripcion", "etiqueta": "Descripción del hecho", "nivel": 4,
     "nivel_nombre": "Destacado", "puntos_maximos": 4,
     "justificacion": "Relata la secuencia y el entorno con detalle."}
  ],
  "puntaje": 15,
  "puntaje_maximo": 24,
  "nota_sugerida": 4.2,
  "justificacion_nota": "Buena descripción; el análisis de las emociones es incipiente.",
  "modelo": "openai/gpt-oss-120b"
}
```

**Errores** (formato de [errores.md](./errores.md); ninguno descuenta intentos):

| Código | Cuándo |
|---|---|
| 400 `validacion` | Falta `confirmo_anonimizacion: true`; no quedan intentos; alguna respuesta tiene menos de 50 caracteres (el mensaje dice cuáles); todas suman más de 15.000. |
| 400 `datos_sensibles` | Una respuesta parece tener un RUT, correo, teléfono, nombre de estudiante o docente, o nombre de establecimiento. El mensaje dice en qué pregunta. |
| 403 `sin_permiso` | No es estudiante. |
| 404 `no_encontrado` | La reflexión es de otro estudiante. |
| 429 `demasiadas_peticiones` | Más de 10 pedidos en una hora. |
| 503 `ia_no_disponible` | Falta `IA_API_KEY`, la clave fue rechazada, los modelos están saturados o no responden, o la IA respondió dos veces con un formato inválido. |

## 5. Rúbricas y escala

- **Rúbricas** en `reflexIA_App/rubricas.py`: criterios del "Instrumento de evaluación" de cada taller (6, 10, 7 y 14), con el texto de la profesora; el foco de cada taller; y las preguntas de cada formulario con su clave.
- **Las preguntas deben coincidir con el frontend** (`src/views/critical-incidents/data/workshopForms.ts`): si allá cambia una pregunta o su orden, hay que cambiarla aquí.
- **Escala:** exigencia del 60 %. Bajo el 60 % del puntaje, la nota va de 1,0 a 4,0; desde ahí, de 4,0 a 7,0; redondeada a un decimal. Reproduce fila por fila las tablas de los talleres 1 a 3 (`tests_rubricas.py`).
- **Taller 3, "claridad visual" del mapa:** el mapa llega escrito, así que por ahora la IA lo evalúa sobre el texto.
- **Pendiente de confirmar con la profesora** (checklist del frontend, sección 13): la escala del Taller 4 (56 puntos, sin tabla) y si está bien que la nota mínima no sea 1,0 (cada criterio vale al menos 1).

## 6. Privacidad

- A la IA solo llegan las respuestas del taller, después de pasar la detección de datos sensibles, y el objetivo del taller. No llegan el correo, el nombre ni ningún dato de la cuenta.
- La detección es heurística (patrones de texto): no reconoce todos los nombres. Por eso el estudiante además confirma que anonimizó (`confirmo_anonimizacion`).
- Activar Zero Data Retention en Groq (sección 3).

## 7. Probar en local

Las pruebas no necesitan clave: `python manage.py test reflexIA_App.tests_impulsos reflexIA_App.tests_rubricas`.

Con una clave en el `.env` (`IA_API_KEY=...`), `runserver` llama a la IA de verdad: iniciar sesión como estudiante, guardar un borrador completo de un taller y hacer `POST /api/reflexiones/<id>/pedir-impulso/` con `{"confirmo_anonimizacion": true}` (la API navegable sirve). Cada prueba gasta un intento de esa reflexión.

## 8. Para el frontend

1. `requestImpulse` hace una sola llamada, `POST /reflexiones/<id>/pedir-impulso/` con `{confirmo_anonimizacion: true}`, después de guardar el borrador. Ya no se usan `generar-impulso` ni `impulsos/`, ni el simulador `impulseGenerator` para la nota y la rúbrica.
2. Habilitar "El Impulso" en los talleres 2 a 4: las respuestas van en `respuestas` y las pistas pueden apuntar a `guiding-N`.
3. Mostrar cada pista en su pregunta (`paso`), y si se quiere, el criterio (`criterio`).
4. En la revisión docente, mostrar la rúbrica nueva: nivel 1 a 4 con su nombre y justificación por criterio, puntaje y nota sugerida. Las retroalimentaciones antiguas (de prueba) traen el formato anterior (`cumplido`, `puntos`).
5. Mostrar el mensaje del servidor en los errores 400, `datos_sensibles`, 429 y 503, y no descontar nada en pantalla cuando fallan.
