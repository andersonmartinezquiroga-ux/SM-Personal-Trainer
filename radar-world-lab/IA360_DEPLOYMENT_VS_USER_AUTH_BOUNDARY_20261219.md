# IA 360 — frontera de autenticación y servicios existentes (19-dic-2026)

## Evidencia verificada
- GitHub Actions #107 (`50497163891`) completó con `success`.
- Render `sjm-ia360-radar-worker-lab` (`srv-dciomjifngtc73ec8ing`): plan **free**, rama `lab/ia360-work-autonomo-1812`, autoDeploy **off**, `radar-world-lab/render_worker_server.py` inicia un hilo de sondeo y expone solamente `GET /healthz`. No hay endpoint HTTP que inicie ejecuciones.
- Render `sjm-ia360-neon-reader-1612` (`srv-dchif68u01pc73b4ttp0`): plan **free**, rama `lab/sjm-work-neon-readonly-20261216`, autoDeploy **off**.
- El código existente `ia360-render-receipt-lab/auth.mjs` valida un JWT de **OIDC de despliegue Vercel preview** (issuer/audience, owner, project, deployment y firma). Esto autentica la **procedencia del despliegue**, NO identifica ni autoriza por sí solo al usuario final de IA 360. No se debe convertir esa identidad de despliegue en `verified_session_owner` sin otra comprobación independiente de sesión.
- Vercel proyecto `prj_yiQPYC6NPxThiOyExjEwcuIbb83U`: `live:false`, SSO de previews activado, despliegue privado más reciente al consultar: `dpl_H3LsxtjYNf919MRjKPVmnwTbSMjz` (`sjm-ia-360-privado-5nj01rjvb-sjm-pruebas.vercel.app`), `READY`, `target:null`. No se ha verificado el comportamiento de la app en Motorola.
- Neon laboratorio `br-long-poetry-aw1aojd0`: dos recibos `needs_approval` consultables por `ia360_radar_worker_lab_1812` (SELECT de solo lectura). No se ejecutó ninguna aprobación.

## Riesgos y siguiente integración segura
1. **No conectar el endpoint de recibos al cliente directamente usando únicamente OIDC de despliegue.** La pasarela debe verificar la sesión real del usuario, fijar el propietario desde el servidor, y nunca confiar en `owner_id` suministrado por el navegador.
2. Para recuperación: pasarela autenticada -> comprobación de propietario -> consulta de recibo con SELECT y `WHERE id = ... AND owner_id = ...` -> respuesta sin reenvío. La pasarela debe conservar los códigos 401, 400, 404, 503 y 200.
3. Para inserción: el rol restringido actual del worker no tiene INSERT; no sustituirlo por `neondb_owner`, `cloud_admin` o `neon_service`. Esperar un mecanismo existente de escritura de alcance mínimo autorizado.
4. Mantener separados los despliegues de Vercel y los commits de la rama de laboratorio; autoDeploy está apagado en ambos servicios Render. Ningún commit implica despliegue o prueba de Motorola.
5. Probar cierre y reapertura desde sesión real, no solo en pruebas sintéticas, antes de declarar aceptación integral.

**Sin cambios de producción, permisos, credenciales, despliegues o postulaciones.**
