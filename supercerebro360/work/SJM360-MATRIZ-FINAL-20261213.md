# SJM360 — Matriz final de aceptación de laboratorio
**Corte:** 13 de diciembre de 2026 (Colombia)  
**Base de inventario:** WORK 050, supercerebro360/work/RELEVO-050.md  
**Base integrada:** WORK 057, commit c5d7c09462f13aa4109e8ff05c47a3945bf27f15, CI 49046421606  
**Rama de consolidación:** lab/sc360-final-acceptance-matrix-20261213-final  
**Rama de ejecución de la integración:** lab/sc360-final-acceptance-matrix-20261213-acceptance  
**Commit de código probado:** 37750f13c4567478121342fc47ad7b9ea59909eb  
**Alcance:** aceptación de laboratorio; no es aprobación de producción.

## 1. Veredicto ejecutivo

**VEREDICTO: ACEPTACIÓN PARCIAL DE LABORATORIO. NO APROBADO PARA PRODUCCIÓN.**

- WORK 057: **258/258 pruebas aprobadas** en el commit c5d7c09462f13aa4109e8ff05c47a3945bf27f15. Ese conteo pertenece a ese HEAD y no se repitió en la rama de SQLCipher.
- Qwen real: **10/10 prompts de perfil** en 49002779875; el log registra una respuesta aprobada para cada rol, con Qwen3:4B en un runner temporal. No son diez ejecutores ni una matriz completa de selección/divergencia/abstención.
- WORK: misión sintética de cuatro etapas, cuatro artefactos con SHA-256 y recuperación; WORK 057 registra WORK01_PARALLEL_RESULT con cuatro trabajos completados (roles 01, 02, 04 y 06). El carácter simultáneo también consta en la referencia 86bb4dc reproducida por Control; sigue siendo una prueba sintética.
- Memoria: UI IA 360 sobre SQLite real y recuperación tras reinicio en 49044479422; gateway SQLCipher por HTTP directo en 49066480529; integración de la UI JavaScript real con SQLCipher, reinicio, aislamiento por hilo y borrado, aprobada en **49074918955**.
- La nueva comprobación de integración que faltaba es **la UI JavaScript real de IA 360 conectada al adaptador SQLCipher**. Se añadió como prueba aislada en la rama de ejecución, sin repetir WORK 057, Qwen ni las pruebas SQLCipher ya aprobadas. **CI 49074918955**, commit 37750f13c4567478121342fc47ad7b9ea59909eb, job 150956591240: PASS.
- Inventario actualizado con C11, C14, C15, C16, C17 y C19 parciales: **24/24 componentes inventariados: 23 PARCIALES, 1 PROTOTIPO PROBADO (C07), 0 NO IMPLEMENTADOS; 0/24 completamente aceptados para producción**.

## 2. Evidencia consolidada y límites

| Fuente exacta | Resultado utilizable | Lo que NO demuestra |
|---|---|---|
| WORK 057, CI 49046421606, commit c5d7c09462f13aa4109e8ff05c47a3945bf27f15, job 150864816223 | 258/258 regresiones; validador C01–C24; 18 pruebas Kairós; 68 pruebas JS de accesibilidad/voz/móvil; 168 pruebas Python WORK; 4 pruebas JS IA 360. | No vuelve a ejecutar Qwen real; no es prueba física ni servicio permanente. |
| Qwen perfiles, CI 49002779875, commit 279bd15a98043c49952e21c7a968f91e21bb36cb, job 150723205642 | Diez respuestas sintéticas verificadas en Qwen3:4B: director, investigador, ingeniero, empresarial, financiero, creativo, comercial, operativo, comunicador y auditor. | No diez modelos, diez procesos, diez workers ni diez agentes independientes. |
| Qwen estabilidad, CI 49045777205, commit 102a33196e8c8ed159761f0c62e6dd01a7bee88a, job 150862719133 | Tres sesiones reales, interrupción del proceso Ollama, diagnóstico sin fallback y recuperación del mismo digest Qwen3:4B. | Runner temporal; no PC del titular, Motorola ni servicio permanente. |
| Misión WORK + Qwen, CI 49044748622, commit f50ce787276f106069ff7a4929430e51f91def49, job 150859291665 | Misión sintética conjunta aprobada, crash-resume, artefacto íntegro y auditoría sin repetición. | No certifica ejecución permanente ni efectos externos exactamente una vez. |
| IA 360 UI + SQLite, CI 49044479422, commit 10413811701213d5d3597f93b40f5743c02c3a57, job 150858426992 | JavaScript real de la página, HTTP loopback autenticado, SQLite real, reinicio y borrado; fixture y Qwen real separados. | La base de esa prueba era SQLite sin cifrar; DOM simulado, no navegador físico. |
| SQLCipher gateway HTTP, CI 49066480529, commit 129ec91fa18a0d1710e8964d51cfadac16686e6b | Gateway work_panel.make_server, rutas HTTP reales, persistencia tras reinicio, aislamiento de conversaciones, clave errónea/ausente rechazada y sin fallback a SQLite claro. | Prueba de rutas HTTP directas; no ejercitaba el JavaScript real de la UI. |
| UI IA 360 + SQLCipher, CI 49074918955, commit 37750f13c4567478121342fc47ad7b9ea59909eb, job 150956591240 | PASS: JavaScript real de IA360_MEMORY_PAGE → HTTP autenticado loopback → SQLCipher; reinicio del proceso, aislamiento de dos IDs de conversación, consentimiento por turno y borrado confirmado desde UI. | DOM Node VM simulado; transporte de modelo sintético; no Qwen, navegador físico, Motorola ni producción. |
| 7cca284 — HTTP con copia cifrada; 86bb4dc — cuatro trabajos WORK simultáneos | Referencias y reproducción sintética por Control, según el registro aportado por Samuel. | Los prefijos no se resolvieron a SHA completo en el historial consultado; no se elevan a evidencia de producción ni se atribuye una prueba física. |

### Desglose de WORK 057

