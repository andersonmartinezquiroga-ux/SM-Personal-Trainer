# Bloqueo de autenticación confirmado — 2026-12-19

Inspección SQL de solo lectura en Neon `polished-wave-08652827`, rama de laboratorio `br-long-poetry-aw1aojd0`:

```sql
SELECT rolname, rolcanlogin, rolvaliduntil
FROM pg_roles
WHERE rolname IN ('ia360_lab_planner_writer','ia360_radar_worker_lab_1812');
```

- `ia360_lab_planner_writer`: `rolcanlogin=true`, `rolvaliduntil=2026-12-17 01:41:22.049 UTC` (**vencido** al 19 de diciembre).
- `ia360_radar_worker_lab_1812`: `rolcanlogin=true`, `rolvaliduntil=NULL` (sin caducidad registrada; no tiene permiso de ingreso de tareas).
- El permiso INSERT restringido a siete columnas ya está concedido a `ia360_lab_planner_writer`.
- Intentar conectar con `role_name=ia360_lab_planner_writer` mediante Neon devolvió `missing authentication credentials: required password`. La fecha vencida es un bloqueo adicional comprobado, no una explicación única del error de credenciales.
- Render `srv-dciomjifngtc73ec8ing` tiene `RADAR_LAB_DATABASE_URL` configurado; no se conocen su valor ni el rol efectivo.
- Render `srv-dchif68u01pc73b4ttp0` tiene `DATABASE_URL` configurado para el lector. No reutilizar como escritor.

Acción necesaria, con aprobación explícita independiente: renovar la vigencia del rol `ia360_lab_planner_writer` **solo en la rama de laboratorio** (sin cambiar contraseña ni crear credenciales), y verificar que la pasarela tenga acceso autorizado a una conexión existente de ese rol y a sesión real del titular.

No ejecutar automáticamente ALTER ROLE ni desplegar una ruta sin autenticación.
