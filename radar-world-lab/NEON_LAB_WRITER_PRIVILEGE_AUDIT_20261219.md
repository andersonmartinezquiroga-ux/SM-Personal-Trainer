# Verificación de permisos reales — Neon laboratorio — 2026-12-19

Rama: `br-long-poetry-aw1aojd0` del proyecto `polished-wave-08652827`.
Consulta de solo lectura ejecutada como `neondb_owner`; no se modificaron roles, tablas ni producción.

| Rol existente | SELECT cola | INSERT cola | UPDATE cola |
| --- | --- | --- | --- |
| ia360_lab_planner_writer | Sí | **No** | Sí |
| ia360_radar_worker_lab_1812 | Sí | **No** | Sí |
| cloud_admin | Sí | Sí | Sí |
| neon_service | Sí | Sí | Sí |
| neondb_owner | Sí | Sí | Sí |

La existencia de permisos administrativos **no autoriza** utilizar esas credenciales en una aplicación o endpoint. El nuevo preflight `ia360_writer_preflight.py` verifica los permisos efectivos del rol conectado sin modificar nada.

**Bloqueo:** no se ha identificado un rol de aplicación de alcance mínimo, ya autorizado y con credenciales accesibles, que pueda ejecutar `INSERT` en `public.ia360_superbrain_tasks_lab`. No crear roles, no conceder permisos, no reutilizar `neondb_owner` o `cloud_admin` para el gateway.

**Camino seguro:** mantener el ejecutor Render existente con permisos restringidos, desarrollar recuperación autenticada de recibos mediante lectura y probar el contrato extremo a extremo con sesión verificada. El ingreso de órdenes queda detenido hasta contar con un mecanismo de escritura mínimo autorizado.

**Evidencia:** consulta `pg_roles` + `has_table_privilege` ejecutada directamente sobre la rama de laboratorio el 19 de diciembre de 2026. GitHub Actions #104: éxito para las pruebas offline de preflight.