- 18 pruebas: inventario y regresión Kairós.
- 68 pruebas: chat, sesión, accesibilidad, dictado, lectura local e instalación PWA.
- 168 pruebas: WORK, herramientas, misiones, recuperación, panel y memoria.
- 4 pruebas: páginas locales e interfaz de memoria IA 360. El total 258 pertenece al commit WORK 057; no se repitió en la rama final.

**Total: 258.** El job WORK también registró WORK01_ACCEPTANCE_RESULT con cuatro pasos verificados, etapa recuperada y hashes de cuatro artefactos; WORK01_PARALLEL_RESULT registró cuatro trabajos completados (roles 01, 02, 04 y 06). Son resultados sintéticos de aceptación.

**Distribución del inventario:** 23 PARCIALES, 1 PROTOTIPO PROBADO (C07), 0 NO IMPLEMENTADOS; 0/24 completos para producción.

**Distinción de recepción:** RELEVO-057.md conserva 8/10 recibos de chat recibidos por Control; 01 y 07 seguían sin recibirse. Eso no contradice el 10/10 de respuestas del ensayo Qwen: son criterios diferentes.

## 3. Diez encargos / puertas de aceptación (01–10)

| Puerta | Veredicto | Fuente exacta | Dependencia/bloqueo restante |
|---|---|---|---|
| 01 Motor real | **PARCIAL** — Qwen3:4B real completó sesiones y recuperación en runner temporal; la misión WORK conjunta también se aceptó en runner. | CI 49045777205; CI 49044748622; CI 49002779875; RELEVO-057.md. | Ejecución y reinicio en el equipo objetivo; recursos medidos; continuidad real. |
| 02 Diez perfiles | **PARCIAL** — 10/10 respuestas de prompts de rol, pero no se demuestra toda la selección, divergencia y abstención exigida; son perspectivas sobre un motor compartido. | CI 49002779875; core.py, collective.py; RELEVO-057.md. | Recepción Control 8/10; roles 01 y 07 sin recibo; no hay diez ejecutores. |
| 03 Inventario | **PASS documental 24/24**. IDs, dependencias, estados, responsables, evidencias, criterios y planes validados. | RELEVO-050.md; validate_component_inventory_050.py; CI 49046421606. | La validación documental no implementa ni acepta los 24 componentes. |
| 04 Memoria | **PARCIAL** — PASS del slice UI/SQLCipher: consentimiento, aislamiento entre dos IDs de conversación, reinicio y borrado. | CI 49044479422; CI 49066480529; CI 49074918955. | No se probó expiración ni aislamiento dueño/aplicación Supabase; faltan almacén persistente de claves y migración. |
| 05 WORK | **PARCIAL** — misión sintética con cuatro etapas, hashes, recuperación y cuatro trabajos reportados completados. | CI 49044748622; job WORK 057 150864816223; WORK01_ACCEPTANCE_RESULT y WORK01_PARALLEL_RESULT; referencia 86bb4dc según Control. | No demuestra servicio permanente, cuatro ejecutores autónomos, herramientas OS/navegador ni efectos externos exactamente una vez. |
| 06 Herramientas | **PARCIAL**: herramientas locales acotadas y rechazos negativos probados. | work_tools.py, test_work_tools.py, test_specialists.py; CI 49046421606. | MCP/JSON-RPC de lectura en loopback probado (CI 49202234537 y 49202432478); falta interoperabilidad con SDK y Operativo real, herramientas externas y auditoría integral. |
| 07 IA 360 | **PARCIAL** — PASS de integración del slice UI→HTTP→SQLCipher con fixture sintético. | CI 49044479422; CI 49066480529; CI 49074918955; CI 49190237476, job 151323401211, commit f6f109677596235a121c5c426718fcc0e80d0c89: PASS Chromium headless real → HTTP loopback → SQLCipher, dos recargas, consentimiento y clave de sesión limpios, contexto solo con permiso, una fila, ningún fallback plano, cero solicitudes externas, fixture sintético sin Qwen ni dispositivo físico.; CI 49191103556 / job 151326221261, commit 8b3660a9f594e213f7e654b24224c72303721ac1: PASS contrato SC40 sobre núcleo integrado; catálogo sintético vacío, HTTP real 503 model_not_installed, UI JavaScript real con DOM simulado, respuesta vacía, cero inferencias o acceso a memoria. | No acepta por sí solo identidad/token completo, Qwen en el equipo objetivo, Supabase ni gestión real de claves. |
| 08 Kairós | **PARCIAL** — PASS de regresión loopback (18 pruebas), no de acuse real tras control del titular. | CI 49046421606; test_kairos_receipt_lab, test_kairos_receipt_loopback, test_kairos_macro_response_fixture, test_kairos_raw_wire_acceptance. | Sin macro real, Motorola ni servicio persistente. |
| 09 Móvil | **PARCIAL**: pruebas JS de voz y accesibilidad aprobadas. | CI 49046421606; mobile-voice.mjs; test-mobile-voice.mjs; RELEVO-057.md. | El job Android/ADB falló; no hay aceptación física Motorola ni APK instalado y verificado. |
| 10 QA | **PASS de regresión 258/258; aceptación global PARCIAL**. | CI 49046421606; workflow sjm-work057-closure.yml; esta matriz. | No se cierran las puertas de dispositivo, servicio permanente, Supabase ni componentes no implementados. |

## 4. Matriz obligatoria C01–C24

Los criterios de aceptación de cada fila reproducen el texto de “Evidencia requerida para aceptar” en SC360-CLOSURE-MATRIX-A03-A10.md y se cotejan con RELEVO-050.md. Los estados base se conservan salvo C11, actualizado a PARCIAL por evidencia nueva. La evidencia nueva mejora slices concretos, pero no convierte un componente parcial en completo.

