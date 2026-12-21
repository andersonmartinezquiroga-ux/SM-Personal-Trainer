# IA 360 — ciclos Cloud separados de ChatGPT (20 dic 2026)
Estado: candidato local probado; NO activo, NO desplegado. Se reutiliza la cola y el worker existentes.
- Vercel Schedules (beta, Hobby): 15 min, ventana de arranque 15 min, 5.000 ejecuciones/periodo compartidas. Una sola programación cada 15 min equivale a 96/día, máximo 2.976 en 31 días antes de otros consumos. Fuente https://vercel.com/docs/schedules/limits
- GitHub Actions permite cada 5 min exclusivamente desde la rama por defecto. No cambiar main.
- Render: cinco web services, ninguno background worker/cron en inventario; Kairós es free y puede suspenderse. No keepalive ni servicios pagados. 10 segundos es solo el mínimo del temporizador del laboratorio mientras el proceso esté vivo, 2 minutos también; no una frecuencia de nube comprobada.
- Vercel proyecto existente: no hay variables de entorno visibles fuera de producción; no reutilizar secretos prod ni lector Radar. Falta vincular trabajador autorizado, identidad de propietario y handlers con recibos reales. No inventarlos.
- Preparar en el host autorizado el único adaptador, con trigger privado schedule/v1beta y el SDK handleSchedule de Vercel (NO un endpoint público). La configuración propuesta es:
```json
{"functions":{"api/cloud-scheduled.ts":{"experimentalTriggers":[{"type":"schedule/v1beta"}]}},"schedules":{"ia360-work-lab":{"schedule":"*/15 * * * *","timezone":"America/Bogota","function":"api/cloud-scheduled"}}}
```
No copiar esta configuración al despliegue hasta que el handler privado real importe runCloudScheduledTick y provea los handlers revisados y las variables ya autorizadas. New Preview schedules start inactive by default; no activar hasta preflight y prueba única con comprobante persistido. Documentación https://vercel.com/docs/schedules/manage y https://vercel.com/docs/schedules/handle-runs.
- Prueba reproducible: node --test ia360-work-lab/cloud-scheduled-tick.test.mjs ia360-work-lab/lab-worker-tick.test.mjs ia360-work-lab/scoped-claim.test.mjs ia360-work-lab/lease-fencing.test.mjs
15 tests locales aprobados (mocks, no nube).
- Conserva las cuatro programaciones ChatGPT. No nuevas claves, permisos, gasto, main, ni modificaciones a bases activas.
