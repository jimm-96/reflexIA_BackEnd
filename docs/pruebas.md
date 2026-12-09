# Pruebas del backend

Catálogo de las pruebas automáticas de la API de ReflexIA y cómo correrlas. Las pruebas del frontend (Jest + React Testing Library) están en `docs/pruebas.md` de [reflexIA](https://github.com/gvbr-iel/reflexIA).

Herramienta: **`TestCase` de Django** con el `APIClient` de Django REST Framework. Las pruebas no necesitan el servidor encendido: Django crea una base de datos de prueba aparte, la usa y la borra al terminar, sin tocar los datos de desarrollo ni los de producción.

**Cada integrante agrega aquí sus pruebas** en el mismo PR que las crea: una fila por prueba en la tabla de su clase y, si el archivo es nuevo, su sección.

---

## Cómo correrlas

Con el entorno virtual activado y las dependencias instaladas (`pip install -r requirements.txt`).

**Base de datos.** Las pruebas usan el motor que indique `DB_ENGINE` en el `.env`:
- `mysql` (por defecto): MySQL debe estar encendido, y Django crea la base `test_reflexia`. El usuario de la base necesita permiso sobre ella (ver [B-2](./integracion-y-despliegue.md#b-2-mysql-local-y-tidb-producción)).
- `sqlite`: para un equipo sin MySQL, basta con `DB_ENGINE=sqlite`. Django usa una base en memoria.
- No corran las pruebas contra TiDB (`tidb`): tardan minutos y usan el servidor de producción.

| Qué | Comando |
|---|---|
| Todas | `python manage.py test` |
| Un archivo | `python manage.py test reflexIA_App.tests_permisos` |
| Una clase | `python manage.py test reflexIA_App.tests_permisos.IntentosPermisosTests` |
| Una prueba | `python manage.py test reflexIA_App.tests_permisos.IntentosPermisosTests.test_un_intento_rendido_no_se_modifica` |
| Con el nombre de cada prueba | `python manage.py test -v 2` |
| Detenerse en el primer fallo | `python manage.py test --failfast` |
| Más rápido, en paralelo (solo con `DB_ENGINE=sqlite`)* | `python manage.py test --parallel` |

Cada tabla indica el comando de su clase; para una sola prueba, se agrega `.nombre_de_la_prueba` al final.

\* Con MySQL, `--parallel` crea una copia de la base por proceso (`test_reflexia_1`, `test_reflexia_2`…), y el usuario `reflexia` solo tiene permiso sobre `test_reflexia`.

Al cierre de este documento: **366 pruebas en 14 archivos, todas pasan.**

**Tipos:**
- **Unitaria:** prueba un modelo, una señal, una función o la configuración del panel de administración, sin pasar por la API.
- **Integración:** hace una petición HTTP de punta a punta (URL, autenticación, permisos, serializador, base de datos y formato de la respuesta).

## Resumen

| Archivo | Qué cubre | Pruebas | Tarea |
|---|---|---|---|
| [`tests_permisos.py`](#tests_permisospy-autenticación-y-permisos-por-rol) | Autenticación y permisos por rol | 37 | etapa 9 y B-8 |
| [`tests_cuentas.py`](#tests_cuentaspy-cuentas-y-sesiones) | Cuentas y sesiones | 39 | B-4 |
| [`tests_contrasenas.py`](#tests_contrasenaspy-contraseñas-por-correo) | Contraseñas por correo: invitación automática, reenvío, crear, recuperar y cambiar la contraseña | 53 | CAM-05 |
| [`tests_errores.py`](#tests_errorespy-formato-uniforme-de-errores) | Formato uniforme de errores | 21 | etapa 10 y C-2 |
| [`tests_configuracion.py`](#tests_configuracionpy-configuración-para-integrar-y-desplegar) | Configuración para integrar y desplegar (raíz, salud, login de la API navegable, CORS, HTTPS y backend de TiDB) | 17 | B-3, B-6 y B-7 |
| [`tests.py`](#testspy-datos-y-validaciones) | Datos y validaciones de modelos, API y panel de administración | 38 | etapas 6 a 8, DEC-15, B-8 y B-I2 |
| [`tests_datos_iniciales.py`](#tests_datos_inicialespy-datos-iniciales) | Datos iniciales (fixtures de talleres y preguntas) | 8 | B-5 |
| [`tests_impulsos.py`](#tests_impulsospy-el-impulso-y-protección-de-intentos) | El Impulso con IA: evaluación con la rúbrica, niveles conservados, datos personales, descuento y protección de los intentos | 38 | B-I2 y GAP-07 |
| [`tests_rubricas.py`](#tests_rubricaspy-rúbricas-escala-de-notas-y-llamada-a-la-ia) | Escala de notas, rúbricas, preguntas de cada criterio, respuesta de la IA, niveles conservados, datos sensibles y llamada al proveedor | 36 | GAP-07 |
| [`tests_medicion.py`](#tests_medicionpy-comando-para-medir-el-impulso) | Comando `medir_impulsos` (con la IA simulada) | 7 | GAP-07 |
| [`tests_datos_sensibles.py`](#tests_datos_sensiblespy-detección-de-datos-sensibles) | Detección de datos sensibles: reglas locales, revisión con IA, caché y `revisar-datos` | 28 | HU-05 y GAP-06 |
| [`tests_respuestas.py`](#tests_respuestaspy-respuestas-de-los-formularios) | Respuestas de los formularios de cada taller | 12 | B-10 |
| [`tests_calificacion.py`](#tests_calificacionpy-nota-del-cuestionario) | Regla de la nota del cuestionario | 9 | B-Q1 |
| [`tests_rendir.py`](#tests_rendirpy-rendir-el-cuestionario) | Rendir el cuestionario: el servidor corrige y guarda el intento | 23 | B-Q1 |
| **Total** | 120 unitarias y 246 de integración | **366** | |

---

## `tests_permisos.py`: Autenticación y permisos por rol

Cada petición exige sesión, un correo activo en la whitelist y un rol permitido (RN-01, RN-02). Las clases parten con un usuario de cada rol, cada uno con su cuenta de Django y su token. **37 pruebas.** Tarea: etapa 9 y B-8.

```bash
python manage.py test reflexIA_App.tests_permisos
```

### `AutenticacionTests`

Sesión y whitelist. Comando: `python manage.py test reflexIA_App.tests_permisos.AutenticacionTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_sin_credenciales_responde_401` | Integración | Sin token, la API responde 401. |
| `test_token_permite_usar_la_api` | Integración | Con un token válido se puede usar la API. |
| `test_token_rechaza_credenciales_incorrectas` | Integración | El login con contraseña incorrecta no entrega token. |
| `test_cuenta_fuera_de_la_whitelist_responde_403` | Integración | Una cuenta de Django sin correo en la whitelist recibe 403. |
| `test_acceso_revocado_responde_403` | Integración | Un correo revocado recibe 403 aunque su token sea válido. |
| `test_el_correo_se_compara_sin_mayusculas` | Integración | La whitelist reconoce el correo aunque cambien las mayúsculas. |

### `UsuarioActualTests`

`GET /api/auth/yo/`. Comando: `python manage.py test reflexIA_App.tests_permisos.UsuarioActualTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_devuelve_correo_y_rol_de_la_whitelist` | Integración | Devuelve el correo, el nombre y el rol de la whitelist. |
| `test_devuelve_el_id_de_la_whitelist` | Integración | Devuelve el `id` de la whitelist (el que se envía como `estudiante`), no el de la cuenta de Django. |
| `test_superusuario_sin_whitelist_no_tiene_rol` | Integración | Un superusuario que no está en la whitelist recibe `rol: null`. |
| `test_sin_sesion_responde_401` | Integración | Sin sesión responde 401. |

### `UsuariosPermisosTests`

`/api/usuarios/` (whitelist). Comando: `python manage.py test reflexIA_App.tests_permisos.UsuariosPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_solo_el_administrador_gestiona_la_whitelist` | Integración | Solo el administrador gestiona la whitelist; el estudiante y el profesor reciben 403. |

### `EstudiantesPermisosTests`

`/api/estudiantes/` (B-8). Comando: `python manage.py test reflexIA_App.tests_permisos.EstudiantesPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_profesor_lista_solo_estudiantes_activos` | Integración | El profesor guía ve solo a los estudiantes activos. |
| `test_solo_entrega_id_correo_y_nombre` | Integración | No expone el rol, el estado ni las fechas de la whitelist. |
| `test_el_detalle_de_alguien_que_no_es_estudiante_responde_404` | Integración | Pedir a un administrador por esta ruta responde 404. |
| `test_estudiante_y_administrador_no_acceden` | Integración | El estudiante y el administrador reciben 403. |
| `test_el_profesor_no_puede_escribir` | Integración | El profesor no puede crear, modificar ni eliminar (403). |
| `test_ni_un_superusuario_escribe_por_esta_ruta` | Integración | La ruta es de solo lectura incluso para un superusuario (405). |

### `TalleresPermisosTests`

`/api/talleres/`. Comando: `python manage.py test reflexIA_App.tests_permisos.TalleresPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_estudiante_lee_pero_no_crea` | Integración | El estudiante lee los talleres, pero no los crea. |
| `test_profesor_crea_y_edita` | Integración | El profesor guía crea y edita talleres. |
| `test_administrador_no_accede_a_los_talleres` | Integración | El administrador no tiene acceso a los talleres. |

### `PreguntasPermisosTests`

`/api/preguntas/`. Comando: `python manage.py test reflexIA_App.tests_permisos.PreguntasPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_estudiante_no_ve_la_respuesta_correcta_ni_preguntas_inactivas` | Integración | El estudiante no ve cuál es la alternativa correcta ni las preguntas inactivas. |
| `test_profesor_ve_la_respuesta_correcta_y_todas_las_preguntas` | Integración | El profesor ve todas las preguntas con la respuesta correcta. |
| `test_estudiante_no_crea_preguntas` | Integración | El estudiante no puede crear preguntas. |

### `IntentosPermisosTests`

`/api/intentos-cuestionario/`. Comando: `python manage.py test reflexIA_App.tests_permisos.IntentosPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_estudiante_no_registra_intentos_con_el_post_normal` | Integración | El estudiante no crea intentos con el POST normal, ni propios ni ajenos (403): solo con `rendir` (B-Q1). |
| `test_estudiante_solo_ve_sus_intentos` | Integración | El estudiante solo ve sus intentos; los ajenos responden 404. |
| `test_un_intento_rendido_no_se_modifica` | Integración | El estudiante no puede modificar un intento ya rendido (403): queda como registro. |
| `test_profesor_ve_todos_pero_no_registra` | Integración | El profesor ve los intentos de todos, pero no registra intentos. |

### `ReflexionesPermisosTests`

`/api/reflexiones/`. Comando: `python manage.py test reflexIA_App.tests_permisos.ReflexionesPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_estudiante_no_puede_pasar_su_reflexion_a_otro` | Integración | El estudiante no puede asignar su reflexión a otro estudiante. |
| `test_estudiante_no_ve_ni_edita_reflexiones_ajenas` | Integración | El estudiante no ve ni edita reflexiones ajenas. |
| `test_profesor_lee_pero_no_escribe_reflexiones` | Integración | El profesor lee las reflexiones, pero no las escribe. |

### `RetroalimentacionesPermisosTests`

`/api/retroalimentaciones/`. Comando: `python manage.py test reflexIA_App.tests_permisos.RetroalimentacionesPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_estudiante_solo_lee_la_de_sus_reflexiones` | Integración | El estudiante solo lee la retroalimentación de sus reflexiones. |
| `test_profesor_valida_la_retroalimentacion` | Integración | El profesor valida la retroalimentación de la IA. |

### `EvaluacionesPermisosTests`

`/api/evaluaciones/`. Comando: `python manage.py test reflexIA_App.tests_permisos.EvaluacionesPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_solo_el_profesor_pone_notas` | Integración | Solo el profesor guía pone notas. |
| `test_estudiante_solo_ve_sus_notas` | Integración | El estudiante solo ve sus notas. |

### `InnovacionesPermisosTests`

`/api/innovaciones/`. Comando: `python manage.py test reflexIA_App.tests_permisos.InnovacionesPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_estudiante_solo_ve_las_publicadas` | Integración | El estudiante solo ve las innovaciones publicadas, aunque pida los borradores. |
| `test_profesor_ve_borradores_y_publica` | Integración | El profesor ve los borradores y los publica. |
| `test_estudiante_no_publica` | Integración | El estudiante no puede publicar innovaciones. |

## `tests_cuentas.py`: Cuentas y sesiones

La cuenta de Django se crea y se borra junto con la whitelist; cierre de sesión, vencimiento del token, bloqueo del login y cambio del nombre propio. **39 pruebas.** Tarea: B-4.

```bash
python manage.py test reflexIA_App.tests_cuentas
```

### `CuentaConLaWhitelistTests`

La cuenta de Django sigue a la whitelist (`signals.py`). Comando: `python manage.py test reflexIA_App.tests_cuentas.CuentaConLaWhitelistTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_autorizar_un_correo_crea_su_cuenta_sin_contrasena` | Unitaria | Autorizar un correo crea su cuenta, sin contraseña. |
| `test_autorizar_desde_la_api_tambien_crea_la_cuenta` | Integración | Autorizar por `POST /api/usuarios/` también crea la cuenta, con el correo en minúsculas. |
| `test_una_cuenta_que_ya_existia_conserva_su_contrasena` | Unitaria | Si la cuenta ya existía, se usa esa y conserva su contraseña. |
| `test_editar_sin_cambiar_el_correo_no_toca_la_cuenta` | Unitaria | Editar el registro sin cambiar el correo no modifica la cuenta. |
| `test_cambiar_el_correo_renombra_la_cuenta` | Unitaria | Cambiar el correo renombra la cuenta y conserva la contraseña. |
| `test_revocar_no_borra_la_cuenta` | Unitaria | Revocar el acceso no borra la cuenta. |
| `test_eliminar_el_correo_borra_la_cuenta_y_su_token` | Unitaria | Eliminar el correo borra la cuenta y su token. |
| `test_nunca_borra_la_cuenta_de_un_superusuario` | Unitaria | Nunca se borra la cuenta de un superusuario. |

### `CerrarSesionTests`

`POST /api/auth/salir/`. Comando: `python manage.py test reflexIA_App.tests_cuentas.CerrarSesionTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_salir_borra_el_token` | Integración | Cerrar sesión borra el token. |
| `test_despues_de_salir_el_token_responde_401` | Integración | Después de salir, el token anterior responde 401. |
| `test_al_volver_a_entrar_recibe_un_token_nuevo` | Integración | Al volver a entrar se recibe un token nuevo. |
| `test_un_correo_revocado_tambien_puede_salir` | Integración | Un correo revocado también puede cerrar sesión. |
| `test_sin_sesion_responde_401` | Integración | Sin sesión responde 401. |
| `test_solo_acepta_post` | Integración | Solo acepta `POST`. |

### `VencimientoTests`

El token vence `TOKEN_HORAS` después de iniciar sesión (`authentication.py`). Comando: `python manage.py test reflexIA_App.tests_cuentas.VencimientoTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_el_login_dice_cuando_vence` | Integración | El login responde `vence` con la fecha y hora de vencimiento. |
| `test_antes_del_plazo_el_token_funciona` | Integración | Antes del plazo, el token funciona. |
| `test_un_token_vencido_responde_401_con_sesion_vencida` | Integración | Pasado el plazo, la API responde 401 con `sesion_vencida`. |
| `test_el_login_reemplaza_un_token_vencido` | Integración | Si el token guardado venció, el login entrega uno nuevo. |
| `test_el_login_reutiliza_un_token_vigente` | Integración | Si el token sigue vigente, el login devuelve el mismo: no cierra la sesión en otro equipo. |
| `test_el_plazo_se_configura_con_token_horas` | Integración | El plazo cambia con la variable `TOKEN_HORAS`. |

### `BloqueoDelLoginTests`

Bloqueo tras contraseñas incorrectas (`bloqueo_login.py`). Comando: `python manage.py test reflexIA_App.tests_cuentas.BloqueoDelLoginTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_cada_fallo_avisa_cuantos_intentos_quedan` | Integración | Cada contraseña incorrecta responde 400 con los intentos que quedan. |
| `test_el_quinto_fallo_bloquea_la_cuenta` | Integración | El quinto fallo responde 429 con `cuenta_bloqueada`. |
| `test_bloqueada_rechaza_incluso_la_contrasena_correcta` | Integración | Durante el bloqueo, incluso la contraseña correcta recibe 429. |
| `test_despues_de_6_minutos_puede_entrar` | Integración | Pasados 6 minutos (se adelanta el reloj) se puede entrar. |
| `test_un_login_correcto_reinicia_el_contador` | Integración | Un login correcto reinicia el contador de fallos. |
| `test_el_correo_se_cuenta_sin_mayusculas` | Integración | Los fallos se cuentan por correo sin importar las mayúsculas. |
| `test_el_bloqueo_de_un_correo_no_afecta_a_otro` | Integración | Bloquear un correo no afecta a otro. |
| `test_un_formulario_incompleto_no_cuenta_como_intento` | Integración | Un formulario sin contraseña no cuenta como intento fallido. |

### `NombrePropioTests`

`PATCH /api/auth/yo/`: cada persona cambia su propio nombre ("Mi cuenta" y el modal de bienvenida). Comando: `python manage.py test reflexIA_App.tests_cuentas.NombrePropioTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_cambia_el_nombre_y_responde_como_get` | Integración | Guarda el nombre y responde lo mismo que `GET /api/auth/yo/`. |
| `test_quita_los_espacios_del_inicio_y_del_final` | Integración | `"  Ana Pérez  "` se guarda como `"Ana Pérez"`. |
| `test_no_cambia_el_correo_el_rol_ni_el_estado` | Integración | Si vienen `correo`, `rol` o `estado`, se ignoran. |
| `test_rechaza_un_nombre_vacio` | Integración | Vacío o solo espacios: `400` con "Este campo no puede quedar vacío." en `campos.nombre`. |
| `test_sin_nombre_responde_400` | Integración | Sin `nombre`: `400` con "Este campo es obligatorio.". |
| `test_acepta_150_caracteres_y_rechaza_151` | Integración | El largo máximo es 150; con 151, "Puede tener como máximo 150 caracteres.". |
| `test_sin_sesion_responde_401` | Integración | Sin sesión responde `401`. |
| `test_un_correo_revocado_recibe_403` | Integración | Un correo revocado recibe `403` con `sin_permiso`. |
| `test_un_superusuario_sin_whitelist_recibe_403` | Integración | Un superusuario sin correo en la whitelist recibe `403`: no hay dónde guardar el nombre. |
| `test_put_no_esta_permitido` | Integración | `PUT` responde `405`: solo se acepta `PATCH`. |
| `test_la_api_navegable_muestra_el_formulario` | Integración | La API navegable muestra el formulario para cambiar el nombre. |

## `tests_contrasenas.py`: Contraseñas por correo

La invitación sale sola al autorizar un correo; reenvío desde la whitelist; crear, recuperar y cambiar la contraseña ([correo-brevo.md](./correo-brevo.md)). Ninguna prueba envía correos de verdad: Django los guarda en `mail.outbox`. Para simular que Brevo falla, se reemplaza el envío por uno que lanza un error. **53 pruebas.** Tarea: CAM-05.

```bash
python manage.py test reflexIA_App.tests_contrasenas
```

### `InvitacionAutomaticaTests`

Cuándo sale la invitación (`signals.py`). Usa `captureOnCommitCallbacks` para ejecutar lo que espera a que se confirme el guardado. Comando: `python manage.py test reflexIA_App.tests_contrasenas.InvitacionAutomaticaTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_autorizar_un_correo_envia_la_invitacion` | Unitaria | Autorizar un correo envía la invitación: destinatario, asunto, `Reply-To`, 72 horas y el enlace en el texto y en el HTML. |
| `test_no_sale_ningun_correo_si_el_guardado_falla` | Unitaria | Si la transacción se deshace, no sale ningún correo. |
| `test_un_envio_fallido_no_deshace_la_autorizacion` | Unitaria | Si Brevo falla, el correo y su cuenta quedan guardados, con el error anotado. |
| `test_no_invita_a_una_cuenta_que_ya_tiene_contrasena` | Unitaria | Una cuenta que ya tenía contraseña no recibe invitación. |
| `test_no_invita_a_un_superusuario` | Unitaria | La cuenta de un superusuario nunca recibe invitación. |
| `test_autorizar_un_correo_ya_revocado_no_invita` | Unitaria | Un correo creado como revocado no recibe invitación. |
| `test_editar_sin_cambiar_el_correo_ni_el_estado_no_invita` | Unitaria | Cambiar el rol no reenvía la invitación. |
| `test_restablecer_un_correo_revocado_invita_si_nunca_creo_su_contrasena` | Unitaria | Restablecer un correo revocado sin contraseña lo invita. |
| `test_restablecer_no_invita_si_ya_creo_su_contrasena` | Unitaria | Restablecer un correo que ya tiene contraseña no lo invita. |
| `test_corregir_el_correo_invita_a_la_direccion_nueva` | Unitaria | Corregir el correo invita a la dirección nueva. |
| `test_un_fixture_no_invita` | Unitaria | Un guardado de `loaddata` (`raw=True`) no envía invitaciones. |

### `InvitacionEnLaApiTests`

El campo `invitacion` de la respuesta de `/api/usuarios/`. Usa `TransactionTestCase`: como en el servidor, cada guardado se confirma de inmediato y el correo sale antes de armar la respuesta. Comando: `python manage.py test reflexIA_App.tests_contrasenas.InvitacionEnLaApiTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_autorizar_responde_que_la_invitacion_salio` | Integración | `POST /api/usuarios/` responde `201` con `invitacion: {"enviada": true}` y `cuenta_activada: false`. |
| `test_si_el_envio_falla_se_autoriza_igual_y_responde_el_error` | Integración | Si Brevo falla, responde `201` igual, con `invitacion` en el formato de errores (`correo_no_enviado`). |
| `test_la_carga_masiva_envia_un_correo_por_peticion` | Integración | Tres `POST` seguidos, como la carga masiva del frontend, envían tres correos. |
| `test_restablecer_por_patch_responde_la_invitacion` | Integración | Restablecer con `PATCH` responde el resultado de la invitación. |
| `test_editar_otra_cosa_responde_invitacion_null` | Integración | Cambiar el rol responde `invitacion: null` y no envía nada. |

### `CuentaActivadaTests`

El campo `cuenta_activada` de `/api/usuarios/`. Comando: `python manage.py test reflexIA_App.tests_contrasenas.CuentaActivadaTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_la_lista_dice_que_cuentas_estan_activadas` | Integración | `true` si la cuenta tiene contraseña y `false` si su invitación está pendiente. |
| `test_la_lista_no_hace_una_consulta_por_correo` | Integración | Listar 6 correos hace las mismas consultas que listar 1. |
| `test_cuenta_activada_es_de_solo_lectura` | Integración | Enviar `cuenta_activada` no cambia nada. |

### `ReenviarInvitacionTests`

`POST /api/usuarios/<id>/invitar/`. Comando: `python manage.py test reflexIA_App.tests_contrasenas.ReenviarInvitacionTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_reenvia_la_invitacion_a_una_cuenta_pendiente` | Integración | Responde `200` y envía la invitación. |
| `test_rechaza_una_cuenta_que_ya_creo_su_contrasena` | Integración | Responde `409` con `cuenta_activada` y no envía nada. |
| `test_rechaza_un_correo_revocado` | Integración | Responde `409` con `acceso_revocado`. |
| `test_si_brevo_falla_responde_503` | Integración | Responde `503` con `correo_no_enviado`. |
| `test_solo_el_administrador_puede_reenviar` | Integración | Estudiante y profesor guía reciben `403`. |
| `test_sin_sesion_responde_401` | Integración | Sin sesión responde `401`. |

### `CrearContrasenaTests`

`POST /api/auth/crear-contrasena/`. Para el vencimiento se adelanta el reloj del generador de tokens. Comando: `python manage.py test reflexIA_App.tests_contrasenas.CrearContrasenaTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_crea_la_contrasena_y_puede_iniciar_sesion` | Integración | Con el enlace se crea la contraseña, y con ella se inicia sesión. |
| `test_sirve_con_el_enlace_del_correo_de_invitacion` | Integración | El enlace que trae el correo de invitación sirve. |
| `test_el_enlace_sirve_una_sola_vez` | Integración | Usado una vez, responde `400` con `enlace_invalido`. |
| `test_el_enlace_vence_a_las_72_horas` | Integración | Pasadas 72 horas, responde `enlace_invalido`. |
| `test_antes_de_las_72_horas_el_enlace_sirve` | Integración | A las 71 horas todavía sirve. |
| `test_un_enlace_alterado_no_sirve` | Integración | Un token inventado, un `uid` mal formado o de una cuenta inexistente responden `enlace_invalido`. |
| `test_rechaza_una_contrasena_debil` | Integración | Corta, común, solo números o igual al correo: `400` con el motivo en `campos.password`. |
| `test_faltan_datos` | Integración | Sin datos, `400` con `uid`, `token` y `password` en `campos`. |
| `test_desbloquea_el_login_al_crear_la_contrasena` | Integración | Un correo bloqueado por 5 contraseñas incorrectas puede entrar apenas crea la nueva con el enlace. |
| `test_un_enlace_invalido_no_desbloquea_el_login` | Integración | Un enlace inválido no quita el bloqueo del login. |
| `test_cierra_las_sesiones_abiertas` | Integración | Al crear la contraseña se borra el token de esa cuenta. |
| `test_no_sirve_para_un_superusuario` | Integración | Un enlace de un superusuario responde `enlace_invalido`. |
| `test_un_token_de_sesion_vencido_no_la_bloquea` | Integración | Es pública: un encabezado `Authorization` inválido no la hace fallar. |

### `RecuperarContrasenaTests`

`POST /api/auth/recuperar/`. Cada prueba parte con la caché vacía, donde viven los límites. Comando: `python manage.py test reflexIA_App.tests_contrasenas.RecuperarContrasenaTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_envia_el_enlace_a_una_cuenta_activada` | Integración | Una cuenta con contraseña recibe el correo de recuperación. |
| `test_el_enlace_permite_crear_una_nueva_contrasena` | Integración | El enlace del correo cambia la contraseña. |
| `test_a_una_cuenta_pendiente_le_envia_la_invitacion` | Integración | Una cuenta sin contraseña recibe la invitación. |
| `test_responde_lo_mismo_exista_o_no_el_correo` | Integración | Un correo inexistente, revocado o de otro dominio recibe la misma respuesta, sin correo. |
| `test_no_envia_a_una_cuenta_administrada_a_mano` | Integración | Un superusuario no recibe el enlace. |
| `test_un_envio_fallido_responde_lo_mismo` | Integración | Si Brevo falla, la respuesta es la misma. |
| `test_el_correo_se_busca_sin_mayusculas` | Integración | `"  ACTIVA@UCEN.CL "` encuentra `activa@ucen.cl`. |
| `test_un_correo_mal_escrito_responde_400` | Integración | Un correo con mal formato responde `400` con `campos.correo`. |
| `test_limite_de_3_por_hora_para_un_correo` | Integración | El cuarto pedido para un correo responde `429` con `Retry-After`; otro correo puede seguir. |
| `test_limite_de_10_por_hora_desde_una_ip` | Integración | El pedido 11 desde una IP responde `429`. |

### `CambiarContrasenaTests`

`POST /api/auth/cambiar-contrasena/`. Comando: `python manage.py test reflexIA_App.tests_contrasenas.CambiarContrasenaTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_cambia_la_contrasena_y_entrega_un_token_nuevo` | Integración | Cambia la contraseña y entrega un token nuevo; el anterior responde `401`. |
| `test_rechaza_si_la_contrasena_actual_es_incorrecta` | Integración | `400` con `campos.password_actual`, sin cambiar nada. |
| `test_rechaza_una_contrasena_nueva_debil` | Integración | `400` con `campos.password_nueva`. |
| `test_sin_sesion_responde_401` | Integración | Sin sesión responde `401`. |
| `test_un_correo_revocado_no_puede_cambiarla` | Integración | Un correo revocado recibe `403`. |

## `tests_errores.py`: Formato uniforme de errores

Todos los errores responden `{"error", "mensaje", "campos"}` en español (`exceptions.py`). **21 pruebas.** Tarea: etapa 10 y C-2.

```bash
python manage.py test reflexIA_App.tests_errores
```

### `ValidacionTests`

Errores de validación (400). Comando: `python manage.py test reflexIA_App.tests_errores.ValidacionTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_campos_obligatorios_y_vacios` | Integración | Los campos obligatorios o vacíos aparecen en `campos` con un mensaje claro. |
| `test_opcion_invalida_lista_las_opciones_validas` | Integración | Una opción inválida lista las opciones válidas. |
| `test_nota_fuera_de_formato_explica_el_rango` | Integración | Una nota fuera de formato explica el rango permitido. |
| `test_tipos_invalidos` | Integración | Un tipo de dato incorrecto da un mensaje en español. |
| `test_llave_foranea_inexistente_o_de_otro_tipo` | Integración | Una referencia a un registro inexistente o de otro tipo se explica en su campo. |
| `test_conserva_los_mensajes_propios_del_proyecto` | Integración | Se conservan los mensajes propios de los serializadores, no los de DRF. |
| `test_correo_mal_escrito_recibe_un_solo_mensaje` | Integración | Un correo mal escrito recibe un solo mensaje. |
| `test_error_general_va_en_el_mensaje` | Integración | Un error que no es de un campo va en `mensaje`. |
| `test_reflexion_repetida_al_mismo_tiempo_responde_400` | Integración | Dos peticiones simultáneas crean la misma reflexión: la segunda responde 400 con el mensaje de siempre y no 500, y queda una sola (encontrado con la prueba de carga E2). |
| `test_filtro_invalido_usa_el_mismo_formato` | Integración | Un filtro inválido en la URL usa el mismo formato. |

### `CuerpoDeLaPeticionTests`

Cuerpo de la petición. Comando: `python manage.py test reflexIA_App.tests_errores.CuerpoDeLaPeticionTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_json_mal_escrito` | Integración | Un JSON mal escrito responde 400 con el formato uniforme. |
| `test_cuerpo_que_no_es_un_objeto` | Integración | Un cuerpo que no es un objeto JSON responde 400. |
| `test_formato_no_compatible` | Integración | Un `Content-Type` no compatible responde 415. |

### `OtrosErroresTests`

Errores que no son de validación. Comando: `python manage.py test reflexIA_App.tests_errores.OtrosErroresTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_registro_inexistente` | Integración | Un registro inexistente responde 404 indicando el id y el recurso. |
| `test_ruta_inexistente_responde_json` | Integración | Una ruta inexistente de la API responde 404 en JSON, no en HTML. |
| `test_ruta_sin_barra_final_sigue_redirigiendo` | Integración | Una ruta sin barra final sigue redirigiendo a la que la tiene. |
| `test_metodo_no_permitido_lista_los_permitidos` | Integración | Un método no permitido responde 405 y lista los permitidos. |
| `test_sin_sesion_y_token_invalido` | Integración | Sin sesión o con un token inválido responde 401 con el formato uniforme. |
| `test_login_con_credenciales_incorrectas` | Integración | El login con credenciales incorrectas responde 400 con un mensaje claro. |
| `test_sin_permiso_conserva_el_mensaje_del_rol` | Integración | Sin permiso responde 403 con el mensaje del rol. |
| `test_error_inesperado_responde_json_sin_detalles_internos` | Integración | Un error inesperado responde 500 en JSON, sin mostrar detalles internos. |

## `tests_configuracion.py`: Configuración para integrar y desplegar

Ruta de salud, raíz pública, login de la API navegable, CORS para el frontend, HTTPS en producción y backend de TiDB. **17 pruebas.** Tareas: B-3, B-6 y B-7.

```bash
python manage.py test reflexIA_App.tests_configuracion
```

### `SaludTests`

`GET /api/salud/` (la usan Render y las pruebas de carga). Comando: `python manage.py test reflexIA_App.tests_configuracion.SaludTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_responde_200_sin_sesion` | Integración | Responde 200 sin sesión. |
| `test_un_token_invalido_no_la_hace_fallar` | Integración | Un token inválido no la hace fallar. |
| `test_solo_acepta_get` | Integración | Solo acepta `GET`. |
| `test_el_resto_de_la_api_sigue_pidiendo_sesion` | Integración | El resto de la API sigue pidiendo sesión. |

### `InicioTests`

`GET /` (presenta el servicio en la URL pública). Comando: `python manage.py test reflexIA_App.tests_configuracion.InicioTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_responde_200_sin_sesion_y_dice_donde_esta_la_api` | Integración | Responde 200 sin sesión, con el nombre del servicio y las rutas de la API, la salud y el admin. |
| `test_solo_acepta_get` | Integración | Solo acepta `GET`. |

### `LoginNavegableTests`

Login de `/api-auth/login/` (API navegable). Comando: `python manage.py test reflexIA_App.tests_configuracion.LoginNavegableTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_sin_next_manda_a_la_api` | Integración | Sin `?next=`, después de entrar redirige a `/api/` (y no a `/accounts/profile/`, que no existe). |
| `test_con_next_manda_a_esa_ruta` | Integración | Con `?next=`, redirige a esa ruta. |

### `CorsTests`

CORS (`django-cors-headers`). Comando: `python manage.py test reflexIA_App.tests_configuracion.CorsTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_el_frontend_permitido_recibe_el_encabezado` | Integración | El origen del frontend permitido recibe `Access-Control-Allow-Origin`. |
| `test_el_frontend_puede_enviar_el_token` | Integración | La consulta previa del navegador permite enviar el encabezado `Authorization`. |
| `test_otro_origen_no_recibe_el_encabezado` | Integración | Un origen no permitido no recibe el encabezado. |
| `test_los_errores_tambien_llevan_el_encabezado` | Integración | Las respuestas de error también lo llevan, para que el frontend pueda leer el 401. |

### `HttpsTests`

HTTPS en producción (`SECURE_SSL_REDIRECT` y HSTS, activos con `DJANGO_DEBUG=False`). Las pruebas los activan con `override_settings`, porque durante `manage.py test` están apagados. Comando: `python manage.py test reflexIA_App.tests_configuracion.HttpsTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_por_http_redirige_a_https` | Integración | Una petición por HTTP responde 301 hacia la misma URL con `https://`. |
| `test_por_https_responde_normal_y_con_hsts` | Integración | Por HTTPS (el encabezado `X-Forwarded-Proto` que envía Render) responde normal y con `Strict-Transport-Security: max-age=3600`. |
| `test_salud_responde_tambien_por_http` | Integración | `/api/salud/` responde 200 también por HTTP, porque el Health Check de Render la llama sin HTTPS. |

### `TiDBBackendTests`

Backend `reflexIA_Proyect.tidb` (ver la sección B-6 de `docs/integracion-y-despliegue.md`). Revisan el SQL que generarían las migraciones, sin conectarse a TiDB. Comando: `python manage.py test reflexIA_App.tests_configuracion.TiDBBackendTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_no_pone_valor_por_defecto_en_columnas_json_ni_de_texto` | Unitaria | Al agregar un campo JSON o de texto, la columna se crea sin `DEFAULT`, que TiDB rechaza (error 1064). |
| `test_mantiene_el_valor_por_defecto_en_las_demas_columnas` | Unitaria | En las demás columnas (texto corto, números) el valor por defecto se mantiene. |

## `tests.py`: Datos y validaciones

Modelos, API y panel de administración de cada recurso. Usan un superusuario porque prueban datos y no permisos (los permisos están en `tests_permisos.py`). **38 pruebas.** Tarea: etapas 6 a 8, DEC-15, B-8 y B-I2.

```bash
python manage.py test reflexIA_App.tests
```

### `RetroalimentacionApiTests`

`/api/retroalimentaciones/`. Comando: `python manage.py test reflexIA_App.tests.RetroalimentacionApiTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_crud_y_relaciones_de_lectura` | Integración | Crear, listar, ver, modificar y eliminar; la respuesta incluye el correo del estudiante y el número del taller. |
| `test_rechaza_reflexion_inexistente_estado_invalido_y_propuesta_ausente` | Integración | Rechaza una reflexión inexistente, un estado inválido y la falta de propuesta de la IA. |
| `test_eliminar_reflexion_elimina_su_retroalimentacion` | Unitaria | Eliminar la reflexión elimina su retroalimentación. |

### `RetroalimentacionModeloTests`

Campos del impulso completo (B-I2). Comando: `python manage.py test reflexIA_App.tests.RetroalimentacionModeloTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_los_campos_del_impulso_son_opcionales` | Unitaria | Una retroalimentación sin impulso sigue siendo válida. |
| `test_guarda_el_impulso_completo` | Unitaria | Guarda el detalle, el relato y el número de intento. |
| `test_no_repite_el_numero_de_intento_en_una_reflexion` | Unitaria | No hay dos impulsos con el mismo intento en una reflexión. |
| `test_rechaza_un_numero_de_intento_fuera_de_rango` | Unitaria | El intento va de 1 a 3. |

### `EvaluacionApiTests`

`/api/evaluaciones/`. Comando: `python manage.py test reflexIA_App.tests.EvaluacionApiTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_crud_devuelve_nota_numerica_y_relaciones` | Integración | Crear, listar, ver, modificar y eliminar; la nota sale como número. |
| `test_acepta_limites_de_nota_y_rechaza_valores_fuera_de_rango_o_precision` | Integración | Acepta 1,0 y 7,0; rechaza 0,9, 7,1 y más de un decimal. |
| `test_rechaza_profesor_relaciones_inexistentes_y_duplicado` | Integración | Rechaza un profesor como estudiante, referencias inexistentes y una nota repetida. |
| `test_eliminar_estudiante_o_taller_elimina_evaluacion` | Unitaria | Eliminar el estudiante o el taller elimina la evaluación. |
| `test_desde_4_0_queda_aprobado_y_bajo_4_0_reprobado` | Integración | 4,0 aprueba y 3,9 reprueba. |
| `test_ignora_el_resultado_enviado` | Integración | El resultado sale de la nota aunque la petición diga otra cosa. |
| `test_guardar_solo_la_nota_actualiza_el_resultado` | Unitaria | Guardar solo la nota también guarda el resultado. |

### `EtapasSeisYSieteAdminTests`

Panel de administración de retroalimentaciones y evaluaciones. Comando: `python manage.py test reflexIA_App.tests.EtapasSeisYSieteAdminTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_modelos_estan_registrados_con_configuracion_esperada` | Unitaria | Están registrados con sus filtros y campos de solo lectura. |
| `test_formulario_admin_filtra_rol_y_exhibe_campos_de_fecha_solo_lectura` | Integración | El formulario solo ofrece estudiantes y no permite editar la fecha. |

### `InnovacionModeloTests`

Modelo `Innovacion` y sus pasos. Comando: `python manage.py test reflexIA_App.tests.InnovacionModeloTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_innovacion_nueva_queda_sin_publicar` | Unitaria | Una innovación nueva queda sin publicar. |
| `test_pasos_se_ordenan_y_no_repiten_orden` | Unitaria | Los pasos salen en orden y no se repite un número de orden. |
| `test_eliminar_innovacion_elimina_sus_pasos` | Unitaria | Eliminar la innovación elimina sus pasos. |
| `test_eliminar_autor_conserva_la_innovacion` | Unitaria | Eliminar al autor conserva la innovación, sin autor. |

### `InnovacionApiTests`

`/api/innovaciones/`. Comando: `python manage.py test reflexIA_App.tests.InnovacionApiTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_crud_entrega_pasos_etiquetas_y_autor` | Integración | Crear, listar, ver, modificar y eliminar, con los pasos, las etiquetas como lista y el correo del autor. |
| `test_acepta_innovacion_sin_autor_ni_etiquetas` | Integración | Acepta una innovación sin autor ni etiquetas. |
| `test_rechaza_autor_estudiante_o_inexistente_categoria_y_etiquetas_invalidas` | Integración | Rechaza un estudiante o un autor inexistente, una categoría inválida y etiquetas inválidas. |

### `InnovacionFiltrosTests`

Filtros de `/api/innovaciones/`. Comando: `python manage.py test reflexIA_App.tests.InnovacionFiltrosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_filtra_por_categoria_y_publicacion` | Integración | Filtra por categoría y por publicación. |
| `test_busca_por_texto_y_combina_con_categoria` | Integración | Busca por texto y lo combina con la categoría. |
| `test_rechaza_parametros_de_filtro_invalidos` | Integración | Rechaza filtros inválidos con 400. |

### `InnovacionFixtureTests`

Datos iniciales (`fixtures/`). Comando: `python manage.py test reflexIA_App.tests.InnovacionFixtureTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_carga_los_casos_de_ejemplo_del_frontend` | Unitaria | Carga las 5 innovaciones de ejemplo del frontend, publicadas y con sus 4 pasos. |

### `EtapaOchoAdminTests`

Panel de administración de innovaciones. Comando: `python manage.py test reflexIA_App.tests.EtapaOchoAdminTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_innovacion_esta_registrada_con_sus_pasos_en_linea` | Unitaria | Está registrada con sus pasos dentro del mismo formulario. |
| `test_formulario_admin_solo_ofrece_autores_docentes_o_administradores` | Integración | El formulario solo ofrece como autor a profesores o administradores. |

### `IntentoCuestionarioModeloTests`

Modelo `IntentoCuestionario` (DEC-15). Comando: `python manage.py test reflexIA_App.tests.IntentoCuestionarioModeloTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_nota_maxima_baja_por_bloques_de_tres_intentos` | Unitaria | La nota máxima es 7,0 en los intentos 1 a 3, 5,0 en los 4 a 6 y 4,0 en los 7 a 9. |
| `test_estado_por_defecto_es_completado` | Unitaria | El estado por defecto es `completed`. |
| `test_rechaza_numero_fuera_de_rango_y_estado_en_curso` | Unitaria | Rechaza el intento 0, el 10 y el estado `in-progress`. |

### `IntentoCuestionarioApiDec15Tests`

`/api/intentos-cuestionario/` (DEC-15). Comando: `python manage.py test reflexIA_App.tests.IntentoCuestionarioApiDec15Tests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_crea_intento_con_numero_estado_y_nota_maxima` | Integración | Crea el intento con su número, su estado y la nota máxima como número (igual que `maxGrade` del frontend). |
| `test_nota_maxima_es_solo_lectura` | Integración | La nota máxima la calcula el servidor: no se puede enviar. |
| `test_rechaza_numero_repetido_del_mismo_estudiante` | Integración | Rechaza un número de intento repetido del mismo estudiante. |
| `test_otro_estudiante_puede_usar_el_mismo_numero` | Integración | Otro estudiante puede usar el mismo número. |
| `test_rechaza_numero_fuera_de_rango_y_estado_invalido` | Integración | Rechaza números fuera de 1 a 9 y estados inválidos, indicando el campo. |

### `IntentoCuestionarioAdminDec15Tests`

Panel de administración de intentos. Comando: `python manage.py test reflexIA_App.tests.IntentoCuestionarioAdminDec15Tests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_admin_muestra_numero_estado_y_nota_maxima` | Unitaria | La lista muestra el número, el estado y la nota máxima. |

## `tests_datos_iniciales.py`: Datos iniciales

Los fixtures de `fixtures/` cargan en una base vacía y respetan las reglas de los modelos. Revisan la estructura y, en los talleres, los títulos y que no quede ningún texto provisional. **8 pruebas.** Tarea: B-5.

```bash
python manage.py test reflexIA_App.tests_datos_iniciales
```

### `LoaddataTests`

Comando: `python manage.py test reflexIA_App.tests_datos_iniciales.LoaddataTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_carga_los_fixtures_en_una_base_vacia` | Unitaria | `loaddata talleres preguntas innovaciones` funciona en una base vacía: 4 talleres, 30 preguntas y 5 innovaciones. |

### `TalleresFixtureTests`

`fixtures/talleres.json`. Comando: `python manage.py test reflexIA_App.tests_datos_iniciales.TalleresFixtureTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_trae_los_cuatro_talleres_con_los_titulos_oficiales` | Unitaria | Trae los talleres 1 a 4 con los títulos de los documentos de la profesora (los mismos del frontend). |
| `test_cada_taller_es_valido_y_tiene_sus_textos` | Unitaria | Cada taller pasa `full_clean()` y tiene objetivo, actividad y producto. |
| `test_sin_plazo_y_con_los_intentos_por_defecto` | Unitaria | Sin fecha límite (la fija el docente) y con 3 intentos. |
| `test_ningun_texto_es_provisional` | Unitaria | Ni el título, ni el objetivo, ni la actividad, ni el producto dicen "Provisional". |

### `PreguntasFixtureTests`

`fixtures/preguntas.json`. Comando: `python manage.py test reflexIA_App.tests_datos_iniciales.PreguntasFixtureTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_trae_las_treinta_preguntas_activas` | Unitaria | Trae 30 preguntas, todas activas, y 120 alternativas. |
| `test_cada_pregunta_tiene_cuatro_alternativas_y_una_sola_correcta` | Unitaria | Cada pregunta tiene 4 alternativas y exactamente una correcta. |
| `test_cada_pregunta_y_alternativa_es_valida` | Unitaria | Cada pregunta y alternativa pasa `full_clean()`. |

---

## `tests_impulsos.py`: El Impulso y protección de intentos

`POST /api/reflexiones/<id>/pedir-impulso/` y las reglas que impiden saltarse el límite de intentos. La IA se simula (`llamar_ia` en `impulsos_ia.py`): ninguna prueba llama a un proveedor real. **38 pruebas.** Tareas: B-I2 y GAP-07 ([docs/ia-impulso.md](./ia-impulso.md)).

```bash
python manage.py test reflexIA_App.tests_impulsos
```

### `PedirImpulsoTests`

Comando: `python manage.py test reflexIA_App.tests_impulsos.PedirImpulsoTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_guarda_el_impulso_y_descuenta_un_intento` | Integración | Responde 201, suma un intento y guarda el comentario general. |
| `test_el_servidor_calcula_la_nota_con_la_rubrica` | Integración | Con los niveles de la IA calcula puntaje (15 de 24) y nota (4,2), y guarda cada criterio con su etiqueta. |
| `test_las_pistas_indican_la_pregunta_y_el_criterio` | Integración | Cada pista trae `paso` y `criterio`. |
| `test_el_taller_1_no_necesita_contexto` | Integración | Su ficha no pide contexto: antes se rechazaba por eso. |
| `test_guarda_una_copia_de_las_respuestas` | Integración | La copia (relato y `respuestas`) no cambia si después se edita. |
| `test_evalua_un_taller_que_responde_en_respuestas` | Integración | Taller 2: la IA recibe su objetivo, sus 10 criterios y las preguntas con las respuestas. |
| `test_las_rutas_antiguas_ya_no_existen` | Integración | `generar-impulso` e `impulsos` responden 404. |

### `AntesDeLlamarALaIATests`

Lo que se rechaza sin llamar a la IA ni descontar. Comando: `python manage.py test reflexIA_App.tests_impulsos.AntesDeLlamarALaIATests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_requiere_confirmar_la_anonimizacion` | Integración | Sin `confirmo_anonimizacion: true` responde 400. |
| `test_rechaza_respuestas_cortas_y_dice_cuales` | Integración | El mensaje nombra solo las preguntas con menos de 50 caracteres. |
| `test_rechaza_respuestas_demasiado_largas` | Integración | Más de 15.000 caracteres en total responde 400. |
| `test_rechaza_datos_sensibles` | Integración | 400 `datos_sensibles`, con la pregunta y el tipo de dato. |
| `test_rechaza_pedir_mas_impulsos_que_el_limite_del_taller` | Integración | Al llegar al límite responde 400 sin llamar a la IA. |

### `ConservarNivelesTests`

Desde el segundo impulso, solo se reevalúa lo que cambió. Comando: `python manage.py test reflexIA_App.tests_impulsos.ConservarNivelesTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_sin_cambios_no_llama_a_la_ia_ni_descuenta` | Integración | El mismo texto otra vez responde 400 sin llamar a la IA ni gastar el intento. |
| `test_los_espacios_y_saltos_de_linea_no_cuentan_como_cambio` | Integración | Espacios o saltos de línea extra también responden 400. |
| `test_conserva_los_criterios_cuyas_respuestas_no_cambiaron` | Integración | Al cambiar solo guiding-4, la IA evalúa solo `emociones` y recibe los demás niveles como dados; el resto queda con `conservado: true` y su justificación. |
| `test_el_segundo_impulso_mantiene_las_pistas_de_lo_que_no_cambio` | Integración | Si la IA no deja pistas, un criterio conservado en nivel 3 recupera la pista del impulso anterior. |
| `test_un_impulso_del_formato_antiguo_no_se_conserva` | Integración | Un impulso de prueba sin `version_rubrica` no bloquea ni se conserva: se evalúa todo. |
| `test_otra_version_de_la_rubrica_reevalua_todo` | Integración | Con otra `VERSION_RUBRICA`, el mismo texto se evalúa entero. |

### `IANoDisponibleTests`

Comando: `python manage.py test reflexIA_App.tests_impulsos.IANoDisponibleTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_si_la_ia_no_responde_no_descuenta` | Integración | 503 `ia_no_disponible`, sin intento descontado ni impulso guardado. |
| `test_reintenta_una_vez_si_la_respuesta_no_sirve` | Integración | Una respuesta inválida se pide de nuevo; la segunda se guarda. |
| `test_dos_respuestas_que_no_sirven_no_descuentan` | Integración | Dos respuestas inválidas responden 503 y quedan en el log. |

### `DatosPersonalesEnElImpulsoTests`

La IA revisa, en la misma llamada, lo que las reglas no vieron. Comando: `python manage.py test reflexIA_App.tests_impulsos.DatosPersonalesEnElImpulsoTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_si_la_ia_encuentra_un_nombre_no_guarda_ni_descuenta` | Integración | 400 `datos_sensibles` con la pregunta y el fragmento tal como está en el texto; sin impulso ni intento gastado. |
| `test_ignora_un_dato_que_no_esta_en_el_texto` | Integración | Un dato que la IA "vio" pero no está en el texto no bloquea: responde 201. |

### `LimitePorTiempoTests`

Comando: `python manage.py test reflexIA_App.tests_impulsos.LimitePorTiempoTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_limita_los_pedidos_seguidos` | Integración | Pasado el límite responde 429 con el mensaje en español; también cuentan los rechazados. |

### `ImpulsoPermisosTests`

Quién pide y qué se ve. Comando: `python manage.py test reflexIA_App.tests_impulsos.ImpulsoPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_otro_estudiante_recibe_404` | Integración | No se pide sobre la reflexión de otro. |
| `test_profesor_y_administrador_no_piden_impulsos` | Integración | Reciben 403. |
| `test_el_estudiante_no_recibe_la_nota_sugerida_ni_la_rubrica` | Integración | El estudiante solo recibe las pistas; el profesor ve nota, rúbrica y puntaje. |
| `test_el_estudiante_ve_la_revision_solo_cuando_esta_validada` | Integración | Un borrador de revisión no se muestra. Acepta pistas sobre `guiding-N`. |
| `test_la_revision_rechaza_un_paso_que_no_existe` | Integración | Un `paso` que no es del relato ni `guiding-N` responde 400. |
| `test_el_profesor_no_modifica_la_propuesta_original` | Integración | La propuesta de la IA queda para auditar. |

### `ProteccionDeIntentosTests`

Formas de saltarse el límite. Comando: `python manage.py test reflexIA_App.tests_impulsos.ProteccionDeIntentosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_guardar_un_borrador_nunca_descuenta_intentos` | Integración | Invariante de HU-03. |
| `test_el_estudiante_no_reinicia_sus_intentos` | Integración | Enviar `intentos_usados` se ignora al editar. |
| `test_una_reflexion_nueva_no_trae_intentos_usados` | Integración | También se ignora al crear. |
| `test_el_estudiante_no_elimina_reflexiones` | Integración | Responde 403. |
| `test_el_estudiante_envia_su_borrador` | Integración | Puede pasar de `draft` a `submitted`. |
| `test_el_estudiante_no_hace_otros_cambios_de_estado` | Integración | Los demás cambios responden 400. |
| `test_una_reflexion_nueva_parte_como_borrador` | Integración | No puede nacer enviada ni revisada. |
| `test_el_estudiante_no_cambia_el_taller` | Integración | No puede liberar un taller para reiniciar intentos. |

---

## `tests_rubricas.py`: Rúbricas, escala de notas y llamada a la IA

Funciones de `rubricas.py` e `impulsos_ia.py`. Usan `SimpleTestCase`, sin base de datos, y simulan la red: ninguna prueba sale a internet. **36 pruebas.** Tarea: GAP-07.

```bash
python manage.py test reflexIA_App.tests_rubricas
```

### `EscalaDeNotasTests`

Comando: `python manage.py test reflexIA_App.tests_rubricas.EscalaDeNotasTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_reproduce_las_tablas_de_la_profesora` | Unitaria | Cada fila de las tablas de los talleres 1, 2 y 3 (24, 40 y 28 puntos) da la misma nota. |
| `test_taller_4_usa_la_misma_escala` | Unitaria | 56 puntos, 4,0 desde el 60 % (pendiente de confirmar con la profesora). |

### `RubricasTests`

Comando: `python manage.py test reflexIA_App.tests_rubricas.RubricasTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_cada_taller_tiene_los_criterios_de_su_instrumento` | Unitaria | 6, 10, 7 y 14 criterios. |
| `test_claves_unicas_y_preguntas_del_formulario` | Unitaria | Sin claves repetidas, y las preguntas usan las claves del frontend. |
| `test_los_talleres_1_3_y_4_evaluan_el_banco_de_prompts` | Unitaria | Su último criterio es el de los prompts. |
| `test_cada_criterio_indica_preguntas_de_su_taller` | Unitaria | `preguntas_por_criterio` cubre cada criterio con preguntas del taller, y toda pregunta está en algún criterio. |
| `test_lee_las_respuestas_del_relato_y_de_respuestas` | Unitaria | Lee cada pregunta de su campo; sin responder queda vacía. |

### `ValidarRespuestaTests`

Comando: `python manage.py test reflexIA_App.tests_rubricas.ValidarRespuestaTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_arma_el_detalle_con_la_nota_calculada` | Unitaria | Nivel 3 en los 6 criterios: 18 puntos y nota 5,1. |
| `test_acepta_json_entre_bloques_de_codigo` | Unitaria | Quita el bloque ` ```json ` si el modelo lo agrega. |
| `test_corta_los_textos_demasiado_largos` | Unitaria | Una pista larga se corta a 600 caracteres con "…". |
| `test_mueve_la_pista_a_una_pregunta_de_su_criterio` | Unitaria | Una pista en otra pregunta (o en un paso que no existe) pasa a la pregunta principal de su criterio. |
| `test_cambia_las_claves_de_las_preguntas_por_su_titulo` | Unitaria | "guiding-4" en una pista o un comentario se cambia por el título de la pregunta. |
| `test_deja_como_maximo_dos_pistas_por_criterio` | Unitaria | Las pistas que sobran de un criterio se descartan. |
| `test_rechaza_respuestas_que_no_sirven` | Unitaria | 12 casos: sin JSON, criterios que faltan, sobran o se repiten, niveles fuera de 1 a 4, textos vacíos y pistas sobre criterios ajenos. |

### `ConservarNivelesTests`

Comando: `python manage.py test reflexIA_App.tests_rubricas.ConservarNivelesTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_normaliza_espacios_y_saltos_de_linea` | Unitaria | Quita espacios al inicio y al final y junta los seguidos. |
| `test_lee_los_textos_de_la_copia_del_impulso` | Unitaria | Lee cada pregunta de la copia (`relato`) guardada. |
| `test_al_cambiar_las_causas_solo_se_reevaluan_sus_criterios` | Unitaria | El caso real del Taller 2: al reescribir guiding-7 se reevalúan solo `causas`, `causa_efecto` y `causas_diferencias`. |
| `test_sin_impulso_anterior_no_conserva_nada` | Unitaria | El primer impulso evalúa todo. |
| `test_validar_completa_la_rubrica_con_los_conservados` | Unitaria | Junta los niveles nuevos con los conservados e ignora un criterio conservado que la IA evaluó igual. |
| `test_un_criterio_conservado_sin_pista_recupera_las_anteriores` | Unitaria | Recupera hasta 2 pistas anteriores por criterio conservado bajo 4 y sin pista nueva; no las repite si hay pista nueva ni si el criterio está en 4. |
| `test_validar_exige_los_criterios_no_conservados` | Unitaria | Si falta uno de los que había que evaluar, la respuesta no sirve. |
| `test_el_esquema_pide_solo_los_criterios_a_evaluar` | Unitaria | El esquema pide solo los criterios cambiados; las pistas pueden ir a cualquiera. |

### `DatosSensiblesTests`

Comando: `python manage.py test reflexIA_App.tests_rubricas.DatosSensiblesTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_detecta_los_mismos_datos_que_el_frontend` | Unitaria | RUT, correo, teléfono, nombres de estudiantes y docentes, y establecimientos. |
| `test_no_marca_textos_anonimizados` | Unitaria | "un colegio de La Serena" o "un estudiante" no se marcan. |

### `LlamarALaIATests`

Comando: `python manage.py test reflexIA_App.tests_rubricas.LlamarALaIATests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_usa_el_primer_modelo_si_responde` | Unitaria | URL, clave y `User-Agent` propio (sin él, Groq responde 403), con el primer modelo. |
| `test_si_el_primero_esta_saturado_prueba_el_siguiente` | Unitaria | Un 429 pasa al modelo de respaldo y queda en el log. |
| `test_si_no_responde_a_tiempo_prueba_el_siguiente` | Unitaria | Igual con un tiempo agotado. |
| `test_todos_saturados_pide_volver_a_intentar` | Unitaria | Si todos responden 429, pide volver en un minuto. |
| `test_una_clave_rechazada_no_prueba_otros_modelos` | Unitaria | Un 401 no prueba otros modelos, y el estudiante recibe un mensaje claro que le dice a quién avisar. |
| `test_sin_clave_no_llama` | Unitaria | Sin `IA_API_KEY` no sale ninguna petición; el nombre de la variable va al log y no al mensaje del estudiante. |
| `test_pide_la_respuesta_con_el_esquema_del_taller` | Unitaria | Esquema estricto con los criterios del taller, niveles 1 a 4 y la lista de datos personales; semilla 42 y temperatura 0,2. |
| `test_formato_simple_para_otros_proveedores` | Unitaria | Con `json_object`, sin `reasoning_effort` ni semilla. |

### `PromptTests`

Comando: `python manage.py test reflexIA_App.tests_rubricas.PromptTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_las_instrucciones_traen_la_escala_provisoria` | Unitaria | El indicador como nivel 3, los 4 niveles de la escala provisoria y las reglas de evidencia y desarrollo, no de largo. |
| `test_la_etapa_del_taller_vale_tambien_para_el_docente` | Unitaria | La regla de la etapa incluye la justificación docente; pide cuidar la ortografía. |
| `test_la_justificacion_va_antes_del_nivel` | Unitaria | En el esquema, la justificación va antes del nivel. |
| `test_separa_las_instrucciones_de_las_respuestas_del_estudiante` | Unitaria | El texto del estudiante va aparte de las instrucciones, que piden no obedecerlo; cada criterio dice sus preguntas. |

---

## `tests_medicion.py`: comando para medir el impulso

`python manage.py medir_impulsos` ([docs/ia-impulso.md](./ia-impulso.md), sección 9). La IA se simula: ninguna prueba gasta cupo. **7 pruebas.** Tarea: GAP-07.

```bash
python manage.py test reflexIA_App.tests_medicion
```

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_los_casos_usan_las_preguntas_de_su_taller` | Unitaria | Cada caso de `casos_impulso.json` responde todas las preguntas de su taller. |
| `test_sin_confirmar_no_llama_a_la_ia` | Unitaria | Sin `--confirmar` solo informa cuántas llamadas haría. |
| `test_marca_los_criterios_que_varian` | Unitaria | Usa un solo modelo y marca el criterio que cambió entre vueltas. |
| `test_informa_un_error_sin_detener_la_medicion` | Unitaria | Un 503 se informa y la medición sigue. |
| `test_encadenar_usa_la_version_anterior_como_impulso_previo` | Unitaria | Con `--encadenar`, `t2-v2` reevalúa solo los criterios de guiding-7. |
| `test_rechaza_un_caso_desconocido` | Unitaria | Un nombre que no está en los casos da error. |
| `test_arma_la_reflexion_sin_guardarla` | Unitaria | La reflexión del caso no se guarda en la base. |

---

## `tests_datos_sensibles.py`: Detección de datos sensibles

Las funciones de `datos_sensibles.py` y `POST /api/talleres/<id>/revisar-datos/`. La IA se simula: ninguna prueba sale a internet. **28 pruebas.** Tareas: HU-05 y GAP-06 ([docs/ia-impulso.md](./ia-impulso.md), sección 6).

```bash
python manage.py test reflexIA_App.tests_datos_sensibles
```

### `HallazgosLocalesTests`

Comando: `python manage.py test reflexIA_App.tests_datos_sensibles.HallazgosLocalesTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_devuelve_el_dato_y_su_posicion` | Unitaria | El fragmento es solo el nombre, con su posición en el texto. |
| `test_un_rut_es_otro_dato` | Unitaria | RUT, correo y teléfono son del tipo `otro`. |
| `test_no_encuentra_nada_en_un_texto_anonimizado` | Unitaria | "Un estudiante de un colegio de La Serena" no se marca. |

### `ValidarDatosPersonalesTests`

Lo que se acepta de la IA. Comando: `python manage.py test reflexIA_App.tests_datos_sensibles.ValidarDatosPersonalesTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_ubica_cada_aparicion_tal_como_esta_en_el_texto` | Unitaria | Cada aparición, con las mayúsculas del texto y su posición. |
| `test_si_esta_en_otra_respuesta_la_asigna_a_esa` | Unitaria | Corrige la pregunta si la IA se equivocó. |
| `test_descarta_lo_que_no_esta_en_el_texto_o_es_demasiado_largo` | Unitaria | Lo inventado, lo vacío, lo largo y parte de una palabra no cuentan. |
| `test_permite_edades_y_cursos_aunque_la_ia_los_marque` | Unitaria | "un niño del 5b", "él tiene 10 años", "5° básico" o una oración completa se descartan; la IA recibe la regla. |
| `test_un_nombre_junto_a_un_curso_se_sigue_marcando` | Unitaria | "mikzulat del 5b" sí se marca. |
| `test_un_tipo_desconocido_queda_como_otro` | Unitaria | Solo los 4 tipos del frontend. |
| `test_sin_lista_no_hay_datos_y_otro_formato_es_invalido` | Unitaria | Sin lista no hay datos; otro formato es una respuesta inválida. |
| `test_marca_el_dato_en_todas_las_respuestas_donde_aparece` | Unitaria | Un nombre que la IA marcó en una respuesta también se marca en las otras donde aparece. |
| `test_el_mismo_dato_marcado_dos_veces_cuenta_una` | Unitaria | Si la IA repite un dato, cada aparición se cuenta una sola vez. |

### `MensajeDeHallazgosTests`

El aviso que recibe el estudiante al pedir el impulso. Comando: `python manage.py test reflexIA_App.tests_datos_sensibles.MensajeDeHallazgosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_un_aviso_por_dato_con_todas_sus_preguntas` | Unitaria | Un nombre repetido da un solo aviso, que nombra todas las preguntas donde aparece. |
| `test_muestra_tres_datos_y_cuenta_el_resto` | Unitaria | Muestra hasta 3 datos distintos y dice cuántos faltan. |

### `RevisarDatosTests`

Comando: `python manage.py test reflexIA_App.tests_datos_sensibles.RevisarDatosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_si_las_reglas_encuentran_algo_no_llama_a_la_ia` | Integración | `revision: reglas`, con la pregunta y el fragmento; la IA no se llama. |
| `test_si_las_reglas_no_encuentran_nada_revisa_la_ia` | Integración | La IA marca "mikzulat" con su posición, usando los modelos de detección. |
| `test_un_texto_limpio_no_tiene_hallazgos` | Integración | `revision: completa` sin hallazgos. |
| `test_no_vuelve_a_enviar_una_respuesta_ya_revisada` | Integración | La segunda revisión sale de la caché. |
| `test_recuerda_tambien_lo_que_encontro` | Integración | Lo encontrado también sale de la caché. |
| `test_solo_envia_las_respuestas_que_cambiaron` | Integración | Solo la respuesta cambiada va a la IA. |
| `test_no_envia_respuestas_vacias` | Integración | Las vacías no se envían; si no queda nada, no hay llamada. |
| `test_si_la_ia_no_esta_disponible_queda_la_revision_local` | Integración | `revision: solo_reglas` con el aviso, sin bloquear. |
| `test_si_la_ia_no_respondio_no_se_recuerda` | Integración | Un fallo no queda en la caché. |
| `test_no_guarda_nada` | Integración | La revisión no crea reflexiones. |
| `test_rechaza_claves_que_no_son_del_taller` | Integración | 400 que nombra la clave ajena. |
| `test_rechaza_textos_vacios_o_demasiado_largos` | Integración | 400 sin textos o con más de 15.000 caracteres. |
| `test_solo_el_estudiante_revisa` | Integración | Profesor y administrador reciben 403. |
| `test_limita_las_revisiones_seguidas` | Integración | 429 con el mensaje en español. |

---

## `tests_respuestas.py`: Respuestas de los formularios

El campo `respuestas` de `/api/reflexiones/`, con las preguntas propias de cada taller. La copia que guarda cada impulso se prueba en `tests_impulsos.py`. **12 pruebas.** Tarea: B-10.

```bash
python manage.py test reflexIA_App.tests_respuestas
```

### `GuardarRespuestasTests`

Comando: `python manage.py test reflexIA_App.tests_respuestas.GuardarRespuestasTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_se_guardan_y_se_leen` | Integración | Lo que se envía al crear se recupera igual. |
| `test_sin_respuestas_queda_un_objeto_vacio` | Integración | Por defecto es `{}`. |
| `test_modificar_otro_campo_las_conserva` | Integración | Un PATCH sin `respuestas` no las borra. |
| `test_enviar_respuestas_nuevas_reemplaza_las_anteriores` | Integración | El objeto enviado sustituye al anterior. |
| `test_guardar_no_descuenta_intentos` | Integración | Invariante de HU-03. |

### `RespuestasPermisosTests`

Comando: `python manage.py test reflexIA_App.tests_respuestas.RespuestasPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_el_profesor_las_lee` | Integración | El profesor guía las ve para revisarlas. |
| `test_otro_estudiante_no_las_ve_ni_las_cambia` | Integración | Recibe 404 y nada cambia. |

### `ValidarRespuestasTests`

Comando: `python manage.py test reflexIA_App.tests_respuestas.ValidarRespuestasTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_rechaza_una_lista` | Integración | Debe ser un objeto: responde 400. |
| `test_rechaza_valores_que_no_son_texto` | Integración | Cada respuesta es un texto. |
| `test_rechaza_demasiadas_respuestas` | Integración | Máximo 30. |
| `test_rechaza_una_clave_demasiado_larga` | Integración | Máximo 60 caracteres. |
| `test_rechaza_un_texto_demasiado_largo` | Integración | Máximo 12.000 caracteres. |

---

## `tests_calificacion.py`: Nota del cuestionario

Las funciones de `calificacion.py`: nota por aciertos con exigencia del 60 %, tope por bloque de intentos y aprobación con 8 de 10. Usan `SimpleTestCase`, sin base de datos. Los casos son los de `theoryQuizGrading.ts` del frontend, para que ambos lados califiquen igual. **9 pruebas.** Tarea: B-Q1.

```bash
python manage.py test reflexIA_App.tests_calificacion
```

### `NotaMaximaTests`

Comando: `python manage.py test reflexIA_App.tests_calificacion.NotaMaximaTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_tope_por_bloque_de_intentos` | Unitaria | 7,0 en los intentos 1 a 3, 5,0 en 4 a 6 y 4,0 en 7 a 9. |
| `test_rechaza_intentos_fuera_de_rango` | Unitaria | 0, 10, negativos, decimales y booleanos lanzan `ValueError`. |

### `NotaPorAciertosTests`

Comando: `python manage.py test reflexIA_App.tests_calificacion.NotaPorAciertosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_exigencia_del_sesenta_por_ciento` | Unitaria | 0 aciertos dan 1,0; 6 dan 4,0; 10 dan 7,0. |
| `test_igual_al_frontend_en_todos_los_puntajes` | Unitaria | De 0 a 10 aciertos, la misma nota que el frontend. |
| `test_redondea_las_mitades_hacia_arriba` | Unitaria | Redondea a un decimal con las mitades hacia arriba. |
| `test_rechaza_aciertos_fuera_de_rango` | Unitaria | Valores fuera de 0 a 10 o que no son enteros lanzan `ValueError`. |

### `CalcularNotaTests`

Comando: `python manage.py test reflexIA_App.tests_calificacion.CalcularNotaTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_la_nota_queda_limitada_por_el_tope_del_bloque` | Unitaria | Una nota alta se limita al tope del bloque. |
| `test_bajo_el_tope_se_mantiene_la_nota_por_aciertos` | Unitaria | Bajo el tope, la nota es la de los aciertos. |

### `ApruebaTests`

Comando: `python manage.py test reflexIA_App.tests_calificacion.ApruebaTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_aprueba_desde_ocho_correctas` | Unitaria | Aprueba con 8 o más correctas, no con 7. |

---

## `tests_rendir.py`: Rendir el cuestionario

`POST /api/intentos-cuestionario/rendir/`: el estudiante envía solo sus respuestas, y el servidor corrige, numera el intento, calcula la nota y guarda el resultado. **23 pruebas.** Tarea: B-Q1.

```bash
python manage.py test reflexIA_App.tests_rendir
```

### `RendirCuestionarioSerializerTests`

Lo que envía el estudiante, sin pasar por la API. Comando: `python manage.py test reflexIA_App.tests_rendir.RendirCuestionarioSerializerTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_acepta_diez_respuestas_validas` | Unitaria | 10 respuestas válidas pasan; `tiempo_agotado` es `false` por defecto. |
| `test_acepta_preguntas_sin_responder` | Unitaria | Una alternativa `null` o ausente se acepta como sin responder. |
| `test_exige_exactamente_diez_respuestas` | Unitaria | 0, 9 u 11 respuestas se rechazan. |
| `test_exige_el_campo_respuestas` | Unitaria | Sin `respuestas` se rechaza. |
| `test_rechaza_preguntas_repetidas` | Unitaria | No se puede enviar la misma pregunta dos veces. |
| `test_rechaza_pregunta_inactiva` | Unitaria | Una pregunta inactiva no se puede responder. |
| `test_rechaza_pregunta_inexistente` | Unitaria | Un id de pregunta que no existe se rechaza. |
| `test_rechaza_alternativa_de_otra_pregunta` | Unitaria | La alternativa debe ser de su pregunta. |

### `RendirCorreccionTests`

Comando: `python manage.py test reflexIA_App.tests_rendir.RendirCorreccionTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_corrige_y_guarda_el_intento` | Integración | 8 correctas: nota 5,5, aprobado, intento 1 y estado `completed` (201). |
| `test_con_siete_correctas_no_aprueba` | Integración | 7 correctas: nota 4,8 y no aprueba. |
| `test_sin_responder_cuenta_como_incorrecta` | Integración | Las preguntas sin responder son incorrectas; con tiempo agotado, estado `timed-out`. |
| `test_el_numero_de_intento_lo_calcula_el_servidor` | Integración | Con 2 intentos previos, el nuevo es el 3. |
| `test_la_nota_se_limita_por_el_bloque_del_intento` | Integración | 10 correctas en el intento 4 dan 5,0, y en el 7 dan 4,0. |
| `test_ignora_la_nota_que_envie_el_estudiante` | Integración | Si envía nota, aprobado, número o estudiante, se ignoran. |
| `test_envio_invalido_no_guarda_nada` | Integración | Un envío inválido responde 400 y no guarda un intento. |

### `RendirLimitesTests`

Comando: `python manage.py test reflexIA_App.tests_rendir.RendirLimitesTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_rechaza_si_ya_aprobo` | Integración | Tras aprobar responde 400 "Ya aprobaste la evaluación.". |
| `test_rechaza_despues_de_nueve_intentos` | Integración | Tras 9 intentos responde 400 "Usaste los 9 intentos…". |
| `test_el_noveno_intento_aun_se_puede_rendir` | Integración | Con 8 intentos previos se rinde el 9 (tope 4,0). |
| `test_los_intentos_de_otro_estudiante_no_cuentan` | Integración | El número y los límites son por estudiante. |

### `RendirPermisosTests`

Comando: `python manage.py test reflexIA_App.tests_rendir.RendirPermisosTests`

| Prueba | Tipo | Qué verifica |
|---|---|---|
| `test_profesor_y_administrador_no_pueden_rendir` | Integración | Responden 403 y no se guarda nada. |
| `test_superusuario_sin_whitelist_no_puede_rendir` | Integración | Sin whitelist no hay a nombre de quién guardar: 403. |
| `test_sin_sesion_responde_401` | Integración | Sin sesión responde 401. |
| `test_solo_acepta_post` | Integración | Un GET responde 405. |

---

## Pendientes

Pruebas que se agregan con las tareas que faltan. Al terminar cada una, su responsable agrega aquí su sección y actualiza el total y el resumen.

| Tarea | Qué deben probar | Responsable |
|---|---|---|
| B-9 | Los modelos de la estructura de talleres y de los trabajos enviados a innovaciones. | Por asignar |

---

## Cómo escribir una prueba

- **Dónde:** en el archivo del tema (`tests_permisos.py`, `tests_cuentas.py`…) o en uno nuevo `tests_<tema>.py` dentro de `reflexIA_App/`. Django encuentra solos los archivos que empiezan con `tests`.
- **Nombre en español** que diga qué se espera: `test_un_token_vencido_responde_401_con_sesion_vencida`. Una clase `…Tests` agrupa las de un mismo recurso o comportamiento.
- **Datos:** créenlos en `setUp` o en una clase base (`PermisosTestCase`, `SesionTestCase`). Cada prueba parte de una base vacía.
- **Permisos:** para probar un rol, usen un usuario de la whitelist con su cuenta y su token, como `PermisosTestCase.cliente(usuario)`. Para probar datos sin depender del rol, `cliente_superusuario()` de `tests.py`.
- **Errores:** comprueben el código de estado y el formato `{error, mensaje, campos}`. `ErroresTestCase.assertError` lo hace en una línea.
- **Varios casos parecidos:** `with self.subTest(...)` dentro de un `for`, así un caso que falla no oculta a los demás.
- **Tiempo:** no esperen. Para el vencimiento, creen el token con una fecha anterior (`VencimientoTests`); para el bloqueo, adelanten el reloj con `mock.patch('reflexIA_App.bloqueo_login.timezone.now', ...)` (`BloqueoDelLoginTests`).
- **Configuración:** `@override_settings(...)` cambia un ajuste solo durante la prueba (por ejemplo, `TOKEN_HORAS` o los orígenes de CORS).
- **Host:** el `APIClient` usa el host `testserver`, que `ALLOWED_HOSTS` acepta durante las pruebas. Fuera de ellas (por ejemplo, en `manage.py shell`) hay que pasar `HTTP_HOST='localhost'`.
