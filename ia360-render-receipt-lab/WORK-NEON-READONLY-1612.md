# WORK · Conexión alternativa Neon · 16-dic-2026

**No sustituye la base principal ni el motor de IA.** Supabase sjm-control sigue sin responder después de reinicio rápido y completo; comprobación posterior: ECONNREFUSED puerto 5432, aunque el estado de gestión es ACTIVE_HEALTHY. No se volvió a reiniciar. Control está gestionando su propio Neon; este candidato no crea cuentas, bases, contraseñas ni despliegues.

## Qué se corrige

El arranque original de ia360-render-receipt-lab/server.mjs rechazaba todo host externo en Render. Ahora existe una salida explícita y aislada, PILOT_STORAGE=neon-readonly, que reutiliza el comprobante de Kairós, la identidad/huella del archivo de continuidad y la autenticación de preview ya existente. El comportamiento Render anterior no se cambia. No hay admisión, ejecución, cola paralela, DDL, escritura, sincronización de expedientes, ni health check que consulte la base. GET autenticado de /api/kairos-diagnostic devuelve el mismo contrato {state,id,result,receipt} solo tras comprobar ambas huellas. POST devuelve 405, credenciales ajenas 403 y fallo/ausencia 503; /healthz indica proceso vivo, almacenamiento sin verificar. Se exige transacción BEGIN READ ONLY y se descarta conexión ante incertidumbre.

## Configuración de Control (solo entorno privado de prueba separado)

```
PILOT_STORAGE=neon-readonly
PILOT_ISOLATED=1
PILOT_NEON_READONLY=1
DATABASE_URL=<URL de base aislada, inyectada como secreto del servidor existente>
NEON_PILOT_HOST=<host exacto ep-...neon.tech confirmado por Control>
NEON_PILOT_ROLE=<rol limitado a SELECT de la tabla del comprobante>
NEON_ORIGINAL_DEPLOYMENT_ID=<deployment original, conserva la identidad>
KAIROS_VERCEL_DEPLOYMENT_ID=<preview lector expresamente autorizado>
NEON_RECEIPT_SHA256=<comprobante original anclado>
NEON_ARCHIVE_SHA256=<huella de archivo anclada por separado>
```

Mantener las variables VERCEL_TEAM_ID, VERCEL_PROJECT_ID, VERCEL_TEAM_SLUG, VERCEL_PROJECT_NAME, VERCEL_ISSUER_MODE y autenticación existente del piloto. No exportar contraseñas o anclas reales al repositorio ni al cliente. El destino debe llamarse ia360_render_pilot, tener exclusivamente el comprobante completado restaurado con el candidato previo, y un rol realmente de lectura sobre esa tabla. La URL debe usar sslmode=require o verify-full; se configuran campos discretos, puerto 5432, TLS con verificación de certificado/host, máximo una conexión, timeouts y channel binding habilitado cuando está disponible. No se garantiza channel binding obligatorio para todos los servidores/controladores. Si el proyecto de Neon de Control no tiene cuota gratuita disponible, detener. No crear otro.

```sh
cd ia360-render-receipt-lab
node --check server.mjs
node --test neon-readonly-test.mjs
# Una vez provisto y restaurado el destino aislado por Control:
# node server.mjs
```

## Evidencia nueva

Node 24.24.0; prueba focalizada aprobada, una prueba y cero fallos. HTTP real de loopback, almacén SQLite local real con fila sintética, adaptador de transacción pg inyectado (NO PostgreSQL/Neon remoto). Verifica configuración TLS/pin de host y base, rechazo de parámetros inseguros, POST sin abrir conexión, rechazo de lector ajeno, la misma fila y comprobante, y 503 ante desconexión. Comprobación de sintaxis del servidor editado. No se ejecutaron diagnósticos anteriores.

```json
{"identity":"kairos-4d10c54205f859d2923234aaed46895e5c27519afb150185","receipt":"8bb846e3483008eae82b9ab0e7c5ed55388890e5965c5b034645c6c5a45a198e","archiveSha256":"a957f0c8db7805e0295d39367e05248d680948b3a3647e9027d72bc3b0dd3a65","admissions":0,"remoteWrites":0,"readTransactions":1,"outageStatus":503}
```

## Siguiente paso de aceptación

Control confirma el Neon de costo cero ya gestionado, restaura SOLO el comprobante sintético en una base aislada reutilizando receipt-archive.mjs con anclas confiables, asigna rol limitado autorizado en ese destino y conecta un preview privado con el modo anterior. Desde IA 360 hacer una única lectura autenticada y comparar identidad, huella y resultado con el original después de reabrir. Antes de dicho paso no se declara sincronización real. Neon no contiene por arte de magia los datos de Supabase: transferir expedientes requiere recuperar la fuente o conciliar una copia auténtica y permisos independientes. No publicar ni cambiar producción, main, facturación de proyectos, Radar, horarios ni credenciales actuales.
