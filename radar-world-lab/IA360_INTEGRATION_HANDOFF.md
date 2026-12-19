# IA 360 — contrato de integración segura (laboratorio)

Estado: adaptadores de Python probados por CI, **sin ruta HTTP pública ni integración móvil verificada**.

## Flujo de órdenes
1. La puerta de enlace existente autentica la sesión y obtiene `session_owner` del servidor; nunca lo acepta del cuerpo HTTP.
2. Antes de crear una orden, exige que `session_owner == configured_lab_owner` del trabajador aislado. Si no coincide, responde 403 y **no inserta**.
3. Solo para Radar en laboratorio, valida `specialist`, `intent` e `idempotency_key` con `prepare_task`.
4. Una identidad **separada**, limitada a insertar columnas de la cola y leer `id,owner_id,idempotency_hash`, ejecuta `enqueue_authenticated`. No reutilizar credenciales del lector ni del trabajador Render.
5. La respuesta contiene un UUID opaco; el cliente lo puede conservar para recuperar la orden. No almacenar cadenas de conexión ni credenciales en Motorola.

## Recuperación al reabrir
1. El cliente realiza solo GET con el UUID (`prepare_resume_request`).
2. El servidor vuelve a autenticar y deriva `session_owner`; consulta `read_authenticated_receipt` con propietario filtrado.
3. Si la sesión expiró, 401 sin borrar el UUID local; si el servicio está indisponible, 503 sin reenvío; si el UUID pertenece a otro propietario, respuesta `not_found`.
4. `present_receipt` muestra pendiente/aprobación/completada/error. Nunca cambia estado ni reenvía la orden.
5. La tarea `needs_approval` no autoriza ninguna postulación ni operación externa.

## Bloqueos actuales
- No hay permiso para crear credenciales nuevas ni ampliar privilegios: la inserción autenticada **no se activa**.
- La identidad real de sesión de IA 360 y la del trabajador de laboratorio deben coincidir o necesitarán un mapeo autenticado explícito; no falsificar la identidad.
- No modificar el lector Neon existente de solo lectura ni el ejecutor Playwright con acciones sensibles.
- La prueba end-to-end desde Motorola (cerrar/reabrir y recuperar recibo) sigue pendiente.
- Render gratuito puede suspenderse: no afirmar ejecución permanente.

## Aceptación mínima pendiente
Prueba con sesión auténtica: crear orden una vez, repetir la misma clave sin duplicar, cerrar/reabrir, consultar el mismo UUID, probar sesión caducada y otro usuario, confirmar que no hubo acciones externas y que Neon conserva el recibo. Registrar IDs de ejecución y capturas de prueba sin secretos.
