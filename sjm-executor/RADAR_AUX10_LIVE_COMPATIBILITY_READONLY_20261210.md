# Radar Mundial Auxiliar 10 — compatibilidad productiva en solo lectura

Fecha: 2026-12-10  
Rama de evidencia: \`radar-aux10-acceptance-5e75209-20261210\`  
Base de aceptación anterior: \`5e752099b2dae2824f70202a113a7d61076b1922\`

## Dictamen

**Compatibilidad de esquema y componentes desplegados: CONFIRMADA por metadatos de solo lectura.**  
**Escritura end-to-end en producción: NO EJECUTADA.**  
**Ruta de envío real: PERMANECE BLOQUEADA.**

No se llamó al escritor de producción, no se insertaron comprobantes sintéticos en Supabase, no se contactó ningún portal y no se leyó ninguna fila de postulaciones. Las comprobaciones de base de datos fueron consultas de catálogo/metadata y una consulta booleana de presencia de secreto; nunca se devolvió el valor del secreto.

## Render — servicio activo

Servicio: \`sjm-playwright-executor\`  
Rama configurada: \`sjm-executor-render\`  
AutoDeploy: \`no\`  
Deploy activo: \`dep-dcdhq6utlv9c73fa7d3g\`  
Commit activo: \`2a855aa5f30e85e9397481e424de7a8f7c621650\`

El endpoint público \`GET /healthz\` respondió:
- \`status=ready\`
- \`release_commit=2a855aa5f30e85e9397481e424de7a8f7c621650\`
- \`approved_case_count=0\`
- \`external_submission=disabled_without_exact_case_approval\`

La imagen desplegada en el commit activo incluye \`official_receipt_store.py\`; \`api_v2.py\` importa el escritor y llama a la persistencia únicamente después de una confirmación de envío validada. El Dockerfile copia el módulo al contenedor. El código mantiene el bloqueo \`C360_MOTION_LIVE_ROUTE_ENABLED=1\` y la aprobación exacta de caso como condiciones previas.

Auditoría de nombres de variables de Render (sin valores):
- \`SUBMISSION_TOKEN\`: presente.
- \`YPAI_APPROVED_CASES\`: presente; el endpoint de salud informa cero casos aprobados.
- \`C360_MOTION_LIVE_ROUTE_ENABLED\`: ausente; por tanto el valor por defecto mantiene cerrada la ruta Motion.

No se inspeccionó ni copió ningún valor secreto. Tampoco se comparó el valor de \`SUBMISSION_TOKEN\` con el valor almacenado en Vault; esa igualdad sigue sin verificarse.

## Supabase — proyecto sjm-control

Estado del proyecto: \`ACTIVE_HEALTHY\`.  
Motor: PostgreSQL 17.11.0.003.  
Migración registrada: \`20261210203628 / sjm_official_receipt_writer_v1\`.

Relaciones requeridas confirmadas:
- \`sjm_ops.cases\`
- \`sjm_ops.application_submission_claims_v1\`
- \`sjm_ops.official_application_receipts_v1\`
- \`sjm_ops.official_application_receipt_evidence_v1\`
- \`vault.decrypted_secrets\` (resuelve como relación de Vault).

Las columnas requeridas están presentes con los tipos esperados: UUID, text, timestamptz e integer. El contrato incluye \`claimed_at NOT NULL\`, estado \`receipt_verified\`, origen \`site_confirmation\`, \`gmail_message_id\` nullable y timestamps de registro con default.

Índices únicos válidos observados:
- Claim: \`case_key\`, \`application_url\`, \`claim_id\` y la identidad compuesta \`(claim_id, case_key, application_url)\`.
- Resumen de recibo: \`application_url\`, \`case_key\`, \`(case_key, application_url)\`.
- Evidencia: \`claim_id\` y \`(case_key, application_url)\`.
- Referencia del empleador: índice único parcial para \`receipt_origin='site_confirmation'\` y referencia no nula.

Los dos triggers de inmutabilidad están habilitados:
- \`official_site_receipt_immutable_v1\`
- \`official_receipt_evidence_immutable_v1\`

RLS está habilitado en las cuatro tablas operativas. La función interna es la vía privilegiada de escritura; no se concedió ejecución directa a roles públicos.

## RPC de base de datos — control de acceso

Identidad: \`public.sjm_c360_official_receipt_writer_v1(text,jsonb)\`.

Metadatos confirmados:
- Propietario: \`postgres\`.
- \`SECURITY DEFINER\`: true.
- \`search_path\`: vacío.
- Permisos del propietario para leer casos, leer/actualizar claims, leer/insertar resumen y evidencia y consultar Vault: true.
- \`service_role EXECUTE\`: true.
- \`anon EXECUTE\`: false.
- \`authenticated EXECUTE\`: false.

Inspección booleana de la definición:
- Bloqueo de la reserva con \`FOR UPDATE\`: presente.
- Verificación del digest del payload: presente.
- Rechazo de referencia asociada a otro expediente: presente.
- Escritura de la tabla de evidencia/auditoría: presente.
- Secreto de escritor con nombre esperado presente en \`vault.decrypted_secrets\`: true. Solo se consultó existencia y longitud mínima; no se leyó ni registró el valor.

## Edge Function privada

\`sjm_c360_official_receipt_writer_v1\`:
- Estado: ACTIVE.
- Versión: 1.
- \`verify_jwt=false\` en el gateway, con autenticación Bearer propia en el código.
- Exige método POST, token con longitud acotada, payload objeto y usa el RPC privado.
- Rechaza redirecciones y no reintenta cuando el resultado de escritura es incierto.
- El código desplegado de \`index.ts\` coincide byte por byte con el archivo del repositorio en el commit Render activo \`2a855aa5f30e85e9397481e424de7a8f7c621650\`.

La fuente del Edge Function requiere las variables de plataforma \`SUPABASE_URL\` y \`SUPABASE_SERVICE_ROLE_KEY\`; no se inspeccionaron valores de secretos ni se llamó a la función de escritura.

## Límites de la certificación

La evidencia confirma que el esquema, la RPC, los permisos, los índices, los triggers, el Edge Function y el cliente desplegado son compatibles por metadatos y revisión de código.

No demuestra:
- que el valor de \`SUBMISSION_TOKEN\` en Render sea idéntico al secreto de Vault;
- que el Edge Function pueda completar una escritura real de extremo a extremo en este momento;
- que un comprobante real se haya persistido después de un envío real.

No se intentó comprobar esos puntos mediante una llamada de escritura porque eso podría insertar evidencia productiva o requerir una postulación real. La ruta permanece cerrada por ausencia de \`C360_MOTION_LIVE_ROUTE_ENABLED\` y cero casos aprobados.

## Seguridad y cambios

- Consultas de base: solo SELECT de catálogo, privilegios, definiciones y presencia booleana de secreto.
- No se ejecutaron INSERT, UPDATE, DELETE, DDL, RPC de escritura ni migraciones.
- No se desplegó Render ni Supabase.
- No se tocaron \`main\`, permisos, horarios, postulaciones, portales ni candidatos reales.
- AutoDeploy de Render permanece desactivado.


## Verificación adicional de contrato de respuesta

Se comparó por catálogo la función PostgreSQL real con los campos que exige \`official_receipt_store.py\` para confirmar el readback:
- Campos de respuesta esperados: 24.
- Campos presentes en la definición de la función activa: 24.
- Campos faltantes: ninguno.

Esto confirma compatibilidad de forma entre la respuesta RPC y el cliente Python. No invocó la RPC ni produjo escrituras.
