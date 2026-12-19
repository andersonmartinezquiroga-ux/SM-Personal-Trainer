# IA 360 — Evidencia de identidad en Vercel y bloqueo de intake (2026-12-19)

## Evidencia verificada
- Proyecto Vercel `prj_yiQPYC6NPxThiOyExjEwcuIbb83U`: `ssoProtection.enabled=true`, `deploymentType=preview`. Protege el acceso al despliegue; **no es evidencia de una sesión personal verificada por la API de IA 360**.
- Despliegue privado `dpl_H3LsxtjYNf919MRjKPVmnwTbSMjz`: funciones `brain`, `chat`, `ecosystem-health`, `research`, `status`; no se identificó ruta de intake ni de recuperación de recibos.
- `src/api/brain.js` valida `Origin` contra dos hosts fijos y no incluye el host del despliegue privado citado. `Origin` **no autentica al titular**; no reutilizar su comprobación para permitir escrituras.
- `src/vercel.json` contiene cabeceras de seguridad y una reescritura de `/ecosistema`; no declara verificador de sesión de usuario.
- El módulo de laboratorio `ia360_private_session_boundary.py` admite un `verify_session(request)` inyectado por un servidor confiable, pero **no implementa ni inventa ese verificador**. GitHub Actions #150 pasó.

## Bloqueo exacto para la prueba completa
Se necesita una pasarela server-side en un entorno privado de laboratorio que:
1. Verifique un token/cookie real con un proveedor de identidad autorizado, incluyendo firma, audiencia, emisor, caducidad y sujeto, **sin confiar en cabeceras de identidad proporcionadas por el cliente**.
2. Derive `verified_session_owner` del sujeto validado y lo asocie con `RADAR_LAB_OWNER_ID` en servidor; no se debe adivinar la asociación.
3. Use exclusivamente el rol `ia360_lab_planner_writer` con permisos de columnas existentes en Neon laboratorio; no exponer URL de conexión al navegador.
4. Ejecute `submit_from_verified_session` y `read_from_verified_session`, conservando idempotencia y recibos. No ejecutar tareas con aprobación pendiente.
5. Pruebe 401 (sin sesión), 403/401 (otro propietario), 503 (dependencia indisponible), inserción sintética y lectura posterior sin duplicado. Registrar ID/acuse únicamente si existen.

**No ejecutar despliegue público ni configurar nuevas credenciales por inferencia.** No se requiere ampliar permisos de Neon. Próximo trabajo: localizar en la infraestructura existente el verificador real de identidad de usuario y su mapeo al dueño del laboratorio; si no existe, solicitar autorización específica del mecanismo, sin sustituirlo por SSO de Vercel.
