# Auditoría de conexión IA 360 — 2026-12-19

- GitHub Actions #129 (`50512659448`) terminó con `success` después de renovar la vigencia del rol de laboratorio.
- Consulta de solo lectura a Vercel proyecto `prj_yiQPYC6NPxThiOyExjEwcuIbb83U`, equipo `team_2vDxDCSDyl7zxm1Tu4M1V9AN`, con `decrypt=false`: respuesta `envs: []`, `hiddenProductionEnvCount: 0`. Esto no prueba que no existan secretos en otras configuraciones, solo que esa consulta no los devolvió.
- Render worker `srv-dciomjifngtc73ec8ing` lista `RADAR_LAB_DATABASE_URL` y `RADAR_LAB_OWNER_ID`, pero **no se inspeccionaron valores ni rol efectivo**.
- Render reader `srv-dchif68u01pc73b4ttp0` lista `DATABASE_URL`, pero su identidad de despliegue Vercel no equivale a la sesión de usuario.
- Neon `ia360_lab_planner_writer` ahora tiene vigencia hasta 2027-01-19 y permiso INSERT restringido por columna; no hay evidencia de una conexión autenticada existente accesible por el gateway.
- **No desplegar ni exponer intake público** sin sesión de usuario verificada, conexión autenticada del rol exacto, recuperación por dueño e idempotencia. No introducir contraseñas en código, logs ni GitHub.

Bloqueo: falta identificar o configurar una conexión segura **ya existente y autorizada** para el rol `ia360_lab_planner_writer` y un verificador real de sesión. Sin ello no se puede probar orden end-to-end. No se realizaron cambios de variables, credenciales, despliegues ni datos.
