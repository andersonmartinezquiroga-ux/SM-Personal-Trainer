# SJM360 — Matriz final de aceptación de laboratorio
**Corte:** 13 de diciembre de 2026 (Colombia)  
**Base de inventario:** WORK 050, supercerebro360/work/RELEVO-050.md  
**Base integrada:** WORK 057, commit c5d7c09462f13aa4109e8ff05c47a3945bf27f15, CI 49046421606  
**Rama de consolidación:** lab/sc360-final-acceptance-matrix-20261213-acceptance  
**Alcance:** aceptación de laboratorio; no es aprobación de producción.

## 1. Veredicto ejecutivo

**VEREDICTO: ACEPTACIÓN PARCIAL DE LABORATORIO. NO APROBADO PARA PRODUCCIÓN.**

- WORK 057: **258/258 pruebas aprobadas** en el commit c5d7c094...
- Qwen real: **10/10 respuestas de perfiles** en 49002779875, ejecutadas por un único motor Qwen3:4B en un runner temporal; no son diez ejecutores.
- WORK: misión sintética de cuatro etapas con artefactos hasheados y recuperación; además, cuatro trabajos concurrentes completados en la regresión WORK 057.
- Memoria: UI IA 360 sobre SQLite real y recuperación tras reinicio en 49044479422; SQLCipher por HTTP real del gateway, con rechazo de clave ausente/incorrecta, en 49066480529.
- La nueva comprobación de integración que faltaba es **la UI JavaScript real de IA 360 conectada al adaptador SQLCipher**. Se añadió como prueba aislada en esta rama, sin repetir WORK 057, Qwen ni las pruebas SQLCipher ya aprobadas. Su resultado está en el job ia360-ui-sqlcipher-integration del workflow .github/workflows/sjm-sc360-memory-sqlcipher-lab.yml asociado a esta rama.
- El inventario conserva el resultado original: **24/24 componentes inventariados; C07 prototipo probado; los demás parciales o no implementados; 0/24 completamente aceptados para producción**.

## 2. Evidencia consolidada y límites

| Fuente exacta | Resultado utilizable | Lo que NO demuestra |
|---|---|---|
| WORK 057, CI 49046421606, commit c5d7c09462f13aa4109e8ff05c47a3945bf27f15, job 150864816223 | 258/258 regresiones; validador C01–C24; 18 pruebas Kairós; 68 pruebas JS de accesibilidad/voz/móvil; 168 pruebas Python WORK; 4 pruebas JS IA 360. | No vuelve a ejecutar Qwen real; no es prueba física ni servicio permanente. |
| Qwen perfiles, CI 49002779875, commit 279bd15a98043c49952e21c7a968f91e21bb36cb, job 150723205642 | Diez respuestas sintéticas verificadas en Qwen3:4B: director, investigador, ingeniero, empresarial, financiero, creativo, comercial, operativo, comunicador y auditor. | No diez modelos, diez procesos, diez workers ni diez agentes independientes. |
| Qwen estabilidad, CI 49045777205, commit 102a33196e8c8ed159761f0c62e6dd01a7bee88a, job 150862719133 | Tres sesiones reales, interrupción del proceso Ollama, diagnóstico sin fallback y recuperación del mismo digest Qwen3:4B. | Runner temporal; no PC del titular, Motorola ni servicio permanente. |
| Misión WORK + Qwen, CI 49044748622, commit f50ce787276f106069ff7a4929430e51f91def49, job 150859291665 | Misión sintética conjunta aprobada, crash-resume, artefacto íntegro y auditoría sin repetición. | No certifica ejecución permanente ni efectos externos exactamente una vez. |
| IA 360 UI + SQLite, CI 49044479422, commit 10413811701213d5d3597f93b40f5743c02c3a57, job 150858426992 | JavaScript real de la página, HTTP loopback autenticado, SQLite real, reinicio y borrado; fixture y Qwen real separados. | La base de esa prueba era SQLite sin cifrar; DOM simulado, no navegador físico. |
| SQLCipher gateway HTTP, CI 49066480529, commit 129ec91fa18a0d1710e8964d51cfadac16686e6b | Gateway work_panel.make_server, rutas HTTP reales, persistencia tras reinicio, aislamiento de conversaciones, clave errónea/ausente rechazada y sin fallback a SQLite claro. | Prueba de rutas HTTP directas; no ejercitaba el JavaScript real de la UI. |
| UI IA 360 + SQLCipher | Nueva aceptación aislada: acceptance_ia360_memory_ui_sqlcipher.py y .mjs; job ia360-ui-sqlcipher-integration en el workflow de esta rama. | DOM Node VM simulado; no Qwen, navegador físico, Motorola ni producción. |
| 7cca284 — HTTP con copia cifrada; 86bb4dc — cuatro trabajos WORK simultáneos | Referencias y reproducción sintética por Control, según el registro aportado por Samuel. | Los prefijos no se resolvieron a SHA completo en el historial consultado; no se elevan a evidencia de producción ni se atribuye una prueba física. |