| ID / componente | Criterio obligatorio de aceptación | Veredicto | Fuente exacta y evidencia | Dependencias / bloqueo |
|---|---|---|---|---|
| **C01 GPT-OSS 120B** | respuesta real identificada como GPT-OSS 120B en proveedor permitido, conjunto congelado de prompts con resultado esperado, registro de latencia/errores sin secretos y evidencia de costo cero antes de habilitarlo. | **PARCIAL** | RELEVO-050.md §C01; supercerebro360/providers.py; supercerebro360/test_providers.py (transporte simulado). | C03, C04, C22, C23; proveedor/modelo y costo real sin verificar. |
| **C02 GPT-OSS 20B** | inferencia real del modelo 20B, identificación verificable del proveedor/modelo, pruebas de español y abstención, límites de salida y evidencia de costo cero. | **PARCIAL** | RELEVO-050.md §C02; providers.py; test_providers.py. | C03, C04, C22, C23; falta llamada real verificable. |
| **C03 Groq** | llamada real autorizada solo tras confirmar por fuente oficial el plan gratuito aplicable, cuota restante y costo cero; probar fallo 429/fallback, límite de cuota y ausencia de secretos en registros. | **PARCIAL** | RELEVO-050.md §C03; adaptador Groq en providers.py; test_providers.py con transporte simulado. | C22, C23, C24; plan/cuenta/costo no auditados. |
| **C04 Cloudflare** | prueba real con modelo soportado, cuota y límites gratuitos confirmados, costo cero, errores/fallback controlados y ningún secreto expuesto. | **PARCIAL** | RELEVO-050.md §C04; adaptador Cloudflare en providers.py; test_providers.py con transporte simulado. | C22, C23, C24; llamada y facturación no verificadas. |
| **C05 Qwen local** | inferencia en el equipo objetivo autorizado, con modelo/versión y recursos medidos, batería congelada de preguntas/respuestas y abstenciones, cero llamadas externas no consentidas y repetición tras reinicio. | **PARCIAL** | RELEVO-050.md §C05; acceptance_qwen_session_stability.py; CI 49045777205 (3 sesiones reales y recuperación); CI 49002779875 (10 prompts de rol). | C22, C23; Qwen real solo probado en runner temporal, no en Motorola/PC del titular. |
| **C06 Especialistas** | catálogo único versionado, descripción de cada rol, herramientas permitidas, entradas/salidas y límites; pruebas de asignación correcta y rechazo de herramientas fuera del rol. | **PARCIAL** | RELEVO-050.md §C06; core.py, collective.py, work/specialists.py; CI 49002779875. | C05; diez perfiles no equivalen a diez motores o workers independientes. |
| **C07 Router** | matriz de prompts para los diez roles y combinaciones; ruta esperada en todos los casos; seguimiento hereda rol solo cuando corresponde; historial malformado rechazado; ningún permiso externo añadido. | **PROTOTIPO PROBADO** | RELEVO-050.md §C07; chat-role-context.mjs, test-chat-role-context.mjs; WORK 045 CI 48853889784 (31/31), WORK 049 CI 48874108072 (44/44), WORK 057 CI 49046421606. | C05, C06; ampliar casos ambiguos/empates y separar routing de calidad del modelo. |
| **C08 Memoria Supabase** | persistencia Supabase demostrada después de reinicio, aislamiento entre propietario y aplicación, políticas de acceso revisadas, exportación/restauración, retención y borrado probados con datos sintéticos; cifrado o protección documentada para respaldos. | **PARCIAL** | RELEVO-050.md §C08; private_chat_memory.py; acceptance_ia360_memory_ui_sqlite.py; SQLCipher HTTP CI 49066480529; UI→SQLCipher CI 49074918955. | C22; Supabase no conectado a memoria conversacional; clave permanente, expiración y migración pendientes. |
| **C09 RAG** | ingesta con metadatos, fragmentos reproducibles, citas fuente/fragmento, recuperación pertinente y abstención cuando no hay evidencia; documentos tratados como datos, nunca como instrucciones. | **PARCIAL — integración local reportada por CONTROL; pendiente verificación independiente del objeto exacto.** | RELEVO-050.md §C09; retrieval.py; test_retrieval.py; service.py; relevo SJM360-20261213-1903-COORD: candidato local `lab/sc360-c09-bounded-ui-20261213`, `d7c2d53656806800ae0656ed7a890320f2ab9570`, nueve pruebas reportadas (consulta documental y SQLCipher en el mismo servidor HTTP, aislamiento de dos conversaciones, reinicio y ningún contenido documental al modelo). Modelo sintético; objeto no publicado, no se adjudica CI ni se suma al conteo comprobado. | C08, C10; recuperación léxica local, falta inspeccionar el objeto exacto, aceptación integral de esta revisión con Qwen real y ampliar corpus/pruebas de inyección documental. |
| **C10 Búsqueda semántica** | embeddings identificados y reproducibles, evaluación de al menos 30 consultas etiquetadas, recall@3 mínimo 0,85, latencia medida y separación por propietario/app. | **PARCIAL** | RELEVO-050.md §C10; retrieval.py; test_retrieval.py. | C08; similitud léxica por contadores, sin embeddings/índice vectorial verificado. |
| **C11 MCP** | al menos un servidor MCP de solo lectura en entorno aislado, esquema validado, lista permitida de herramientas, autenticación segura, registros sin secretos y rechazo de llamadas no autorizadas. | **PARCIAL** | integral_lab.py, operativo_status_client.py; CI 49202234537 (cliente independiente, aislamiento y rechazo); CI 49202432478 (estado durante recuperación). | C12, C22; contrato JSON-RPC acotado, falta interoperabilidad SDK MCP y Operativo real, auditoría integral. |
| **C12 APIs** | contrato versionado, autenticación por aplicación, límites de cuerpo/tiempo, 401/403/413 y fallos controlados, pruebas de aislamiento, documentación y sin exposición pública accidental. | **PARCIAL** | RELEVO-050.md §C12; gateway.py, test_gateway.py, work_panel.py, test_work_panel.py; SQLCipher HTTP CI 49066480529 y UI→SQLCipher CI 49074918955. | C07, C22, C23; sigue siendo loopback, no API multiusuario/pública. |
| **C13 Voz** | micrófono nunca inicia sin acción/consentimiento, transcripción revisable antes de enviar, botón detener efectivo, voz local identificada y pruebas físicas en equipo objetivo. | **PARCIAL** | RELEVO-050.md §C13; mobile-voice.mjs; test-mobile-voice.mjs; CI 49046421606. | C05, C22; falta prueba física Motorola y verificación del proveedor de dictado web. |
| **C14 Whisper** | modelo/versión Whisper identificado, inferencia local o proveedor gratuito validado, WER medido en corpus español consentido, audio no retenido y comportamiento sin red documentado. | **PARCIAL** | whisper_local.py; CI 49202718763, job 151363780459: modelo Whisper tiny multilingüe real, tres clips sintéticos, WER 44,44%, inferencia sin red, consentimiento y rechazo de audio/pesos inválidos. | C05, C13; precisión insuficiente para uso profesional, corpus humano consentido, integración IA360 y micrófono físico pendientes. |
| **C15 Visión** | entrada de imagen consentida, modelo y ejecución identificados, conjunto de evaluación, resultados verificables, límites de tamaño/tipo y tratamiento privado de imágenes. | **PARCIAL** | vision_local.py; CI 49203479443, job 151366193788, clasificación CPU real 2/2 top-3 y restricciones de entrada. | C05, C12, C22; falta evaluación amplia, análisis visual general e integración IA360/cámara. |
| **C16 Generación de imágenes** | modelo/proveedor y licencia identificados, generación reproducible, coste cero verificado, filtros de entrada/salida y archivos finales con tipo, tamaño y hash. | **PARCIAL** | image_local.py; CI 49204080065, job 151368121754: PNG real reproducible sin red y validación de solicitudes. | C05, C12, C23; plantillas limitadas, revisión visual e integración IA360 pendientes. |
| **C17 Vídeo y multimedia** | flujo de importación/procesamiento/exportación, formatos y códecs declarados, sincronía audio/vídeo, límites de recursos, calidad medida y coste cero. | **PARCIAL** | video_local.py; CI 49204431164, MP4 H.264/AAC real, decodificado, 2 s de audio y vídeo. | C13, C15, C16, C23; edición avanzada, calidad perceptual e integración pendientes. |
| **C18 Automatización** | flujo recibir→planificar→aprobar→ejecutar→verificar→entregar→registrar en una misión multi-etapa; cada entregable con hash; rechazar herramientas no autorizadas; reiniciar desde último paso confirmado sin duplicar. | **PARCIAL** | RELEVO-050.md §C18; work01.py, mission_planner.py, missions.py, mission_service.py, execution_lock.py; CI 49044748622; WORK 057 CI 49046421606 con WORK01_ACCEPTANCE_RESULT y WORK01_PARALLEL_RESULT; referencia 86bb4dc según Control. | C06, C07, C12, C21, C22, C23; aceptación sintética; no servicio permanente ni efectos externos exactamente una vez. |
| **C19 Aprendizaje supervisado** | dataset autorizado y versionado, particiones train/validation/test sin fuga, entrenamiento reproducible, métrica base y mejora cuantificada, control de privacidad y rollback del modelo. | **PARCIAL** | supervised_local.py; CI 49204571540, entrenamiento reproducible en corpus sintético, evaluación separada y rollback. | C08, C23; corpus real autorizado, generalización y aprendizaje integrado pendientes. |
| **C20 Validación cruzada** | al menos una comprobación independiente del generador (oráculo determinista, fuente primaria o segundo motor realmente independiente), discrepancias registradas y abstención cuando no se resuelvan. | **PARCIAL — PASS de laboratorio con snapshot oficial fijado; CI offline, no validación de fuente en vivo.** | `collective.py::DeterministicFactOracle.verify_primary_snapshot`; snapshot RFC 9110 §15.5.5, URL oficial, versión junio 2022, SHA-256 `62070bbe20286e52443fa3c61fc2a1d7364be37ab415ce3f43d04013d7e9f1ee`; CI `49083287246`, job `150982919542`, código probado en commit `dd54ec0c5ffee28b221662215b0bbd6621df5090`: 21/21 pruebas, offline. | C06, C09, C10, C22 siguen como dependencias; CI valida hash y metadatos de la copia fija, no vuelve a consultar el RFC. Alcance limitado al campo JSON `http_status_404_phrase`, no prosa arbitraria. |
| **C21 Recuperación** | tras caída real, recuperar el último checkpoint confirmado, no repetir etapas completadas, detectar artefactos alterados y demostrar idempotencia con IDs antes/después y cronología. | **PARCIAL** | RELEVO-050.md §C21; test_continuity.py, test_missions.py; CI 49045777205, CI 49044479422, SQLCipher HTTP CI 49066480529 y UI→SQLCipher CI 49074918955. | C08, C22; hay slices de recuperación, falta matriz completa de corrupción/efectos externos. |
| **C22 Seguridad** | threat model, revisión de dependencias, pruebas de autenticación/autorización, aislamiento de propietario, prompt injection, SSRF, traversal, límites y secretos; cero rutas de escritura no autorizadas. | **PARCIAL** | RELEVO-050.md §C22; gateway.py, test_gateway.py, work_panel.py, test_work_panel.py; SQLCipher HTTP CI 49066480529 y UI→SQLCipher CI 49074918955. | Transversal; falta auditoría integral, TLS/multiusuario y gestión persistente de claves. |
| **C23 Gestión de recursos** | métricas por tarea/proveedor/modelo, cuotas atómicas, límites de memoria/tiempo, alarmas y bloqueo antes de superar el presupuesto; datos de medición reproducibles. | **PARCIAL — PASS cuota atómica concurrente en laboratorio** | RELEVO-050.md §C23; providers.py, service.py, test_providers.py, test_service.py; cuatro jobs WORK sintéticos; CI `49182933500` job `151299870012`, código `3891c03b1f303b9f48ad4a24b126373bfb6afad8`: 10/10 tests, incluidos 3 nuevos; 12 reservas simultáneas, 3 permitidas y 9 bloqueadas, persistencia, límites inválidos rechazados, cuota compartida incluso tras fallo sintético, cero llamadas reales. | C22; no telemetría completa CPU/RAM/latencia/tokens/costo. |
| **C24 Control de costo cero** | solo proveedores gratuitos verificados, sin tarjeta/compra obligatoria, límites y cuotas vigentes, bloqueo de cualquier ruta paga y evidencia de consumo/factura en cero; fallo cerrado ante incertidumbre. | **PARCIAL** | RELEVO-050.md §C24; core.py, providers.py, test_core.py, test_service.py; presupuesto maestro 0 COP/0 USD. | C22, C23; falta auditoría de facturación/cuenta y verificación oficial de todos los proveedores. |

