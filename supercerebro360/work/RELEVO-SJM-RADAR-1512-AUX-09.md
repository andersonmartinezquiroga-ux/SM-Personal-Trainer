# SJM-RADAR-1512-AUX-09 — Entrega a Control
Base: lab/ia360-radar-mundial-bridge-20261214, 4ad70d29b11215634365b37ec2485f7b59eca78b.
Rama: lab/sjm-radar-1512-aux09-mobile-errors
Commit de código y aceptación: feef60f75ec505b2d577eed82d2d54ad6c38d971.
CI 49576819150 / job 152657025166. Paso de aceptación success; salidas verificadas en log 2026-12-15T15:31:00Z y 15:31:05Z.

## Alcance y defecto
Se seleccionó la vista Radar existente de IA360 (ia360-radar-panel.js, ia360-radar-host.js, ia360-radar-handler.mjs) para el ensayo, no el panel desplegado ni otras vistas Radar. El host anterior aceptaba un HTTP 200 con error lógico y snapshot válido en apariencia. En la versión original se observó el contador sintético 98765 sin alerta. También conservaba el snapshot previo al iniciar la actualización.
Cambio: se limpia el snapshot durante consulta; se distingue pendiente/error/datos confirmados, alerta accesible y botón de actualización recuperable. Se rechazan errores lógicos, respuestas contradictorias y formatos inválidos; HTTP, red y timeout se distinguen sin mostrar detalles internos. El handler permanece intacto.

## Reproducción
Desde la raíz de la rama con Node 22 y Python no requerido:
```sh
npm install --no-save --no-package-lock playwright@1.55.0
npx playwright install chromium
node supercerebro360/work/acceptance_radar_mobile_errors_09.mjs --baseline
node supercerebro360/work/acceptance_radar_mobile_errors_09.mjs
```
Se necesita el commit base en el historial para --baseline. CI usa checkout completo.
## Salida exacta
```json
{"baseline":"DEFECT_REPRODUCED","http":200,"logical_error":true,"false_snapshot_visible":true,"alert_visible":false}
{"status":"PASS","browser":"Chromium headless mobile","viewport":"390x844","checks":["HTTP 503","HTTP 401","HTTP 200 con error y snapshot contradictorio","Error lógico dentro de snapshot","JSON roto","Estructura inválida","Contenido no JSON","Fallo de red","Consulta pendiente sin datos previos","Timeout y respuesta tardía sin éxito falso","Recuperación con respuesta válida"],"passed":11,"external_requests":0,"loopback_gets":18,"production":false,"physical_device":false}
```
## Bloqueo exacto
Aceptación exclusivamente del panel IA360 en Chromium headless con viewport móvil y servidor HTTP loopback. El HTTP 503 es generado por el handler real con fuente de datos sintética que lanza error; no es evidencia de caída de producción. No se certifica que el panel privado desplegado incorpore este parche ni el RPC real o Motorola. Integración y prueba autenticada productiva quedan fuera de esta orden. Se requiere revisión de Control y autorización distinta para aplicar cambios. No se envió mensaje directo a otro chat: entrega registrada en esta rama.
No se consultó producción, no se usaron datos personales, no hubo candidaturas, envíos externos, teléfono ni cambios de permisos. La descarga de Chromium es preparación del runner estándar público, no tráfico de Radar. No se contrataron servicios pagos.