### Desglose de WORK 057

- 18 pruebas: inventario y regresión Kairós.
- 68 pruebas: chat, sesión, accesibilidad, dictado, lectura local e instalación PWA.
- 168 pruebas: WORK, herramientas, misiones, recuperación, panel y memoria.
- 4 pruebas: páginas locales e interfaz de memoria IA 360.

**Total: 258.** El job WORK también registró WORK01_ACCEPTANCE_RESULT con cuatro pasos verificados, etapa recuperada y hashes de cuatro artefactos; WORK01_PARALLEL_RESULT registró cuatro trabajos completados (roles 01, 02, 04 y 06). Son resultados sintéticos de aceptación.

**Distinción de recepción:** RELEVO-057.md conserva 8/10 recibos de chat recibidos por Control; 01 y 07 seguían sin recibirse. Eso no contradice el 10/10 de respuestas del ensayo Qwen: son criterios diferentes.

## 3. Diez puertas de aceptación (A01–A10)

| Puerta | Veredicto | Fuente exacta | Dependencia/bloqueo restante |
|---|---|---|---|
| A01 Motor real | **PARCIAL** — Qwen3:4B real respondió y recuperó sesiones en runner temporal. | CI 49045777205; CI 49002779875; RELEVO-057.md. | Ejecución y reinicio en el equipo objetivo; recursos medidos; continuidad real. |
| A02 Diez perfiles | **10/10 en prompts; PARCIAL en entrega**. Son perspectivas sobre un motor compartido. | CI 49002779875; core.py, collective.py; RELEVO-057.md. | Recepción Control 8/10; roles 01 y 07 sin recibo; no hay diez ejecutores. |
| A03 Inventario | **PASS documental 24/24**. IDs, dependencias, estados, responsables, evidencias, criterios y planes validados. | RELEVO-050.md; validate_component_inventory_050.py; CI 49046421606. | La validación documental no implementa ni acepta los 24 componentes. |
| A04 Memoria | **PASS en el slice de laboratorio**: consentimiento, aislamiento por hilo, reinicio, borrado y SQLCipher UI/HTTP. | CI 49044479422; CI 49066480529; nueva prueba UI-SQLCipher de esta rama. | Supabase, caducidad/retención, almacén persistente de claves y migración siguen abiertos. |
| A05 WORK | **PASS en la misión sintética**: cuatro etapas, hashes, recuperación y cuatro trabajos concurrentes. | CI 49044748622; job WORK 057 150864816223; registros WORK01_ACCEPTANCE_RESULT y WORK01_PARALLEL_RESULT. | Servicio permanente, entorno real autorizado, herramientas OS/navegador y efectos externos idempotentes. |
| A06 Herramientas | **PARCIAL**: herramientas locales acotadas y rechazos negativos probados. | work_tools.py, test_work_tools.py, test_specialists.py; CI 49046421606. | MCP no implementado; no hay shell/navegador general ni catálogo de herramientas externas aceptado. |
| A07 IA 360 | **PASS de integración en laboratorio**: página real, HTTP loopback y memoria cifrada; fixture sintético. | CI 49044479422; CI 49066480529; acceptance_ia360_memory_ui_sqlcipher.py. | Qwen no forma parte de la nueva prueba SQLCipher; falta equipo objetivo y gestión real de claves. |
| A08 Kairós | **PASS de regresión loopback (18 pruebas)**. | CI 49046421606; test_kairos_receipt_lab, test_kairos_receipt_loopback, test_kairos_macro_response_fixture, test_kairos_raw_wire_acceptance. | Sin acuse de macro real, teléfono ni servicio persistente. |
| A09 Móvil | **PARCIAL**: pruebas JS de voz y accesibilidad aprobadas. | CI 49046421606; mobile-voice.mjs; test-mobile-voice.mjs; RELEVO-057.md. | El job Android/ADB falló; no hay aceptación física Motorola ni APK instalado y verificado. |
| A10 QA | **PASS de regresión 258/258; aceptación global PARCIAL**. | CI 49046421606; workflow sjm-work057-closure.yml; esta matriz. | No se cierran las puertas de dispositivo, servicio permanente, Supabase ni componentes no implementados. |

