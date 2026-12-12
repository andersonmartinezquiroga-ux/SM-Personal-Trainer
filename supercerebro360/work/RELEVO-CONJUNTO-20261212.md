# SJM360-RELEVO-CONJUNTO-20261212 — comprobante único de coordinación
Fecha: 12 diciembre 2026 (Colombia).
Rama aislada: lab/sc360-relevo-conjunto-20261212.
Base exacta: WORK 056 ae76c6923e41e935011a7430d191149ebcf1ed4c; CI base 49013216029 (éxito).
Alcance: conciliación de entregas técnicas y registro de recepción de encargos en chats según la confirmación de CONTROL. No inferir actividad de chat a partir de sustituciones técnicas. Solo laboratorio, $0 COP; sin main, producción, permisos, despliegues, candidaturas ni Radar Mundial.

## Entregas conciliadas

- **Auxiliar 01 — motor / readiness:** commit 394757e66616addc2b4301cc426409cc086781f3, CI 49041966004 / job 150850265095, 23 pruebas aprobadas. Comprueba catálogo local Qwen, estados de disponibilidad, ruta HTTP autenticada y alternativa manual. El contrato devuelve explícitamente inference_verified: false: no es prueba de inferencia ni de que el Qwen esté instalado en el equipo del titular. Se integra probe_local.py, test_model_readiness.py y su ruta en work_panel.py.
- **Auxiliar 07 — IA360 y memoria voluntaria:** commit 2f17c295bdc1c0eefb162ff1514b84784db18206 y ancestros de la rama lab/sc360-ia360-voluntary-memory-20261212. Añade página de memoria voluntaria, controles por consulta, borrado explícito, validación de tipos/JSON, y rutas chat-memory / chat-forget solo cuando se habilita el modo de laboratorio. No tenía CI propia (commits [skip ci]). Se integra y se somete a regresión conjunta. SQLite de laboratorio no está cifrado en reposo; solo datos sintéticos.
- **Auxiliar 05 — WORK / Qwen con recuperación:** commit af3ac0593083e69df3b2f7c1a43100a2cf71ee81, CI 49041829396 / job 150849832397, éxito con Qwen3:4b real en loopback. La misión sintética de cuatro etapas pasó tras interrupción de un worker: salida 23, intentos [1,2,1,1], etapa recuperada [1], primer artefacto sin cambios, auditoría exactamente una vez y ninguna repetición al terminar. El archivo acceptance_multirole.py se integra con el mismo blob que el CI de origen; no se vuelve a descargar ni ejecutar Qwen para evitar duplicar una aceptación ya aprobada.
- **Auxiliar 08 — Kairós / HTTP:** commit 71687d92ab7ced63dd8bb1e239f51914f497fc75. Añade tres pruebas de cable HTTP local sobre fixture loopback: recepción/acuse correlacionados, rechazo de booleanos/string o cuerpos inválidos y reintento sin duplicar avisos. No tenía CI propia; se incorpora a la regresión conjunta. No instala ni edita MacroDroid, no contacta un endpoint real y no prueba Motorola.

## Comprobante 01–10

La columna “encargo en chat” refleja únicamente la confirmación de CONTROL aportada para este relevo. Los commits técnicos son evidencia separada, no sustituyen el acuse del chat.

