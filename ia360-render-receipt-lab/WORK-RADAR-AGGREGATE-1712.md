# WORK – conexión de conteos Radar (17-dic-2026)

Las dos fuentes autorizadas de Airtable se consultaron por operaciones de agregación, no descarga de fichas ni clientes. Se guardó exclusivamente un resumen de conteos (sin filas individuales, nombres, correos, enlaces ni pruebas privadas) en una tabla nueva de la rama Neon de laboratorio no predeterminada. Ninguna modificación a Airtable, Supabase, producción, operaciones Radar o Kairós. Los datos reales y sus huellas se mantienen en Neon privado, no en el repositorio.

## Persistencia comprobada

```sql
CREATE TABLE IF NOT EXISTS public.radar_aggregate_snapshot_lab (
 snapshot_sha256 text PRIMARY KEY CHECK(snapshot_sha256 ~ '^[0-9a-f]{64}$'),
 captured_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 payload text NOT NULL CHECK(octet_length(payload)<=16384),
 CHECK(encode(sha256(convert_to(payload,'UTF8')),'hex')=snapshot_sha256)
);
-- Insertar JSON canónico validado, usando digest del payload como PK.
-- INSERT ... ON CONFLICT DO NOTHING RETURNING snapshot_sha256,captured_at
```

La primera inserción real devolvió 1 fila, una segunda idéntica devolvió 0 y el conteo de snapshots fue 1. Consulta SQL independiente posterior confirmó checksum y contenido exacto. Fecha de captura registrada; es una fotografía, no sincronización continua. Supabase aún reportó 100% de fallas en las 7 solicitudes evaluadas; no se reinició.

## Código candidato

`radar-aggregate.mjs` valida esquema exacto, lista permitida de estados, suma, integridad y ausencia de datos no permitidos. Solo transacción READ ONLY y una consulta, sin envío de candidaturas ni escritura. `neon-readonly.mjs` agrega ruta opcional; antes de tocar base requiere autenticación exacta OIDC de la vista privada. Desactivada por defecto. `vercel-preview/api/radar-aggregate.js` puente hacia el lector existente, verifica hash y resumen y niega producción.

```sh
cd ia360-render-receipt-lab
node --test radar-aggregate-test.mjs
node --check vercel-preview/api/radar-aggregate.js
```

Una prueba focal de HTTP loopback con pool inyectado aprobada, cero fallos. Rechaza sesión ajena, POST, ruta sin activar, huella manipulada y campos como correo. Prueba local adicional del proxy: huella correcta 200, alterada 503, producción 403 sin consulta. NO son pruebas de ruta radar desplegada. La prueba previa IA 360→Render→Neon con un comprobante sintético permanece operativa en la vista privada anterior.

## Bloqueo exacto

El rol existente solo tiene SELECT sobre el comprobante original. La solicitud de GRANT para la tabla de conteos distinta fue rechazada por revisión automática debido a la restricción previa de no modificar permisos sin autorización explícita. No se intentaron vías alternativas para eludirla. Se requiere autorización directa que identifique exclusivamente `GRANT SELECT ON TABLE public.radar_aggregate_snapshot_lab TO ia360_receipt_read` en la rama de laboratorio; ningún privilegio de escritura ni acceso a expedientes. Tras obtenerla, verificar privilegios, fijar nueva vista privada con los archivos anteriores intactos y nuevo puente, habilitar NEON_RADAR_AGGREGATE=1 solo en lector aislado, comprobar un único GET autenticado. Mantener costo cero y sin sondeo automático; no activar hasta recibir aprobación. La sincronización completa de historial y motores sigue pendiente.