## 4. Matriz obligatoria C01–C24

Los criterios son los del inventario fuente RELEVO-050.md; los estados base se conservan. La evidencia nueva mejora slices concretos, pero no convierte un componente parcial en completo.

| ID / componente | Criterio obligatorio de aceptación | Veredicto | Fuente exacta y evidencia | Dependencias / bloqueo |
|---|---|---|---|---|
| **C01 GPT-OSS 120B** | Inferencia real identificada, prompts congelados, latencia/errores y costo cero demostrados. | **PARCIAL** | RELEVO-050.md §C01; providers.py; test_providers.py (transporte simulado). | C03, C04, C22, C23; proveedor/modelo y costo real sin verificar. |
| **C02 GPT-OSS 20B** | Inferencia real 20B, proveedor identificado, español/abstención, límites y costo cero. | **PARCIAL** | RELEVO-050.md §C02; providers.py; test_providers.py. | C03, C04, C22, C23; falta llamada real verificable. |
| **C03 Groq** | Llamada real con plan gratuito, cuota y costo cero; 429/fallback y secretos controlados. | **PARCIAL** | RELEVO-050.md §C03; adaptador Groq en providers.py; pruebas con transporte simulado. | C22, C23, C24; plan/cuenta/costo no auditados. |
| **C04 Cloudflare** | Modelo real soportado, límites gratuitos, costo cero, fallback y secretos controlados. | **PARCIAL** | RELEVO-050.md §C04; adaptador Cloudflare en providers.py; pruebas simuladas. | C22, C23, C24; llamada y facturación no verificadas. |
| **C05 Qwen local** | Inferencia en equipo objetivo, versión/recursos, prompts/abstenciones, sin llamadas externas y reinicio. | **PARCIAL** | RELEVO-050.md §C05; acceptance_qwen_session_stability.py; CI 49045777205; CI 49002779875. | C22, C23; Qwen real solo probado en runner temporal, no en Motorola/PC del titular. |
| **C06 Especialistas** | Catálogo versionado, herramientas permitidas, entradas/salidas, límites y rechazos. | **PARCIAL** | RELEVO-050.md §C06; core.py, collective.py, work/specialists.py; CI 49002779875. | C05; diez perfiles no equivalen a diez motores o workers independientes. |
| **C07 Router** | Diez roles y combinaciones, ruta esperada, continuidad correcta, historial inválido rechazado, sin permisos extra. | **PROTOTIPO PROBADO** | RELEVO-050.md §C07; chat-role-context.mjs, test-chat-role-context.mjs; CI 49046421606. | C05, C06; ampliar casos de empate/ambigüedad y separar routing de calidad del modelo. |
| **C08 Memoria Supabase** | Persistencia Supabase tras reinicio, aislamiento dueño/app, políticas, exportación/restauración, retención, borrado y protección. | **PARCIAL** | RELEVO-050.md §C08; private_chat_memory.py; acceptance_ia360_memory_ui_sqlite.py; SQLCipher gateway CI 49066480529; nueva UI-SQLCipher. | C22; Supabase no conectado a memoria conversacional; clave permanente, expiración y migración pendientes. |
| **C09 RAG** | Ingesta con metadatos, fragmentos reproducibles, citas, pertinencia, abstención y defensa ante documentos-instrucción. | **PARCIAL** | RELEVO-050.md §C09; retrieval.py; test_retrieval.py; service.py. | C08, C10; recuperación léxica local, falta ampliar corpus e inyección documental. |
| **C10 Búsqueda semántica** | Embeddings reproducibles, 30 consultas etiquetadas, recall@3 ≥0,85, latencia y aislamiento. | **PARCIAL** | RELEVO-050.md §C10; retrieval.py; test_retrieval.py. | C08; similitud léxica por contadores, sin embeddings/índice vectorial verificado. |
| **C11 MCP** | Servidor MCP de solo lectura, esquema, allowlist, autenticación, logs limpios y rechazo de llamadas no autorizadas. | **NO IMPLEMENTADO** | RELEVO-050.md §C11; revisión del árbol de código allí descrita. | C12, C22; falta implementación y prueba aislada. |
| **C12 APIs** | Contrato versionado, auth por aplicación, límites, 401/403/413, fallos, aislamiento y no exposición pública. | **PARCIAL** | RELEVO-050.md §C12; gateway.py, test_gateway.py, work_panel.py, test_work_panel.py; CI 49066480529 y UI-SQLCipher. | C07, C22, C23; sigue siendo loopback, no API multiusuario/pública. |
| **C13 Voz** | Micrófono con consentimiento, transcripción revisable, detener, voz local y prueba en dispositivo objetivo. | **PARCIAL** | RELEVO-050.md §C13; mobile-voice.mjs; test-mobile-voice.mjs; CI 49046421606. | C05, C22; falta prueba física Motorola y verificación del proveedor de dictado web. |
| **C14 Whisper** | Modelo/versión, inferencia local o proveedor gratuito, WER español, no retención y modo sin red. | **NO IMPLEMENTADO** | RELEVO-050.md §C14; mobile-voice.mjs usa SpeechRecognition del navegador. | C05, C13; Whisper no está integrado. |
| **C15 Visión** | Entrada consentida, modelo/ejecución, evaluación, límites y privacidad de imágenes. | **NO IMPLEMENTADO** | RELEVO-050.md §C15; revisión del árbol de código allí descrita. | C05, C12, C22; no hay pipeline/modelo de visión. |
| **C16 Generación de imágenes** | Modelo/licencia, generación reproducible, costo cero, filtros y artefactos con hash. | **NO IMPLEMENTADO** | RELEVO-050.md §C16; revisión del árbol de código allí descrita. | C01, C02, C03, C04, C05, C12, C23; no hay generador integrado al núcleo. |
| **C17 Vídeo y multimedia** | Importar/procesar/exportar, formatos/códecs, sincronía, recursos, calidad y costo cero. | **NO IMPLEMENTADO** | RELEVO-050.md §C17; mobile-voice.mjs cubre voz, no vídeo. | C13, C15, C16, C23; falta pipeline audiovisual. |
| **C18 Automatización** | Misión multi-etapa recibir→planificar→aprobar→ejecutar→verificar→entregar→registrar, hashes, allowlist y reanudación sin duplicados. | **PARCIAL** | RELEVO-050.md §C18; work01.py, missions.py, mission_service.py, execution_lock.py; CI 49044748622; WORK 057 WORK01_ACCEPTANCE_RESULT y WORK01_PARALLEL_RESULT. | C06, C07, C12, C21, C22, C23; aceptación sintética; no servicio permanente ni efectos externos exactamente una vez. |
| **C19 Aprendizaje supervisado** | Dataset autorizado/versionado, train/validation/test sin fuga, entrenamiento reproducible, mejora, privacidad y rollback. | **NO IMPLEMENTADO** | RELEVO-050.md §C19; benchmarks existentes son evaluación, no entrenamiento. | C08, C23; no dataset ni pipeline de entrenamiento. |
| **C20 Validación cruzada** | Comprobación independiente del generador, discrepancias registradas y abstención. | **PARCIAL** | RELEVO-050.md §C20; collective.py, test_collective.py; Qwen 10/10 es un único motor. | C06, C09, C10, C22; falta oráculo independiente/segundo motor. |
| **C21 Recuperación** | Crash real, último checkpoint confirmado, no repetir completados, detectar alteración e idempotencia con IDs/cronología. | **PARCIAL** | RELEVO-050.md §C21; test_continuity.py, test_missions.py; CI 49045777205, 49044479422, 49066480529. | C08, C22; hay slices de recuperación, falta matriz completa de corrupción/efectos externos. |
| **C22 Seguridad** | Threat model, dependencias, auth, aislamiento, prompt injection, SSRF, traversal, límites y secretos; cero escrituras no autorizadas. | **PARCIAL** | RELEVO-050.md §C22; gateway.py, test_gateway.py, work_panel.py, test_work_panel.py; SQLCipher CI 49066480529 y UI-SQLCipher. | Transversal; falta auditoría integral, TLS/multiusuario y gestión persistente de claves. |
| **C23 Gestión de recursos** | Métricas por tarea/proveedor/modelo, cuotas atómicas, límites RAM/tiempo, alarmas y bloqueo presupuestal. | **PARCIAL** | RELEVO-050.md §C23; providers.py, service.py, test_providers.py, test_service.py; cuatro jobs WORK sintéticos. | C22; no telemetría completa CPU/RAM/latencia/tokens/costo. |
| **C24 Control de costo cero** | Proveedores gratuitos verificados, sin tarjeta/compra, cuotas vigentes, rutas pagas bloqueadas y consumo/factura cero. | **PARCIAL** | RELEVO-050.md §C24; core.py, providers.py, test_core.py, test_service.py; presupuesto maestro 0 COP/0 USD. | C22, C23; falta auditoría de facturación/cuenta y verificación oficial de todos los proveedores. |