| Aux. | Encargo recibido en chat | Evidencia y estado técnico | Bloqueo / siguiente gate |
|---|---|---|---|
| 01 Motor | **NO — CONTROL dice que falta entrega** | Código de readiness integrado; CI 49041966004, 23/23. Estado: PARCIAL. | CONTROL debe entregar el encargo actualizado en el chat 01. Readiness de catálogo no prueba inferencia ni instalación física. |
| 02 Cerebros/roles | **SÍ — CONTROL confirma** | Base WORK056 contiene matriz de selección; run 49002779875 aprobó 10/10 respuestas acotadas con Qwen real. Estado: PARCIAL. | No son diez modelos/agentes independientes; ampliar evaluación de calidad, desacuerdo y abstención. |
| 03 Componentes | **SÍ — CONTROL confirma** | Inventario 24/24 IDs y fichas estructuradas; CI base 49013216029. Estado: INVENTARIADO, no completado. | Aceptación individual de cada componente; no marcar 24/24 listos. |
| 04 Memoria | **SÍ — CONTROL confirma** | WORK055/056 probó SQLite sintético, recuperación tras reapertura y borrado; pruebas de memoria voluntaria IA360 integradas aquí. Estado: PARCIAL. | Revisión conjunta CI; SQLite sin cifrado en reposo, sin Supabase/RAG persistente probado ni datos reales. |
| 05 WORK autónomo | **SÍ — CONTROL confirma** | Qwen3:4b real, cuatro etapas y recuperación tras caída, CI 49041829396. Estado: ACEPTACIÓN DE LABORATORIO. | Servicio persistente y operación del equipo objetivo no probados; no producción. |
| 06 Herramientas | **SÍ — CONTROL confirma** | WORK local, documentos TXT, investigación solo sobre fuentes suministradas y herramientas acotadas; suite base CI 49013216029. Estado: PARCIAL. | MCP, navegación autónoma externa, Whisper, visión, generación de imagen/vídeo y multimedia no aceptados. |
| 07 IA 360 | **NO — CONTROL dice que falta entrega** | Página IA360 local y modo de memoria voluntaria con opt-in explícito, commit 2f17c29; se prueba en la rama conjunta. Estado: LABORATORIO. | CONTROL debe entregar el encargo actualizado en el chat 07. Sin acceso móvil remoto ni despliegue; memoria solo sintética. |
| 08 Kairós | **SÍ — CONTROL confirma** | Fixture de recepción y acuse HTTP local, commit 71687d9; pruebas añadidas a la suite conjunta. Estado: PARCIAL. | Falta validar la copia de MacroDroid, transporte autenticado real y Motorola con autorización específica. |
| 09 Interfaz móvil | **SÍ — CONTROL confirma** | Interfaz web/PWA y pruebas de voz, instalación y controles; CI base 49013216029 (56 pruebas JS). Estado: NAVEGADOR/CI. | Android físico y micrófono del titular no probados; no declarar APK ni dispositivo aceptados. |
| 10 QA/seguridad | **SÍ — CONTROL confirma** | CI base 49013216029, revisión de inventario y nuevas regresiones cruzadas en esta rama. Estado: EN VALIDACIÓN. | Esperar CI integrado; mantener gates críticos, sin promoción ni despliegue. |

## Integración de código

Base ae76c6923e41e935011a7430d191149ebcf1ed4c; se preservan ramas fuente. El work_panel.py combina el modo de memoria voluntaria de IA360 con la ruta autenticada de lectura de catálogo de Aux01. Se añade una prueba de coexistencia que exige que ambos controles funcionen en el mismo servidor y que el catálogo no se presente como inferencia. Se integra la aceptación WORK con crash-resume y las pruebas HTTP crudas de Kairós. La suite conjunta añade las pruebas de memoria y readiness sin repetir la inferencia Qwen ya aprobada.

**Resultado integrado confirmado:** commit d2091599303ad8dd931835d64d09d3870828f3f1; CI 49043063498 / job 150853837618 SUCCESS. Evidencia de logs: inventario 24/24; 18 pruebas Python de Kairós, 56 pruebas JS móvil, 166 pruebas Python de WORK/IA360/readiness/memoria/coexistencia y 4 pruebas Node IA360. Total: 244 pruebas aprobadas, 0 fallidas. El flujo no volvió a descargar ni ejecutar Qwen: reutiliza la aceptación real de recuperación del commit af3ac05 / CI 49041829396, cuya prueba de procedencia valida el mismo blob de acceptance_multirole.py. La aceptación Qwen es evidencia del entorno efímero CI, no del Motorola ni de un servicio permanente.
