# SJM 360 — Contrato de cierre IA 360 + Radar Mundial + Work autónomo

Estado: especificación inicial; NO equivale a implementación ni a prueba aprobada.
Rama: lab/ia360-work-autonomo-1812. Producción intocable sin aprobación.

## Objetivo de aceptación
Desde Motorola: abrir IA 360, iniciar sesión, escribir una orden de prueba, guardarla con ID único, cerrar la app, reabrirla, consultar su estado y resultado sin duplicados. El ejecutor cloud debe procesar una orden permitida en rama aislada, adjuntar evidencia de prueba y solicitar aprobación antes de fusionar o publicar.

## Prioridad P0: uso diario de Radar Mundial
- Chat usable con textos largos, historial persistente, letra legible, adjuntos y errores explicativos.
- Vista privada Radar: cifras y expedientes provenientes de Neon con marca temporal de lectura; nunca confundir copia con datos actuales.
- Actualización con idempotencia y acuse real; no inventar postulaciones ni respuestas.
- Control de acceso: un usuario no puede consultar recibos de otro; 401 y 503 se muestran por separado; reintentos no duplican órdenes.
- En Motorola comprobar recarga, cierre y reapertura.

## Work cloud mínimo
Estados: queued -> running -> succeeded | failed | needs_approval.
Cada tarea: task_id, owner_id, intent, created_at, updated_at, attempt_count, max_attempts, idempotency_key, branch, result_ref, error_code.
Al recuperar: arrendamiento temporal (lease), expiración, reintentos limitados y registro de eventos; nunca ejecutar dos veces una acción externa por reintento.
Acciones iniciales permitidas: inspección de repositorio, lectura de logs, creación de rama aislada, generación de parche, ejecución de pruebas sintéticas. Acciones de producción, envío externo, gasto, borrado o fusión: aprobación explícita por operación.
Credenciales solo en almacén secreto del proveedor, no en navegador ni repositorio.
El motor IA debe ser verificable y con costo total $0; sin motor disponible, devolver bloqueo y no simular ejecución.
Render Free puede suspender instancias: cola durable + reanudación verificable; no prometer ejecución ininterrumpida.

## Orden de implementación
1. Auditar código real, ramas y contratos actuales. No duplicar lo ya implementado.
2. Corregir fallo del motor/chat y probar respuesta real.
3. Integrar lectura y actualización controlada de Radar con recibos.
4. Conectar cola durable con ejecutor cloud y prueba end-to-end.
5. Integrar Kairós, enrutamiento Súpercerebro, voz y adjuntos.
6. Pruebas de seguridad, regresión Android, costos y aprobación de despliegue.

## Evidencia obligatoria por cierre
Commit, rama, despliegue privado exacto, fecha, prueba ejecutada, resultado, ID de recibo y bloqueos. READY en Vercel no equivale a prueba funcional.
