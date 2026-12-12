# Matriz de cierre del laboratorio · Súpercerebro SJM 360

Base de checkout: `4f9caa004c21ed57a25f9f6b96435710df2d6f75` (WORK 054). WORK 053: `233c9b429c93b10f55937cdfe417c6848249d628`. Inventario fuente: `lab/sjm-supercerebro-050-c01-c24-inventory:supercerebro360/work/RELEVO-050.md`. Esta rama contiene documentación de aceptación, no merges ni cambios al motor.

## Evidencia congelada

- WORK 053: GitHub run 48974585762 / job 150632909902: Python 136/136, JS 53/53, 24/24 IDs. Transporte determinista; no acredita inferencia integrada.
- WORK 054: GitHub run 48998632709: provenance 150709742577 OK, real-qwen 150709834925 falló (exit 2). Ollama real completó /api/chat 200 en 18,32 s; aceptación devolvió bloqueado, approved=false, artifacts=[]; no equivale a misión. No confundir una sonda temprana de arranque con el resultado final.
- C05 conserva PARCIAL. Ningún estado de producción se promueve por esta matriz.

## 10 encargos, puertas de aceptación

- 01 Motor: identificar modelo real y cerrar misión sintética con 4 etapas/roles/artefactos verificados; aplicar límite y coste cero.
- 02 Diez perfiles: 10/10 con selección, divergencia y abstención; no llamarlos agentes independientes.
- 03 Inventario: validar C01–C24 únicos, dependencias, dueño y estado; solo promover con evidencia del gate individual.
- 04 Memoria: recuperar contexto tras conexión nueva, separar dueño/aplicación, probar expiración y borrado.
- 05 WORK: cuatro trabajos concurrentes, interrupción y reanudación desde etapa confirmada; no repetir efecto; validar hashes.
- 06 Herramientas: catálogo cerrado y permisos negativos; al cierre mínimo las capacidades no implementadas quedan deshabilitadas y explícitas, no aprobadas.
- 07 IA 360: integración de lectura/ejecución por contrato, separación de token e identidad y rechazo de estados inconsistentes.
- 08 Kairós: acuse exacto y deduplicado después de control del titular; simulación primero; Motorola solo con autorización.
- 09 Móvil: pruebas de controles y voz voluntaria sin inferir APK; evidencia física separada.
- 10 QA: reconciliar CI, atestar origen de transporte y matriz; no promover mientras quede un gate crítico abierto.

## 24 componentes (estado inventario, sin ascensos)

