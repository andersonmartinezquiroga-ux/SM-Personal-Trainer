# IA 360 | Recuperación móvil de navegación

Entrega de laboratorio del 16-12-2026 para revisión de Control. Fuente exacta observada:
- Vercel preview `dpl_BAzmg2dMHYoW9zijDEma2Nfx69Vx`, READY, URL `sjm-ia-360-privado-3upra9dwk-sjm-pruebas.vercel.app`.
- `src/service-worker.js`, UID `24172899044013b5bf0b9d1b4f9b1ae2e633741b`, SHA-256 `06fe861292af469e9d320fd7e19bdcd570973218518eff43eeef6f671c5ba18b`.
- El candidato NO se desplegó. No se tocaron las ramas de otros equipos, proveedores, permisos, bases de datos, producción ni horarios.

## Problema y decisión
El original almacena solo cuatro recursos, entre ellos index.html. Al fallar la navegación sirve ese HTML pero ignora solicitudes con query string, incluidos recursos versionados. No acredita que pueda abrirse una IA completa sin red. El candidato evita devolver un HTML obsoleto o incompleto y muestra una pantalla de recuperación autónoma en español (sin scripts ni imágenes). La conexión sigue siendo necesaria para abrir la app desde cero; esto no es un modo offline de IA ni una corrección comprobada de todas las pantallas blancas. En la próxima integración, si se necesita arranque offline de un verdadero motor local, preparar un paquete completo versionado y probarlo por separado. No se altera el motor de una pestaña ya abierta.

No se cachea respuesta alguna, no se leen ni borran caches viejos o almacenamiento de chats, no se interceptan recursos estáticos ni API, solicitudes POST o dominios externos. Respuestas 401/403/404 y redirecciones se conservan; 5xx o fallo de transporte de navegación se muestran con un mensaje y una acción de retorno. No se fuerza skipWaiting mientras otra pestaña esté abierta.

## Pruebas
`node --test service-worker.test.mjs regression-original.test.mjs`: 8/8 aprobadas con Node 24.24.0, incluyendo reproducción del contrato del original con datos sintéticos.
`python3 browser-recovery-test.py`: preparada para Chromium instalado por Playwright, o CHROMIUM_BIN apuntando a un ejecutable válido. El intento local se detuvo antes de abrir el navegador porque /usr/bin/chromium no tiene su binario real; no hay prueba visual aprobada todavía. El guion prueba en localhost anchos de 320/360/412 px, pérdida de conexión, retorno, 503, API 401 y ausencia de registros en Cache Storage. No usa credenciales ni datos reales.

## Entrega y siguiente paso
Control: comparar primero el hash del SW de la última vista privada con el original adjunto. Si cambió, revalidar contra la nueva versión; no reemplazar trabajo más reciente. Ejecutar pruebas locales, luego probar en una vista privada con instalación/reapertura, conexión interrumpida y recarga desde Android. No promover hasta que el arranque online, chat, historial y sesión sigan funcionando. Si el piloto falla, restaurar exactamente el SW de la vista anterior y verificar su actualización en el navegador. Nunca se activa en producción desde esta rama.