## 5. Bloqueos concretos que siguen abiertos

1. **Qwen en equipo del titular:** los ensayos reales se hicieron en runners temporales. No se declara Qwen persistente en el PC/Motorola.
2. **Recepción de roles:** Control conserva 8/10 recibos; roles 01 y 07 no aparecen como recibidos en RELEVO-057.md. El 10/10 de Qwen es solo la prueba de respuestas.
3. **Memoria Supabase y ciclo de claves:** la prueba SQLCipher de laboratorio no es Supabase ni un almacén permanente. La base SQLite original queda intacta; no se migra.
4. **Rotación de claves:** responsabilidad de **Operaciones 40**; esta matriz no la duplica ni la reasigna.
5. **Kairós real:** faltan macro/teléfono y acuse físico. Solo se acepta la regresión loopback.
6. **Móvil:** el job Android/ADB de RELEVO-057.md falló; no se afirma instalación APK ni prueba Motorola.
7. **Permanencia:** no se ha demostrado montaje real de systemd, proceso permanente ni continuidad del servicio.
8. **Componentes opcionales:** C17 y C19 ahora tienen implementaciones parciales verificadas; no se ocultan ni se declaran aprobados.
9. **Proveedores/costo:** Groq, Cloudflare y GPT-OSS no tienen aquí prueba real de uso gratuito y facturación cero.
10. **Validación independiente:** C20 ya contrasta un campo de RFC 9110 §15.5.5 con snapshot oficial fijado y prueba offline; sigue parcial hasta generalizar procedencia verificable a más fuentes/campos y separar autenticidad viva de integridad offline.

