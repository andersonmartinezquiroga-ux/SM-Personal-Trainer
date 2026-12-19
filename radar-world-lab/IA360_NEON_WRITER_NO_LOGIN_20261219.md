# Diagnóstico autenticación de roles Neon — 2026-12-19

Consultas de solo lectura a Neon, proyecto `polished-wave-08652827`, rama `br-long-poetry-aw1aojd0`:

`get_postgres_role(ia360_lab_planner_writer)` devolvió `authentication_method: no_login`. `list_postgres_roles` confirmó:
- `neondb_owner`: `password` (administrativo, prohibido como pasarela).
- `ia360_lab_planner_writer`: `no_login` (sin credencial de contraseña de conexión).
- `ia360_radar_worker_lab_1812`: `password` (trabajador; no debe convertirse en escritor).

El SQL `pg_roles` mostraba `rolcanlogin=true` y la vigencia fue renovada hasta 2027-01-19. Son atributos distintos: **la vigencia y el GRANT no generan autenticación de conexión**.

No existe un escritor de aplicación con contraseña verificada. No ejecutar RESET PASSWORD, CREATE ROLE, GRANT adicional ni cambiar método de autenticación sin aprobación concreta. El siguiente paso requiere decisión de arquitectura: provisión controlada de credencial restringida del escritor y su almacenamiento en el gateway privado, o mecanismo existente de delegación autenticada debidamente comprobado; adicionalmente verificar sesión del titular. Sin ello no es posible la prueba de extremo a extremo.

No hubo mutaciones, despliegues ni órdenes.
