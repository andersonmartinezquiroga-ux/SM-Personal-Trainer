# WORK — comprobante sintético persistido en Neon real (2026-12-16)

Plan de la organización verificado por API: `free`. Proyecto de laboratorio ya existente; se creó una rama hija no predeterminada y una base dedicada `ia360_render_pilot`, sin tocar la rama principal, Render ni Supabase. Los identificadores de infraestructura y secretos se excluyen de este repositorio público. No se introdujeron datos de titular ni se ejecutaron órdenes reales.

## Reproducción

Usar exclusivamente la base aislada y la conexión autorizada. Esta prueba inicial presupone tabla vacía. Ejecutar en una transacción:

```sql
CREATE TABLE IF NOT EXISTS render_kairos_diagnostic (slot SMALLINT PRIMARY KEY CHECK(slot=1), identity TEXT NOT NULL UNIQUE, expires_at BIGINT NOT NULL,state TEXT NOT NULL CHECK(state IN ('accepted','running','complete','uncertain')), result TEXT, receipt TEXT, CHECK((state='complete')=(result IS NOT NULL AND receipt IS NOT NULL)));
INSERT INTO render_kairos_diagnostic(slot,identity,expires_at,state,result,receipt) VALUES(1,'kairos-4d10c54205f859d2923234aaed46895e5c27519afb150185',1,'complete','{"sourceIntegrity":"passed","original":{"fingerprint":"f16d05ec6b29248d2c61adb1e9263f78e4f7bace1b955014a2d17872cfe4064d","targetSha256":"41cf6794ba4200b839c53531555f0f3998df4cbb01a4d5cb0b94e3ca5e23947d"},"checks":[{"name":"ia360","reachable":false,"status":null},{"name":"kairos","reachable":true,"status":401},{"name":"pilot","reachable":true,"status":200}],"dispatchAuthorized":false}','8bb846e3483008eae82b9ab0e7c5ed55388890e5965c5b034645c6c5a45a198e') ON CONFLICT DO NOTHING RETURNING identity,receipt;
INSERT INTO render_kairos_diagnostic(slot,identity,expires_at,state,result,receipt) VALUES(1,'kairos-4d10c54205f859d2923234aaed46895e5c27519afb150185',1,'complete','{"sourceIntegrity":"passed","original":{"fingerprint":"f16d05ec6b29248d2c61adb1e9263f78e4f7bace1b955014a2d17872cfe4064d","targetSha256":"41cf6794ba4200b839c53531555f0f3998df4cbb01a4d5cb0b94e3ca5e23947d"},"checks":[{"name":"ia360","reachable":false,"status":null},{"name":"kairos","reachable":true,"status":401},{"name":"pilot","reachable":true,"status":200}],"dispatchAuthorized":false}','8bb846e3483008eae82b9ab0e7c5ed55388890e5965c5b034645c6c5a45a198e') ON CONFLICT DO NOTHING RETURNING identity,receipt;
SELECT count(*)::int AS rows FROM render_kairos_diagnostic;
```

Resultado real: DDL correcta; primera inserción 1 fila; segunda inserción 0 filas; total 1. Después del commit, una llamada independiente a la API SQL de Neon ejecutó:

```sql
SELECT identity, expires_at, state, result, receipt,
  encode(sha256(convert_to('["render-kairos-v1",' || to_json(identity)::text || ',' || to_json(result)::text || ']','UTF8')),'hex') = receipt AS receipt_verified
FROM render_kairos_diagnostic WHERE slot=1;
```

Resultado: identidad `kairos-4d10c54205f859d2923234aaed46895e5c27519afb150185`; estado complete; expires_at=1 (autorización sintética ya vencida); huella `8bb846e3483008eae82b9ab0e7c5ed55388890e5965c5b034645c6c5a45a198e`; receipt_verified=true y contenido exacto al fixture original. Es almacenamiento remoto real, no SQLite. No implica prueba real de Kairós ni que el preview IA 360 esté conectado.

## Siguiente paso único

La rama aislada solo dispone de `neondb_owner`, que no debe configurarse en el lector. Hace falta autorizar un rol exclusivo de lectura con CONNECT a la base de laboratorio y SELECT únicamente en esta tabla, sin ampliar permisos existentes ni compartir su secreto; luego configurar el adaptador privado en un preview aislado y verificar el GET autorizado con la misma huella, sin reenvío. No habilitar facturación. No modificar producción ni el piloto Render activo. No usar credenciales de propietario.
