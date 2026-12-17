# WORK — Render → Neon, prueba real de nube (16-dic-2026 Colombia)

Autorización directa de Samuel para Render gratuito y acceso limitado. Verificación visual de su workspace: Hobby; sin tarjeta; total acumulado y proyectado $0 USD; 300.5/750 horas, 38 MB/5 GB, 14/500 minutos de compilación, 4/25 servicios antes del despliegue. Se creó únicamente el lector separado `sjm-ia360-neon-reader-1612`, plan free, autodistribución desactivada, región Virginia, con la rama de Work. El piloto previo de Render no se tocó. Ninguna credencial en GitHub.

## Resultado real

Servicio: https://sjm-ia360-neon-reader-1612.onrender.com ; revisión de código `35fafb2bc565577a735e42314a27b202a0971b71`; despliegue en estado live. Registro de ejecución del 2026-12-17 00:07:15 UTC (16-dic 19:07 Bogotá):

```json
{"event":"neon_synthetic_readback","verified":true,"identity":"kairos-4d10c54205f859d2923234aaed46895e5c27519afb150185","receipt":"8bb846e3483008eae82b9ab0e7c5ed55388890e5965c5b034645c6c5a45a198e"}
```

Este registro se emite tras leer la fila real mediante el rol exclusivo `ia360_receipt_read`, en una transacción de solo lectura y comprobar ambas huellas. Se configuró TLS con verificación de host y certificado, una conexión, sin escrituras, sin polling. El proceso realiza una lectura sintética al arrancar (también tras un arranque en frío), no cada health check. La identidad de fixture está anclada a un único comprobante y no modifica identidad/autorización real del preview.

Comprobación externa en navegador:
- GET /healthz: `{"status":"process_ready","storage":"unverified","mode":"read_only"}` (es salud de proceso, no debe confundirse con prueba DB; el registro anterior sí corresponde a prueba DB).
- GET /api/kairos-diagnostic sin credencial: `{"state":"denied"}`. No se hizo POST ni orden real.
- La autenticación de Vercel usa el contrato OIDC actual y el deployment lector exacto. Render fue configurado para el último preview listo de IA 360 que existía al preparar el despliegue; Control debe volver a fijar el ID del nuevo preview una vez que integre el proxy. No aceptar tokens de otras vistas ni eliminar protección.

## Única integración pendiente, lista para Control

`vercel-preview/api/neon-receipt.js` contiene el proxy listo para copiar como `api/neon-receipt.js` al siguiente preview protegido de IA 360, sin modificar interfaz ni acceder a producción. Solo GET y preview; espera token OIDC Vercel, no reintenta y nunca envía una credencial de Neon al navegador. Valida ID, huella y resultado exacto del fixture; devuelve 403/503 en vez de éxito falso. Prueba focal local con fetch inyectado: comprobante correcto 200, huella alterada 503, producción 403 sin acceso remoto. No afirma todavía HTTP real Vercel→Render.

En ese preview, fijar en el lector Render `KAIROS_VERCEL_DEPLOYMENT_ID` al ID exacto de la vista y comprobar UNA consulta `GET /api/neon-receipt` desde la sesión autorizada. Debe devolver state=complete y la huella anterior. Si el servicio gratuito duerme, puede tardar en despertar y el proxy fallará cerrado mientras tanto; no reenvía órdenes. No promover production ni activar proveedores de pago. No se ha migrado el histórico de Supabase ni sincronizado el motor de IA: eso requiere fuentes verificadas, no ocurre automáticamente.

Las horas gratuitas de Render se comparten y Neon tiene cuota propia. No mantener servicios despiertos mediante ping o tareas programadas. No se constató facturación posterior al despliegue, pero no se añadieron tarjeta o planes de pago.
