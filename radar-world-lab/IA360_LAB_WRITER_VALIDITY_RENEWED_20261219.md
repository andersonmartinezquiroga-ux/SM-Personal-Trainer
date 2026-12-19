# Renovación de vigencia autorizada — 2026-12-19

El titular autorizó expresamente renovar **solo** la vigencia de `ia360_lab_planner_writer` en Neon laboratorio.

Ejecutado en proyecto `polished-wave-08652827`, rama `br-long-poetry-aw1aojd0`:

```sql
ALTER ROLE ia360_lab_planner_writer VALID UNTIL '2027-01-19 23:59:59+00';
```

Verificación posterior `pg_roles`: `rolvaliduntil=2027-01-19T23:59:59.000Z`, `rolcanlogin=true`.

No se cambiaron contraseña, credenciales, GRANT, tablas, despliegues ni servicios. La renovación no demuestra que el gateway posea conexión válida o una sesión de titular. No se envió orden sintética.
