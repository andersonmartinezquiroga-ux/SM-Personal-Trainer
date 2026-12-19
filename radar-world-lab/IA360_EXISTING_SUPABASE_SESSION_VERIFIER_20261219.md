# IA 360 — Verificador Supabase existente: evaluación de reutilización

**Hallazgo en código, no despliegue confirmado.** Archivo `kairos-web/supabase/functions/sjm_brain_hybrid_v1/index.ts`:
- Extrae `Authorization: Bearer <token>`.
- Inicializa cliente con `SUPABASE_URL` y `SUPABASE_ANON_KEY` de servidor, `persistSession:false`.
- Llama `sb.auth.getUser(bearer)`, exige `user.email` y `user.email_confirmed_at`.
- Para autorización del titular consulta `sjm_kairos_mentor_api` con el mismo bearer; una respuesta no autorizada bloquea la acción.
- No inserta órdenes de IA 360 ni demuestra que la vista privada use el mismo token. El código de función es evidencia de **patrón existente**, no de integración activa.

## Contrato de integración propuesto (solo laboratorio)
1. El frontend debe demostrar que posee una sesión Supabase auténtica de **ese mismo proyecto**, sin enviar el correo o `owner_id` como autoridad.
2. La pasarela valida el bearer server-side con `auth.getUser`; comprueba correo confirmado, titular autorizado y un mapeo de `user.id` al `RADAR_LAB_OWNER_ID` almacenado **solo en servidor**. No basta `Origin` ni el SSO de protección de Vercel.
3. El token nunca se registra ni se envía a Neon; la conexión del escritor usa exclusivamente `ia360_lab_planner_writer` y no el service role de Supabase.
4. La pasarela invoca los módulos `submit_from_verified_session` / `read_from_verified_session` con el dueño derivado, no un campo cliente.
5. 401 sesión ausente/inválida; 503 servicio de identidad no disponible; 400 payload inválido; 200/201 recibo; 404 recibo inexistente. Nunca reenvío automático tras un 503.
6. Mantener tareas nuevas en estado que requiera aprobación; no activar ejecuciones externas por esta integración.

**Bloqueo comprobable:** falta demostrar que el despliegue privado IA 360 obtiene una sesión de ese proyecto Supabase, identificar la autorización de titular compatible y comprobar el mapeo a dueño de Neon. No configurar credenciales, crear rutas públicas ni alterar producción hasta completar ese punto.