## 6. Reglas de cierre y límites de esta matriz

- La rotación de claves corresponde a Operaciones 40.
- La integración UI→SQLCipher CI 49074918955 es una prueba sintética en loopback: JavaScript real de la página, DOM Node VM simulado y almacenamiento SQLCipher real. Comprueba guardar voluntariamente, recuperar tras reiniciar el proceso, aislamiento por ID y borrado confirmado. No ejecuta Qwen.
- No se migró ni modificó la base SQLite original.
- No se afirma montaje systemd, Motorola físico, APK instalado ni servicio permanente.
- No se tocó main, producción, despliegues, permisos, Radar Mundial ni candidaturas.
- Sin gastos ni servicios pagos; presupuesto autorizado de esta consolidación: **0 COP**.

**Conclusión:** la versión de laboratorio ya tiene regresión amplia y varios slices de aceptación real de motor, WORK, HTTP y memoria cifrada. La aceptación integral continúa **PARCIAL** hasta resolver las dependencias anteriores. Ningún porcentaje global debe confundirse con 24/24 componentes completos.

CRISTO REINA. AMÉN.


### Relevo SJM360-20261213-1903-COORD
- C09: evidencia parcial reportada por CONTROL, no reproducida aquí; no se reconstruye el objeto local no publicado ni se atribuye a un run anterior. C08 y puerta 07 conservan estado parcial; el candidato integra memoria cifrada según el relevo, no sustituye la verificación de SQLCipher previa.
- C23: se selecciona una comprobación independiente de límites concurrentes sobre Quota existente (sin repetir C09 ni Qwen). No se encontró entrega pública de este criterio en las ramas consultadas. No se conoce el estado de todos los trabajos locales de OPERATIVO. Resultado CI 49182933500: SUCCESS, 10/10 (3 nuevos); no equivale a telemetría completa ni auditoría de facturación.


### Cierre de hoy — integración navegador y memoria cifrada
CI 49190237476, job 151323401211, commit f6f109677596235a121c5c426718fcc0e80d0c89: PASS Chromium headless real → HTTP loopback → SQLCipher, dos recargas, consentimiento y clave de sesión limpios, contexto solo con permiso, una fila, ningún fallback plano, cero solicitudes externas, fixture sintético sin Qwen ni dispositivo físico.
Evidencia previa auxiliar 09: CI 49182847865, Chromium y SQLite sin cifrar; no confundir con el nuevo ensayo cifrado. Mantener C08, C09, puertas 07 y 09 parciales; falta aceptación integral Qwen, Supabase, equipo físico y demás criterios. Candidato Android 6542b6a08564754297ecd5cdf367177c05cad469 contiene correcciones y pruebas de detección de instalación, sin run publicado comprobado en esta consulta.


### SJM360-CIERRE-2016-COORD — integración controlada
CI 49191103556 / job 151326221261, commit 8b3660a9f594e213f7e654b24224c72303721ac1: PASS contrato SC40 sobre núcleo integrado; catálogo sintético vacío, HTTP real 503 model_not_installed, UI JavaScript real con DOM simulado, respuesta vacía, cero inferencias o acceso a memoria.
Se importaron dos conductores de la entrega aprobada SC40 (`13c196069d034d6739ca87de0435cdc522841f8f`, CI 49146608648) sin sustituir local_chat.py ni work_panel.py de la base. Comparación de árboles Git registrada en RELEVO-CIERRE-2016-COORD.md: los 179 blobs no .md del ensayo Chromium/SQLCipher y los 177 de C23 coinciden con 88990fc. WORK057 tiene cinco divergencias de código; sus 258 pruebas no se atribuyen al HEAD actual. C20: el blob de collective.py actualizado (solo comentario respecto dd54ec0) también pasó CI 49083389946 (21/21). C09 extractivo CI 49179501014, 21/21, conserva el límite de prueba aislada; d7c2d536 no publicado. Android 6542b6a sin run verificado, no integrado. Aceptación global PARCIAL; Qwen real y continuidad asignados a WORK; faltan entregas verificables de OPERATIVO. Sin repetir Chromium/SQLCipher, sin inferencia real, $0 COP adicional.


## Actualización WORK 062 — consolidación y evidencia nueva

