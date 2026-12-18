# IA 360 SJM — laboratorio de ejecución autónoma (NO DESPLEGADO)

## Evidencia y alcance
- Neon: proyecto `sjm-ia360-comprobantes-lab`, rama `lab-kairos-admission-1612`. Tabla `public.ia360_superbrain_tasks_lab` e índice de cola creados y verificados. La prueba sintética insertó, leyó y eliminó una fila; consulta posterior mostró cero tareas.
- Código en `ia360-work-lab/`: cola PostgreSQL, worker acotado, identidad única por intento, renovación de lease y scheduler serializado de 60 segundos. CI usa mocks: no constituye una prueba de worker conectado a Neon.
- Render existente: `sjm-playwright-executor` (plan free) NO está conectado al nuevo worker. No modificar su rama ni desplegar sin revisar las integraciones de otros especialistas.
- No hay ejecución automática activa ni garantía 24/7; el plan free puede suspenderse. Los intervalos solo corren mientras el host mantenga vivo el proceso.

## Pasos de aceptación pendientes
1. Identificar un servicio de laboratorio existente con runtime Node.js y capacidad para ejecutar el módulo, sin duplicar infraestructura ni alterar producción.
2. Verificar autorización específica y acceso de escritura SOLO a la tabla de cola de la rama Neon de laboratorio. La credencial restringida `ia360_receipt_read` es SELECT de Radar y NO sirve para este worker. No crear ni copiar secretos al repositorio.
3. En el servidor autorizado, proporcionar `IA360_SUPERBRAIN_LAB_DATABASE_URL` mediante secret manager y `IA360_SUPERBRAIN_LAB_BRANCH=lab-kairos-admission-1612`. Confirmar identidad REAL de rama: el nombre de la variable es una salvaguarda declarativa, no verifica por sí solo que la URL apunte a esa rama.
4. Instalar dependencia `pg` en el entorno Node autorizado, con versión fijada y lockfile. No hacerlo en producción.
5. Probar SELECT, INSERT, claim, heartbeat, finish y lectura de recibo con una tarea sintética, y limpiar únicamente esa tarea.
6. Integrar handlers explícitos con acuse persistido, bloqueo de operaciones sensibles y control de propiedad. No ejecutar postulaciones externas sin autorización.
7. Habilitar scheduler en servicio de laboratorio tras comprobar costos y límites. Medir comportamiento tras reinicio, suspensión y reanudación.
8. Probar aislamiento de usuario, no duplicación y persistencia tras cerrar Motorola. Solo entonces anunciar activación.

## Límites importantes
- El scheduler de un minuto no mantiene despierto a Render Free.
- `runLabWorkerTick` no incluye heartbeat periódico para tareas largas; renovar el lease requiere integración adicional con el handler. Un lease vencido se marca `failed` con `LEASE_EXPIRED_REVIEW`, sin reintentos automáticos que dupliquen acciones.
- No ejecutar SQL de cola con la cuenta de lectura de Radar ni cambiar permisos existentes.
- Mantener producción, permisos, servicios pagos y postulaciones externas intactos.
