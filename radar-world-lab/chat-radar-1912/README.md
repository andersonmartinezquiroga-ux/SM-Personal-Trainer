# Radar Mundial desde el chat privado

Base de Trabajo 1bf6c720. Desde este directorio, con Node 22+:

```sh
node build.mjs
node --check radar-preview/ia360-app.js
node test.mjs
python test_mobile.py
```

La última prueba requiere Playwright con Chromium instalado. Se ejecutó la prueba Node con DOM y respuestas simuladas. Queda pendiente la prueba móvil. La prueba de navegador intercepta la red y omite los complementos externos.

Para Control, aplicar solo los dos archivos generados sobre la misma versión privada de laboratorio. Conservar la API existente de vercel_radar_preview_20261219.json y el control de acceso. El lector exige autorización de la vista exacta. No activar en producción. Si cambió la base, pasar el JSON actualizado a build.mjs y revisar diferencias antes de integrar.

El menú y /radar muestran una copia agregada en un diálogo temporal. El código intercepta el comando antes de investigar o consultar motores, conserva el borrador y los adjuntos y no añade las cifras al historial. Verificar en la vista autorizada la fecha y los totales contra Mando, la salida al cambiar de aplicación y el retorno al chat. Un 403 puede indicar que falta autorizar la vista. Un 503 requiere comprobar el lector. Ninguno acredita una postulación.