Candidato integrado d1add2a1971b4e050fa38c12282b56dfda348be1. CI 49202432478, job 151362864411, SUCCESS. Se comprobaron blobs originales de WORK 058–059 y una prueba nueva cruzada: caída del coordinador, transición observada por el cliente de estado independiente, documento preservado, intento recuperado y cero trabajos duplicados. No se atribuyen a este HEAD las pruebas históricas no ejecutadas aquí.

| Entrega | Evidencia verificada | Alcance pendiente |
|---|---|---|
| Qwen exacto | CI 49191811318, tres sesiones y recuperación del mismo digest | Equipo objetivo y permanencia |
| WORK058 | CI 49193567069, Chromium 360x800, HTTP, SQLCipher y Qwen real con recuperación | No dispositivo físico |
| WORK059 | CI 49198768295, SIGKILL, nuevo coordinador y cinco registros preservados | No reinicio físico ni efectos externos |
| WORK060 | CI 49200495652, Qwen real, memoria cifrada y documento de 332 bytes verificado; ver RELEVO-060-JOINT.md | Conductor explícito entre modelo y WORK, no autonomía integral |
| WORK061 | CI 49202234537, cinco procesos cliente, dos aplicaciones, rechazo de dos tokens cruzados y estado vivo | Contrato JSON-RPC limitado, no SDK MCP ni 40 auxiliares |
| WORK062 | CI 49202432478, integración del coordinador y cliente de estado con preservación documental | No servicio permanente ni producción |

C05, C08, C11, C12, C18, C21 y C22: evidencia nueva parcial, sin cierre de producción. Inventario: 23 parciales, 1 prototipo probado, 0 sin implementación verificable; 0/24 con todos los criterios de producción acreditados. No es porcentaje de desarrollo. C09 local, claves de Operaciones y Android físico siguen pendientes de integración/entrega verificable. Mantener $0 COP, sin cambios a producción ni Radar.


## WORK063 — voz local
CI 49202718763, job 151363780459, candidato 245d360da0fd3c02c5ec766fcfb166c34d0eddb8: SUCCESS. Tres frases sintéticas españolas, 18 palabras, 8 errores, WER 44,44%. Dos frases exactas, tercera con errores significativos. Umbral exploratorio <=50%, no aptitud profesional. Inferencia Whisper tiny multilingüe sin red; consentimiento denegado, audio inválido y pesos incorrectos rechazados. C14 pasa de no implementado a parcial. Falta precisión, corpus humano consentido e integración con IA360 y Motorola. Sin cambios a producción.


## WORK064 — visión local
CI 49203479443, job 151366193788, candidato 8f098eed0b17276271d5ab9925e61fc7094da00a: SUCCESS. ResNet18 ImageNet1K V1 real, CPU sin red, 2/2 imágenes públicas con categoría esperada entre las tres principales; latencias 0,040 y 0,035 s; rechazo de falta de consentimiento, archivo inválido, exceso de píxeles y pesos incorrectos; repetibilidad comprobada. C15 pasa a PARCIAL: clasificación de objetos limitada; no implica análisis visual general, pose, diagnóstico ni integración de cámara/IA360. C16, C17, C19 todavía sin implementación verificable. No se acredita cierre de producción. Sin servicios pagos.


## WORK065 — generación de imágenes
CI 49204080065, job 151368121754, candidato 54a8d8d7396a7795bf9ecedaaa516a348d79cee8: SUCCESS. Tiny-SD revisión eb96475fb310d86c982b40a56952cbb7d3e77800, PNG 256x256, 80135 bytes, SHA256 2a20226bfeeb1f2f6267947673e7c537c6e5c3c381a8be70014bed7a83110313. Repetición exacta con semilla 42, inferencia sin red, rechazo de falta de consentimiento, plantilla arbitraria y semilla inválida. Artefacto CI con retención 7 días. C16 PARCIAL: calidad visual no inspeccionada, plantillas fijas, integración IA360 pendiente. Inventario actualizado: 23 parciales, 1 prototipo probado, 0 sin implementación verificable; ningún cierre de producción.


## WORK066–067 — cierre del inventario inicial
WORK066: CI 49204431164 job 151369274274, SUCCESS, MP4 480x270 H.264/AAC, dos segundos por pista, 18434 bytes, SHA256 33009e5085b6efc78c70e270d03704446a737807b1b0083265d024bf4f33c950, decodificación y rechazo de consentimiento/audio inválido. C17 parcial: clip de imagen fija y audio, no generación cinematográfica.
WORK067: CI 49204571540 job 151369736983, SUCCESS, 15 ejemplos de entrenamiento, 6 validación, 9 prueba, exactitud 1,0 en ambos conjuntos pequeños sintéticos frente a baseline 0,3333, sin duplicados exactos entre particiones; activación con aprobación e integridad, rollback y abstención ante texto desconocido. C19 parcial: clasificador consultivo de tres clases, sin permisos de ejecución, no demuestra generalización ni ajuste del LLM.
Inventario actualizado: 23 parciales, 1 prototipo probado, 0 sin implementación verificable; 0/24 cumplen todos los criterios de producción. Los conteos previos en registros históricos pertenecen a sus respectivos cortes. No sumar pruebas de distintos commits como una aceptación integrada. Sin cambios a producción.


## Actualización SJM-OPS40-SC-ACEPTACION-20261214

**Corte del suplemento:** 14 de diciembre de 2026, Colombia. Base exacta del relevo compartido `1738f9da2817fafc65e19a7c209ec7f58ca70f65`; rama aislada `lab/sjm-ops40-sc-aceptacion-20261214`. Se conserva esta matriz única, incluidos los criterios y recuentos históricos C01–C24.

### Evidencia reutilizada (no repetida)

