# SJM360-CIERRE-20261212-07 — IA 360: interfaz, consentimiento, SQLite y recuperación

**Resultado: APROBADO en laboratorio.** No se modificó producción, `main`, permisos, despliegues, dispositivos, candidaturas ni Radar Mundial.

## Base y entregas previas revisadas (sin rehacerlas)

- WORK 056 base: `ae76c6923e41e935011a7430d191149ebcf1ed4c`.
  - Workflow de regresión: [run 49013216029](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49013216029), éxito.
  - Paridad de fuentes con la aceptación Qwen real previa `d7878852d9ea5867a1fd38735dfa79f373286ff1`.
  - Salida: inventario 24/24; regresiones Kairós/móvil 15 pruebas; suite WORK/IA360/memoria 159 pruebas; Node IA360 aprobado.
- Memoria voluntaria: `2f17c295bdc1c0eefb162ff1514b84784db18206`.
  - Revisión del diff: habilita `/api/chat-memory` y `/api/chat-forget` solo cuando la memoria de laboratorio está configurada; exige `use_memory` / `retain` booleanos por turno; rechaza campos JSON duplicados; sirve `IA360_MEMORY_PAGE`; borra los consentimientos de la interfaz después de cada consulta.
  - No se rehízo su implementación ni sus pruebas unitarias.
- HTTP local: `73142a2806790444ef3036520acf07188ceaa405`.
  - Revisión del diff: aceptación de la página real por HTTP loopback con DOM simulado y transporte Ollama determinista.
  - Usa `SpyMemory`, que lanza excepción si se intenta leer o guardar. Por diseño comprueba el recorrido stateless, no la memoria persistente desde la interfaz.
  - No se rehízo esa aceptación; se añadió una prueba de integración distinta.

## Nueva rama y commit verificado

- Rama: `lab/sc360-closure-056-ia360-memory-ui-sqlite-20261212`
- Commit probado: `10413811701213d5d3597f93b40f5743c02c3a57`
- CI: [run 49044479422 — SUCCESS](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49044479422)
- Archivos nuevos:
  - `supercerebro360/work/acceptance_ia360_memory_ui_sqlite.py`
  - `supercerebro360/work/acceptance_ia360_memory_ui_sqlite.mjs`
  - `.github/workflows/sjm-work056-ia360-memory-ui-sqlite.yml`

## Prueba reproducible

Desde `supercerebro360/work`:

```bash
python3 -m py_compile acceptance_ia360_memory_ui_sqlite.py
node --check acceptance_ia360_memory_ui_sqlite.mjs
python3 acceptance_ia360_memory_ui_sqlite.py
```

El primer comando de aceptación usa un modelo fixture determinista y verifica el contrato de almacenamiento completo. Con `qwen3:4b` ya instalado en Ollama local y `OLLAMA_HOST=127.0.0.1:11434`, `OLLAMA_NO_CLOUD=1`, se reproduce la misma cadena con:

```bash
python3 acceptance_ia360_memory_ui_sqlite.py --real-qwen
```

El modo `--real-qwen` no descarga modelos ni activa cloud: falla cerrado si el modelo no está ya instalado. En CI, el paso de preparación descargó una sola vez el runtime/modelo público y verificó los SHA-256 antes de iniciar el modo local.

## Evidencia y salidas

Ambas ejecuciones de la cadena completa pasaron en CI `49044479422`:

1. **Modelo fixture:** `status=PASS`, transporte HTTP real en `127.0.0.1`, SQLite real, proceso servidor reiniciado, una fila recuperada y luego eliminada.
2. **Qwen real:** `status=PASS`, `model_transport=real Qwen3:4b via local Ollama loopback`, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`. Qwen devolvió el marcador sintético desde la interfaz, también después de reiniciar el proceso servidor.

La salida verificó:
- Consulta sin marcar consentimiento → ruta stateless `/api/chat`, sin persistencia.
- Marcar “guardar” → un único turno escrito en SQLite.
- Marcar “usar memoria” → contexto leído solo en ese turno.
- Los dos checkboxes y la clave de sesión se limpian después de cada consulta.
- Otro ID de conversación no recupera el marcador.
- Otra clave de propietario no recupera el marcador.
- Directorio privado `0700`; archivo SQLite `0600`; la clave de propietario no aparece en el archivo.
- Al terminar el primer proceso servidor y arrancar otro con la misma base SQLite, la interfaz recupera el turno guardado.
- Borrado iniciado y confirmado desde la interfaz elimina la fila; la consulta posterior no recibe el marcador.
- Todas las peticiones del panel son same-origin a `127.0.0.1`; el contador de llamadas externas de inferencia es cero.

ID de conversación sintético de la corrida: `0123456789ab4cde8fab0123456789ab`.

## Qué es real y qué es simulado

| Capa | Evidencia |
|---|---|
| Código de interfaz | HTML y JavaScript reales de `IA360_MEMORY_PAGE`, servidos por `work_panel`. |
| DOM | Simulado con Node VM; no es una prueba visual de navegador físico. |
| HTTP | Servidor real autenticado en loopback; peticiones HTTP reales. |
| Persistencia | SQLite real de `PrivateChatMemory`, no un diccionario/fake. |
| Reinicio | Proceso servidor hijo terminado y vuelto a iniciar; la misma base SQLite se reabre. |
| Fixture | Modelo determinista; no se presenta como Qwen. |
| Qwen | Qwen3:4b real, inferencia por Ollama local; cloud desactivado; solo prompts sintéticos. |

El runtime y el modelo se descargaron desde Ollama para el runner público de CI. Eso es tráfico de descarga de artefactos, no salida de conversaciones: `probe_local.request` llama exclusivamente a `http://127.0.0.1:11434`; `OLLAMA_NO_CLOUD=1`; no se enviaron preguntas ni memoria a un servicio externo. No se utilizó un proveedor de inferencia de pago ni hubo costo personal COP.

## Bloqueos y límites restantes

- La capa de DOM está simulada; falta una aceptación visual en un navegador gráfico real. No se probó ningún dispositivo, conforme al alcance de este encargo.
- El almacenamiento es SQLite local sin cifrado en reposo. Los permisos POSIX y el namespace HMAC separan propietarios en esta prueba, pero **no** equivalen a cifrado ni a un sistema de gestión de claves de producción.
- La memoria sigue siendo opt-in de laboratorio, con contenido sintético. No está autorizada para guardar datos personales ni para compartirse con un servidor externo.
- No se conectó esta base local con Supabase, producción ni una memoria persistente compartida de Súpercerebro. Tampoco se hizo despliegue.

**Conclusión:** el paso pendiente solicitado —consentimiento por turno desde la interfaz, aislamiento y recuperación tras reinicio con almacenamiento real— quedó demostrado en laboratorio, tanto con fixture como con Qwen3:4b real en loopback. El bloqueo restante es convertir este prototipo local no cifrado en una solución de producción, fuera del alcance autorizado.
