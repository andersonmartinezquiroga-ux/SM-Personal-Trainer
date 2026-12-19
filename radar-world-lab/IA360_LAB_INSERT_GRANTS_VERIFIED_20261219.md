# Verificación definitiva de privilegios de ingreso — 2026-12-19

Consulta de **solo lectura** a `information_schema.role_table_grants` y `information_schema.column_privileges` en Neon `polished-wave-08652827`, rama de laboratorio `br-long-poetry-aw1aojd0`.

Resultados explícitos:
- `ia360_lab_planner_writer`: `SELECT`, **sin INSERT**.
- `ia360_radar_worker_lab_1812`: `SELECT`, **sin INSERT**.
- `neondb_owner`: `SELECT` e `INSERT` (administrador; prohibido reutilizarlo para ingreso de órdenes).
- No hay concesión de INSERT por columna a un rol restringido de aplicación.
- El listado de roles con permisos efectivos puede incluir roles administrativos heredados, pero eso no demuestra una credencial de aplicación segura.

GitHub Actions #119, ejecución `50511757079`, pasó los tests de `ia360_lab_intake_gateway.py` en la rama aislada. **No es una prueba de extremo a extremo.**

**Conclusión:** no existe evidencia de un escritor de mínimo privilegio ya autorizado para `public.ia360_superbrain_tasks_lab`. La solución no es elevar al trabajador ni usar `neondb_owner`. El servicio de recepción privada necesita un mecanismo de sesión de usuario verificado y un permiso mínimo de INSERT en las columnas `id,owner_id,idempotency_hash,intent,specialist,approval_required,status`, más SELECT acotado para recibos/idempotencia.

No se hicieron GRANT, CREATE ROLE, despliegues, solicitudes externas ni escrituras. Sin nueva autorización no puede generarse de forma legítima un ID de prueba extremo a extremo.
