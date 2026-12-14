# SJM360 CLOUD — reparación de transporte HTTP

## Incidente y corrección
La ejecución del SIGA existente devolvió dispatch_failed SQLSTATE 23505. El transporte tiene unicidad sobre request_id y los identificadores de transporte históricos llegaban a 6900; la secuencia net.http_request_queue_id_seq registraba 36, cache 1, incremental, sin ciclo. Se inspeccionaron máximos en 16 referencias numéricas de solicitudes HTTP conocidas y cola net vacía; máximo observado 6900. Se avanzó la secuencia a 100000 (sin borrar ni renumerar registros, sin editar cron, sin modificar permisos). Se confirmó la lectura posterior de last_value. No volver a ejecutar setval con un valor fijo en otra ocasión: verificar primero el máximo y el estado actual. No reducir la secuencia.

## Validación real
El despachador existente c360_external_pulse_dispatch_v1 aceptó el pulso actual y devolvió status=dispatched, request_id=100001, submission=false. Se comprobó su persistencia con state=waiting y dispatched_at=2026-12-14T03:52:35.593834Z. Esto prueba el arreglo de la colisión y el despacho, no la recepción del ejecutor ni la lectura externa. El recolector existente verifica el contrato de acuse; mantenerlo intacto. No reintentar manualmente una solicitud en vuelo.

## Límites
El último ciclo de orquestación registró 8 módulos internos sin fallos; los 23 slots adicionales de Radar están habilitados, no demuestra 42 ejecutores simultáneos. La infraestructura anterior no registraba nuevas finalizaciones de esos slots en 24 h. La IA en nube requiere diagnóstico con sesión de propietario y verificación de coste. No se publica información de expedientes ni credenciales. Botones originales no modificados.