| Evidencia | Clasificación | Límite |
|---|---|---|
| Auxiliar 29: turno directo, 37,599 s, documento y huella, un intento según Control | Ejecución nativa reportada y comprobada por Control en su entorno privado; tarea de laboratorio | No orden originada en el panel real; no se releyeron identificadores privados en esta ronda |
| Auxiliar 32: terminó revisión de privacidad en 84,935 s, integración `1c5bf39dd9363c61f14f0472cfeab4f3f92e7970` | Turno nativo terminado según Control; prueba del módulo con datos sintéticos | No aceptación de transporte HTTP ni de lanzamiento del panel |
| Auxiliar 31: riesgo de envío nativo incierto; relevo `1738f9d` | Revisión de fuente y lectura diagnóstica de historial real de un turno anterior, sin nuevo envío | Sin clave nativa de idempotencia recuperable documentada; coincidencia de historial no es autenticación ni ejecución del piloto |
| Control: `0bd726fac1352938a161b51574464e4367b23d96` | PostgreSQL aislado, reserva desconocida persiste tras reabrir, se impide nuevo claim | Comprobante nativo del ensayo sintético; no reinicio/timeout productivo probado |
| Work: admisión única `16548e0325e04941c9e4c2c3df3037fd2d42faae`, recuperación `815b4fc4fa8e4f8cef66e4722d59cd6f1fd79adc` | Contratos de laboratorio; conservar seis pruebas de admisión y cinco de recuperación de sus cortes | No despacho desde el panel autorizado; no atribuir estos resultados al HEAD actual |

### Puerta final independiente de Súpercerebro

Código `supercerebro360/cloud/ops-pilot/sc-final-pilot-acceptance.mjs` y prueba `sc-final-pilot-acceptance.test.mjs`. CI [49340141496](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49340141496), job 151832819389, commit `cb87f1ca4aa53dc6e3449c108f7f050ebbb8722a`, SUCCESS, **4/4 pruebas nuevas**, cero fallos, incluida una batería de diez mutaciones de evidencia. Solo el archivo nuevo fue ejecutado; no se repitió piloto ni suites previas. El gate reutiliza normalizeWorkerReadback, verifyBoundWorkerResult y singleWorkerLink; no implementa admisión, reserva, despacho, acceso privado ni persistencia.

Condiciones obligatorias para la próxima entrega Work (no autorizan activación por sí solas):
1. Host privado ya autorizado suministra una sola instantánea inmutable de la orden del dueño nacida del panel autenticado, sesión/autoridad comprobada y ámbito acotado; costo 0, pausa desactivada, sin acción externa ni permiso adicional, tope 1. Un registro en cola o retenido no acredita ejecución.
2. Preservar commandId numérico, requestId, ID de contenido de WORK, lote, auxiliar, reserva/attemptId y turno nativo distintos, vinculados por el comprobante auténtico de admisión del mismo intento. Verificar cronología. No derivar turno de ID de cola, texto de asistente o latest turn. Una historia ambigua/incompleta no satisface la puerta.
3. Leer el resultado terminal del mismo turno y comprobante del ejecutor; obtener por lector autorizado independiente los bytes realmente guardados, calcular SHA-256, cotejar referencia preautorizada, tamaño, identidad y tiempos con la orden y el panel. No usar un digest declarado por un cliente ni un artefacto anterior.
4. Comparar la respuesta real de la superficie de propietario con la proyección reducida de singleWorkerLink (state, executionVerified, resultVerified, massStartEnabled). La respuesta de admisión Work que además incluye commandId/requestKey es otra superficie; el host debe proveer y comprobar la proyección de resultado real, sin descartar campos inesperados para ocultar fugas. Ningún dato privado, identificador nativo, ruta, contenido o huella se devuelve desde el gate.
5. El modo lab jamás puede aceptar en vivo. El modo live exige candidato explícito de panel real y la atestación independiente del host existente sobre **esa misma instantánea completa**, incluyendo procedencia auténtica de orden, reserva, admisión, ejecución, lectura de bytes, entrega al dueño y un solo despacho. Etiquetas, fixtures y un callback simulado no constituyen atestación válida; falta implementar/conectar ese lector autorizado en el entorno de Work/Control. No se verificó un caso live positivo. Aun aceptado un piloto, massStartEnabled y dispatchAllowed permanecen false.

### Parada y reversión (plan, no ejecutado)

- Parar ante límite de uso, costo incierto o distinto de cero, identidad/autoridad/tiempo/huella discordantes, fuga privada, falta de atestación, más de un intento o envío incierto. El estado de envío desconocido conserva la reserva; no liberar, crear otra clave, cambiar auxiliar ni reenviar. Solo releer por la vía existente de solo lectura hasta resolver el mismo intento.
- Si el dueño ya recibió resultado real, conservar terminal y evidencia sin repetir. Si está en curso, no cancelar ni reiniciar por este gate. Ante falta de prueba, mantener no verificado; un éxito sintético nunca cambia ese estado.
- Reversión del candidato: Control conserva el botón masivo deshabilitado, no publica ni abre la admisión del piloto si falla. Si en una futura intervención autorizada se hubiera habilitado esa entrada específica, deshabilitar solo esa entrada por el mecanismo existente y recuperar la versión previa revisada; no revertir otras rutas ni los horarios. En Git, revertir únicamente los commits de esta rama candidata sobre una revisión aislada, conservando los registros/artefactos y la reserva original. No borrar filas, cambiar permisos ni reintentar. Si no existe mecanismo seguro de reversión o no puede preservarse la reserva, no habilitar. No se ejecutó reversión en producción porque no hubo despliegue.

### Estado de matriz a este corte

- Puertas 05 WORK y 10 QA, componentes C18 Automatización, C20 Validación cruzada, C21 Recuperación y C22 Seguridad: **PARCIALES** con la nueva puerta final de laboratorio. C12 APIs también parcial: falta la vía nativa autenticada desde panel. C23/C24 no cambian; no se contrató nada.
- Inventario conservado: 23 PARCIALES, 1 PROTOTIPO PROBADO, 0 sin implementación verificable; 0/24 completamente aceptados para producción. No sumar cuatro pruebas a los recuentos históricos.
- **Estado Operativo:** primer recorrido directo de auxiliar reportado por Control y revisión de privacidad terminada; aceptación final panel→cola→reserva→turno→resultado→panel **BLOQUEADA**. Último relevo de Work consultado no acredita entrega viva de ese recorrido. Falta el lector/atestador autorizado y una orden originada en el panel con evidencia independiente de la misma ejecución. No iniciar otro turno ni sustituirlo por WORK01 local. Control valida panel; Work implementa; Súpercerebro solo acepta.
- Sin cambio en producción, permisos, horarios, candidaturas o roster. Sin nuevos envíos, ejecución nativa, costos adicionales ni pedidos al titular de copiar mensajes.


