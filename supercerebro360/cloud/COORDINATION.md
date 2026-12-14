# SJM360 CLOUD — coordinación de integración

## División de trabajo
Control: panel y botones, integración de Operaciones/Radar, validación de ejecuciones de esos módulos.
Súpercerebro: adaptador de ejecución, contrato de órdenes y comprobantes, motores y recuperación. No modificar botones ni programadores a la vez que Control.

## Contrato comprobado
- `sjm_ops.submit_command(p_instruction,p_request_key)` admite cuatro clases explícitas: estado del sistema, estado de proyectos, verificación de fuentes oficiales, organización de tareas. No acepta órdenes arbitrarias para iniciar chats.
- `command_tick` clasifica autorización de nuevo; usa bloqueo y SKIP LOCKED. El resultado de `organize_tasks` es planificación y asignación, no prueba de ejecución del navegador.
- `worker_tick` es supervisión segura; no ejecuta los trabajos que esperan un conector real.
- Radar tiene sus propias funciones con control de propietario, pausa, solicitud identificada y trabajo coalescido. Conservarlas.
- El programador activo no prueba que una tarea externa o un agente la haya ejecutado.

## Prueba inicial
Una sola orden de diagnóstico interno, id 24, solicitud `sjm360-cloud-v1-control-health-20261213`, recibida en cola original con nivel automático. No repetir ni ejecutar manualmente el despachador general; verificar el estado de esa orden y su evidencia tras el ciclo existente. No hay envío externo ni modificación de permisos, horarios o configuración.

## Regla de integración
No declarar inicio de los chats desde botones ni ejecución de los 40 auxiliares o 42 posiciones sin comprobación específica. No contratar recursos, no exponer claves, no crear colas paralelas ni publicar registros privados. Separar recibido, en cola, en ejecución, terminado con evidencia y bloqueado. Mantener una sola orden activa por identidad de trabajo. El siguiente conector del Súpercerebro deberá ejecutar una tarea acotada con recibo real; si el motor no está disponible o su coste no se acredita, bloquear explícitamente.