| ID | Componente | Aux. principal | Estado | Evidencia requerida para aceptar |
|---|---|---:|---|---|
| C01 | GPT-OSS 120B | 1 | PARCIAL | respuesta real identificada como GPT-OSS 120B en proveedor permitido, conjunto congelado de prompts con resultado esperado, registro de latencia/errores sin secretos y evidencia de costo cero antes de habilitarlo. |
| C02 | GPT-OSS 20B | 1 | PARCIAL | inferencia real del modelo 20B, identificación verificable del proveedor/modelo, pruebas de español y abstención, límites de salida y evidencia de costo cero. |
| C03 | Groq | 1 | PARCIAL | llamada real autorizada solo tras confirmar por fuente oficial el plan gratuito aplicable, cuota restante y costo cero; probar fallo 429/fallback, límite de cuota y ausencia de secretos en registros. |
| C04 | Cloudflare | 1 | PARCIAL | prueba real con modelo soportado, cuota y límites gratuitos confirmados, costo cero, errores/fallback controlados y ningún secreto expuesto. |
| C05 | Qwen local | 1 | PARCIAL | inferencia en el equipo objetivo autorizado, con modelo/versión y recursos medidos, batería congelada de preguntas/respuestas y abstenciones, cero llamadas externas no consentidas y repetición tras reinicio. |
| C06 | Especialistas | 2 | PARCIAL | catálogo único versionado, descripción de cada rol, herramientas permitidas, entradas/salidas y límites; pruebas de asignación correcta y rechazo de herramientas fuera del rol. |
| C07 | Router | 2 | PROTOTIPO PROBADO | matriz de prompts para los diez roles y combinaciones; ruta esperada en todos los casos; seguimiento hereda rol solo cuando corresponde; historial malformado rechazado; ningún permiso externo añadido. |
| C08 | Memoria Supabase | 4 | PARCIAL | persistencia Supabase demostrada después de reinicio, aislamiento entre propietario y aplicación, políticas de acceso revisadas, exportación/restauración, retención y borrado probados con datos sintéticos; cifrado o protección documentada para respaldos. |
| C09 | RAG | 4 | PARCIAL | ingesta con metadatos, fragmentos reproducibles, citas fuente/fragmento, recuperación pertinente y abstención cuando no hay evidencia; documentos tratados como datos, nunca como instrucciones. |
| C10 | Búsqueda semántica | 4 | PARCIAL | embeddings identificados y reproducibles, evaluación de al menos 30 consultas etiquetadas, recall@3 mínimo 0,85, latencia medida y separación por propietario/app. |
| C11 | MCP | 6 | NO IMPLEMENTADO | al menos un servidor MCP de solo lectura en entorno aislado, esquema validado, lista permitida de herramientas, autenticación segura, registros sin secretos y rechazo de llamadas no autorizadas. |
| C12 | APIs | 7 | PARCIAL | contrato versionado, autenticación por aplicación, límites de cuerpo/tiempo, 401/403/413 y fallos controlados, pruebas de aislamiento, documentación y sin exposición pública accidental. |
| C13 | Voz | 9 | PARCIAL | micrófono nunca inicia sin acción/consentimiento, transcripción revisable antes de enviar, botón detener efectivo, voz local identificada y pruebas físicas en equipo objetivo. |
| C14 | Whisper | 6 | NO IMPLEMENTADO | modelo/versión Whisper identificado, inferencia local o proveedor gratuito validado, WER medido en corpus español consentido, audio no retenido y comportamiento sin red documentado. |
| C15 | Visión | 6 | NO IMPLEMENTADO | entrada de imagen consentida, modelo y ejecución identificados, conjunto de evaluación, resultados verificables, límites de tamaño/tipo y tratamiento privado de imágenes. |
| C16 | Generación de imágenes | 6 | NO IMPLEMENTADO | modelo/proveedor y licencia identificados, generación reproducible, coste cero verificado, filtros de entrada/salida y archivos finales con tipo, tamaño y hash. |
| C17 | Vídeo y multimedia | 6 | NO IMPLEMENTADO | flujo de importación/procesamiento/exportación, formatos y códecs declarados, sincronía audio/vídeo, límites de recursos, calidad medida y coste cero. |
| C18 | Automatización | 5 | PARCIAL | flujo recibir→planificar→aprobar→ejecutar→verificar→entregar→registrar en una misión multi-etapa; cada entregable con hash; rechazar herramientas no autorizadas; reiniciar desde último paso confirmado sin duplicar. |
| C19 | Aprendizaje supervisado | 6 | NO IMPLEMENTADO | dataset autorizado y versionado, particiones train/validation/test sin fuga, entrenamiento reproducible, métrica base y mejora cuantificada, control de privacidad y rollback del modelo. |
| C20 | Validación cruzada | 10 | PARCIAL | al menos una comprobación independiente del generador (oráculo determinista, fuente primaria o segundo motor realmente independiente), discrepancias registradas y abstención cuando no se resuelvan. |
| C21 | Recuperación | 5 | PARCIAL | tras caída real, recuperar el último checkpoint confirmado, no repetir etapas completadas, detectar artefactos alterados y demostrar idempotencia con IDs antes/después y cronología. |
| C22 | Seguridad | 10 | PARCIAL | threat model, revisión de dependencias, pruebas de autenticación/autorización, aislamiento de propietario, prompt injection, SSRF, traversal, límites y secretos; cero rutas de escritura no autorizadas. |
| C23 | Gestión de recursos | 1 | PARCIAL | métricas por tarea/proveedor/modelo, cuotas atómicas, límites de memoria/tiempo, alarmas y bloqueo antes de superar el presupuesto; datos de medición reproducibles. |
| C24 | Control de costo cero | 1 | PARCIAL | solo proveedores gratuitos verificados, sin tarjeta/compra obligatoria, límites y cuotas vigentes, bloqueo de cualquier ruta paga y evidencia de consumo/factura en cero; fallo cerrado ante incertidumbre. |

Las tareas 03 y 10 son transversales; 08 depende de C12/C21/C22 sin duplicar sus dueños. Un gate opcional no implementado queda explícitamente excluido, nunca se reporta como listo. Gates de lanzamiento mínimo: Qwen real integrado, memoria durable, autorización/recuperación WORK, contrato IA 360–Kairós y alcance móvil verificado. Cualquier prueba parcial/instrumentación no reemplaza una de aceptación.