## SJM-OPS40-SC-REVISION-1810 — entrega Work y límite global

**Revisión independiente de solo lectura, 14-12-2026.** Fuente Work: rama `lab/sjm-ops40-work-limite-global-20261214`, revisión documental `60d4ccaefa1c89de9dac3642f2f71828e35a6e0b`, archivo `supercerebro360/cloud/ops-pilot/WORK-PILOTO-UNICO.md`. Comparación Git con la revisión probada `2cdc64e32a486bd9334b4e05b620a49853cad506`: un commit adelante y solo un archivo Markdown añadido. Se inspeccionaron `work-control-pilot.mjs`, `work-control-dispatch.mjs` y `control-pilot-cap.sql`; no se ejecutaron. CI [49355694493](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49355694493), job 151888777851: SUCCESS; el log muestra checkout exacto 2cdc64e y PASS distinct requests bound, uncertain, parallel, revoked. PostgreSQL temporal real, remitente sintético. Las 49 pruebas locales constan en el informe de Work; no se atribuyen a una nueva ejecución de Súpercerebro ni se agregan a los totales históricos.

**Avance aceptado en laboratorio:** la nueva entrada privada runPrivatePilot añade a la reserva individual una comprobación global de reservas de otras órdenes. Requiere dos sentencias confirmadas por separado en el mismo primario, visibilidad completa de filas y todos los emisores por esa entrada; conservar reservas incluso ante respuesta perdida. El timeout del adaptador no cancela por sí mismo una operación remota; exige plazo del servidor y readback. En el código inspeccionado, authorizeOne obtiene primero la concesión autenticada del dueño y el destino; claim y la comprobación global preceden a confirmReservation (revalidación de reserva/autoridad) y sendOnce. La expresión del documento sobre confirmación privada no sustituye la autorización inicial. El resultado admission_bound únicamente acredita la fase de admisión si el host suministró una prueba auténtica: la vista mantiene executionVerified=false, resultVerified=false, massStartEnabled=false y retryAllowed=false. No es resultado terminado ni autorización masiva. No se verificó el contrato en producción.

**Control, relevo compartido «Private pilot preflight, December 14 18:10 UTC» (PRODUCTION-HANDOFF-20261214.md):** informa lectura de cero filas del piloto exacto, incluso retenidas/inciertas, y disponibilidad de envío privado para un auxiliar existente cuyo último turno visible estaba terminado. No se repite la consulta ni el turno. El panel privado no tiene automatización adjunta y la publicación declara que no hay servidor MCP. Son observaciones del coordinador, no prueba propia de una orden nueva. La disponibilidad del envío privado no autentica una orden del panel. **Bloqueo exacto antes de authorizeOne:** no existe una concesión verificable de origen del panel de laboratorio, obtenida por el anfitrión privado autorizado. El lector/atestador requerido por la puerta final aún no tiene esa evidencia. No inferir ownerAuthenticated de la orden de chat, del historial ni del estado de cola.

### Evidencia habilitante pendiente (misma orden, sin duplicar)

| Puerta | Estado | Evidencia necesaria |
|---|---|---|
| 1. Origen y autoridad del panel | BLOQUEADA | Solicitud efectiva del dueño desde la superficie autenticada de laboratorio, sesión/ámbito vigentes, costo cero y una sola autorización; identificadores commandId y requestKey persistidos por la vía existente. |
| 2. Reserva y límite global | PASS LAB; pendiente caso real | Reserva confirmada y comprobación global confirmada en el mismo primario, un attemptId, confirmación privada del vínculo y ninguna reserva competidora; no liberar ni repetir tras ambigüedad. |
| 3. Admisión nativa | NO VERIFICADA | Respuesta original del canal privado autorizado a sendOnce, ligada al mismo commandId/requestKey/attemptId, auxiliar y lote; turno nativo distinto y comprobante duradero del proveedor con tiempos verificables. El host debe conservar el vínculo privado y registrar su huella en la cola. |
| 4. Ejecución y resultado | NO VERIFICADA | Estado terminal del turno exacto, comprobante independiente del ejecutor, ID de contenido WORK, un intento, bytes del documento obtenidos de la referencia permitida del mismo trabajo y SHA-256 recalculado; sin usar documentos de otro trabajo ni el piloto 29. |
| 5. Entrega y aceptación SC | NO VERIFICADA | Respuesta efectiva del panel para esa misma orden y superficie, proyección de resultado mínima sin datos privados; atestación del host autorizado sobre el conjunto completo. Aplicar el gate ya aprobado sc-final-pilot-acceptance.mjs, no solo operations-bound-result. Distinguir la vista de admisión con executionVerified=false de la vista terminal; adaptar datos solo a través de lectores confiables. No fabricar los campos que exige el gate. |

**Parada vigente:** no invocar authorizeOne con datos inventados ni sendOnce sin la puerta 1; ante cuota, conflicto, falla/timeout ambiguo, falta de vínculo o resultado/privacidad no verificable, mantener reserva y readback únicamente; revertir el candidato aislado sin modificar producción ni perder pruebas. El tope es uno, no se habilita el arranque de 40. La revisión del auxiliar 35 sobre sustitución de referencias no se repite: la puerta final ya exige singleWorkerLink además de verifyBoundWorkerResult y lectura de bytes independientes. Requerir integración de ambos en la superficie futura.

**Veredicto:** puerta 05 WORK, puerta 10 QA, C12/C18/C20/C21/C22 y C23 mantienen estado PARCIAL; nuevo resultado de límite global documentado, no promoción de estado. Inventario 23 parciales, 1 prototipo probado, 0 sin implementación verificable, 0/24 completos para producción. La aceptación de la primera orden originada en el panel sigue BLOQUEADA. Esta actualización es exclusivamente documental en la rama de aceptación aislada, sin ejecutar pruebas ya aprobadas, iniciar auxiliares, enviar instrucciones a otros chats, modificar producción/permisos/horarios/candidaturas ni asumir gastos.
