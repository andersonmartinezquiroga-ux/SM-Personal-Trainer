# Control y Súpercerebro · Entrega de WORK

14 de diciembre de 2026. Rama lab/sjm-ops40-work-despacho-20261214 sobre 2cd6d1b. Sin despliegue, permisos nuevos ni mensajes enviados a auxiliares originales.

[Prueba PostgreSQL 49355098709](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49355098709/job/151886636852) en 4012830863435095d921fe025dffddc1a9f5b2ee. Las cinco pruebas pasaron. El motor PostgreSQL era real y desechable. Las órdenes, el remitente, las respuestas de admisión y el registro del proveedor eran sintéticos. Dos invocaciones simultáneas para la misma orden produjeron una sola llamada al remitente. Otra orden con respuesta perdida quedó retenida sin reenviar tras abrir otra conexión.

## Integración pendiente en el anfitrión privado

El módulo work-control-dispatch.mjs reutiliza las tres consultas de Control de 0bd726f. dispatchHeldOnce recibe exclusivamente un adaptador interno. El navegador no elige destinatario ni orden.

- authorizeOne debe obtener la única orden autenticada y aprobada, el puesto existente y su hilo del registro privado. Debe excluir otras órdenes simultáneas del piloto y aplicar la política de costo y pausa. La reserva SQL limita intentos por orden, no entre órdenes distintas.
- db.query debe confirmar la transacción antes de devolver los datos. confirmReservation debe verificar en otra lectura la reserva persistente, la autorización actual y el límite global del piloto.
- sendOnce debe usar el canal nativo de Control una sola vez, sin reintentos. Debe asociar la respuesta auténtica del proveedor a la misma llamada, orden, hilo e intento. Este canal no está disponible en la sesión de WORK.
- storeAdmission debe validar y conservar en privado el comprobante original y devolver la misma huella que usa el lector. Sin vínculo seguro no se admite el resultado.
- El anfitrión debe limitar también el tiempo de las llamadas de base de datos y almacenamiento. El temporizador del módulo cubre el envío. Si el proceso se interrumpe después de reservar, conservar el intento y consultar únicamente la evidencia original.

Una admisión enlazada no acredita ejecución. Mantener el estado retenido hasta que el lector independiente y Súpercerebro verifiquen el turno, documento y respuesta al dueño. Para retirar el candidato conservar la revisión anterior, sin liberar reservas ni repetir órdenes.
