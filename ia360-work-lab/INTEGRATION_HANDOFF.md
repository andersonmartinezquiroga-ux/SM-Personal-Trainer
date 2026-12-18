# SJM 360 — handoff entre cuatro especialistas (laboratorio)
Fecha: 2026-12-18 UTC. Sin cambios en producción.

## Estado verificado
- Coordinación Súpercerebro: `ia360-work-lab/` en `lab/ia360-work-autonomo-1812`; pruebas GitHub Actions de unidad aprobadas. **No es ejecución cloud.**
- Cloud: `cloud_work_lab/task_contract.py` en `lab/cloud-work-queue-20261217` define un contrato Python. **No implementa almacenamiento ni ejecución.**
- Programador IA 360: trabaja en rama independiente; integrar únicamente tras probar autenticación y estado de tareas.
- Radar: lectura restringida; **no reutilizar** `ia360_receipt_read` para escrituras ni colas.

## Incompatibilidad detectada antes de integrar
| Concepto | Súpercerebro JS | Cloud Python |
|---|---|---|
| Pendiente | queued | queued |
| En ejecución | running | leased |
| Requiere autorización | needs_approval | approval_required |
| Reintento programado | no existe | retry_wait |
| Identificador de idempotencia | SHA-256 por usuario + clave | idempotency_key |
| Protección contra trabajador antiguo | lease_owner + lease_until | fencing_token propuesto |
| Payload | intent en tabla | payload_ref |

**No mezclar directamente las tablas ni asumir compatibilidad.**
Elegir un único contrato canónico antes de conectar Render; el adaptador de compatibilidad debe ser explícito, probado y versionado. El token de cercado (fencing) es necesario para impedir que un trabajador anterior finalice un intento reclamado por otro trabajador con el mismo ID.

## Puertas de aceptación
1. Confirmar ruta real y código del ejecutor Render existente; no crear otro servicio.
2. Elegir un único esquema persistente en laboratorio con credenciales separadas del lector Radar.
3. Pruebas concurrentes: misma clave no duplica; dos workers no reclaman misma reserva; expiración y reintentos; trabajador anterior no finaliza tarea recuperada.
4. API autenticada: usuario A no ve ni aprueba órdenes de B; acciones sensibles requieren autorización específica.
5. Prueba con datos sintéticos: IA360 -> tarea -> worker -> recibo persistido -> cerrar/reabrir -> mismo recibo.
6. Entregar commit, ID de ejecución, recibo y URL privada; no afirmar terminado antes.

## Propietarios de trabajo
- Coordinador: contratos JS, pruebas de seguridad y revisión de integración.
- Cloud: infraestructura, persistencia, leasing/fencing y ejecutor Render.
- Programador: interfaz Motorola y autenticación para enviar/consultar órdenes.
- Radar: consultas autenticadas de solo lectura y trazabilidad de acuses.

Restricciones: $0 COP; ramas aisladas; sin desplegar en producción; sin nuevas credenciales; sin escribir en la tabla restringida de Radar.
