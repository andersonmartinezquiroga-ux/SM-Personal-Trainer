# Dictamen de ruta privada y escritor de IA 360 — 2026-12-19

## Alcance de la inspección (sin escrituras)
- Vercel preview vigente: `dpl_H3LsxtjYNf919MRjKPVmnwTbSMjz`, URL `https://sjm-ia-360-privado-5nj01rjvb-sjm-pruebas.vercel.app/`. Árbol completo reportado: 77 archivos; funciones desplegadas `/api/brain`, `/api/chat`, `/api/ecosystem-health`, `/api/research`, `/api/status`. **No aparece función dedicada a ingreso de órdenes en este árbol**. `src/ia360-recovery-v2.js` se refiere a recuperación de una pregunta de conversación, no a comprobantes de tareas persistentes. El código `src/api/brain.js` mantiene lista de orígenes que no incluye el host de preview vigente; esto requiere prueba HTTP autenticada para confirmar impacto.
- Render `srv-dciomjifngtc73ec8ing`: último deploy `dep-dcioq6kipgvc73a8tvq0` del commit `1b037c7eeb6eeb88d68b1bb7fbfd61a896d26a07`, estado `live`. `render_worker_server.py` expone solo `GET /healthz`; el worker **consume** cola por sondeo, no recibe órdenes HTTP.
- El lector Render `srv-dchif68u01pc73b4ttp0` valida OIDC de despliegue Vercel, no la sesión personal del titular; no se puede utilizar esa identidad como `verified_session_owner`.
- Neon laboratorio `polished-wave-08652827` rama `br-long-poetry-aw1aojd0`, tabla `public.ia360_superbrain_tasks_lab`. Los roles restringidos `ia360_lab_planner_writer` y `ia360_radar_worker_lab_1812` tienen SELECT y UPDATE, pero no INSERT. Roles `neondb_owner`, `cloud_admin`, `neon_service` tienen INSERT, **no son credenciales de aplicación de mínimo privilegio ni están autorizados para este flujo**.

## Autorización concreta que falta
**Servicio que la necesita:** una pasarela privada de recepción de órdenes de IA 360, existente y auditada (no el worker Render de sondeo ni el lector de Radar). Debe verificar la sesión real del usuario, derivar `owner_id` en el servidor, validar el payload, generar `id` con `gen_random_uuid()` y registrar una orden idempotente.

**Tabla:** `public.ia360_superbrain_tasks_lab` en la rama Neon de laboratorio exclusivamente.

**Columnas que escribe el INSERT parametrizado actual:**
`id`, `owner_id`, `idempotency_hash`, `intent`, `specialist`, `approval_required`, `status`.

**Valores:** `id=gen_random_uuid()`, `owner_id=identidad verificada de sesión`, `idempotency_hash=SHA256(owner_id|idempotency_key)`, `intent=texto sintético validado`, `specialist='radar'`, `approval_required=true`, `status='queued'`. Restricción única `(owner_id,idempotency_hash)`; `ON CONFLICT DO NOTHING RETURNING id` y lectura por propietario si ya existe. No se requieren INSERT/UPDATE/DELETE en otras tablas ni permisos de propietario.

**Permiso mínimo pendiente:** `INSERT` limitado a las columnas anteriores, sobre esa única tabla y solo para un rol de aplicación de laboratorio **ya autorizado**. Además, para obtener el ID existente en caso de conflicto y recuperar recibos, `SELECT` restringido por propietario sobre `id`, `owner_id`, `idempotency_hash`, `status`, `attempt_count`, `lease_token`, `result_ref`, `error_code`. La restricción por propietario debe aplicarse en pasarela y, preferiblemente, mediante política de base de datos revisada. La capacidad de `INSERT` por columnas debe verificarse contra el diseño real de permisos y políticas antes de activar el servicio.

**No basta con conceder INSERT**: falta identificar y verificar una pasarela que autentique al titular y conecte a ese rol mínimo. No crear credenciales, no conceder permisos, no cambiar producción sin autorización explícita.

## Estado del ensayo solicitado
**No ejecutado**. No hay ID, hora final, comprobante ni enlace de ensayo extremo a extremo que puedan presentarse legítimamente. La prueba local previa no se repitió ni se contó como nube. La lectura de Radar no se contó como búsqueda autónoma.