## 5. Bloqueos concretos que siguen abiertos

1. **Qwen en equipo del titular:** los ensayos reales se hicieron en runners temporales. No se declara Qwen persistente en el PC/Motorola.
2. **Recepción de roles:** Control conserva 8/10 recibos; roles 01 y 07 no aparecen como recibidos en RELEVO-057.md. El 10/10 de Qwen es solo la prueba de respuestas.
3. **Memoria Supabase y ciclo de claves:** la prueba SQLCipher de laboratorio no es Supabase ni un almacén permanente. La base SQLite original queda intacta; no se migra.
4. **Rotación de claves:** responsabilidad de **Operaciones 40**; esta matriz no la duplica ni la reasigna.
5. **Kairós real:** faltan macro/teléfono y acuse físico. Solo se acepta la regresión loopback.
6. **Móvil:** el job Android/ADB de RELEVO-057.md falló; no se afirma instalación APK ni prueba Motorola.
7. **Permanencia:** no se ha demostrado montaje real de systemd, proceso permanente ni continuidad del servicio.
8. **Componentes opcionales:** C11, C14–C17 y C19 siguen sin implementación verificable; no se ocultan ni se declaran aprobados.
9. **Proveedores/costo:** Groq, Cloudflare y GPT-OSS no tienen aquí prueba real de uso gratuito y facturación cero.
10. **Validación independiente:** no hay segundo motor/oráculo independiente suficiente para aceptar C20.

## 6. Reglas de cierre y límites de esta matriz

- La rotación de claves corresponde a Operaciones 40.
- La integración UI→SQLCipher es una prueba sintética en loopback: JavaScript real de la página, DOM Node VM simulado y almacenamiento SQLCipher real. No ejecuta Qwen.
- No se migró ni modificó la base SQLite original.
- No se afirma montaje systemd, Motorola físico, APK instalado ni servicio permanente.
- No se tocó main, producción, despliegues, permisos, Radar Mundial ni candidaturas.
- Sin gastos ni servicios pagos; presupuesto autorizado de esta consolidación: **0 COP**.

**Conclusión:** la versión de laboratorio ya tiene regresión amplia y varios slices de aceptación real de motor, WORK, HTTP y memoria cifrada. La aceptación integral continúa **PARCIAL** hasta resolver las dependencias anteriores. Ningún porcentaje global debe confundirse con 24/24 componentes completos.

CRISTO REINA. AMÉN.
