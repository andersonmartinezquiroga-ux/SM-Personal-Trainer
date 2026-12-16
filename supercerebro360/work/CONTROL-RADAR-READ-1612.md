# Control 360 · Lectura privada de Radar
16 de diciembre de 2026, 11:39 Colombia

El despliegue privado revisado lleva las marcas chat-backup-v29 y premium 29. Verificar de nuevo el más reciente antes de integrar. GET /v1/radar/snapshot devolvió 404. La consulta directa a la base agotó el tiempo de conexión. No hay cifra real comprobada.

## Conexión pendiente
1. En el servidor de la vista privada montar createRadarRead de radar-private-handler.mjs en GET /v1/radar/snapshot, conservando la ruta original y empaquetando radar_mundial_snapshot.sql. Usar un único manejador por ruta.
2. Inyectar verifyOwnerCookie(cookie, 'radar.read') desde la sesión validada por Control. Debe comprobar vigencia, propietario y alcance en servidor. No usar el acceso a Vercel como identidad del propietario. Inyectar pool de lectura del propietario con límite de conexión inferior a 3 segundos. No enviar secretos al navegador.
3. Montar ia360-radar-panel.js con authenticated-read en la vista privada. El contrato reducido entrega solo jobs y snapshot_at. Los campos opcionales quedan sin confirmar. No convertir el número de registros de la función de expedientes en trabajos terminados.
4. Validar con sesión real. Comparar fecha y totales con la consulta autorizada. Al cerrar sesión borrar la vista. No ejecutar búsquedas ni envíos.

## Evidencia limitada a laboratorio
- Ensayo de navegador corregido y aprobado en Actions 49832584701.
- Actions 49848718656 ejecutó cuatro pruebas del manejador con dependencias simuladas y la consulta SQL por separado en PostgreSQL temporal con datos sintéticos.
- El contrato de sesión con Kairós está en lab/ia360-session-20261216, revisión ae1d3b5. No se certifica autonomía de los servicios.
