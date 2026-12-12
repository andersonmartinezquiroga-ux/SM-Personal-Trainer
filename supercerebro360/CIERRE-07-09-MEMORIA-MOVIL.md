# Cierre 07/09 — Continuidad móvil de IA 360 (laboratorio)

Base WORK 054 `4f9caa004c21ed57a25f9f6b96435710df2d6f75`. Solo cambia el chat experimental del navegador. No crea un motor nuevo ni modifica el panel WORK, permisos, despliegues o producción.

## Comprobado

- Hay una sola copia local, cifrada con AES-GCM-256, salt de 16 bytes e IV de 12 bytes aleatorios; clave derivada de la frase con PBKDF2-SHA-256. El navegador no guarda la frase. Guardar, abrir y eliminar requieren una acción y confirmación explícitas.
- Abrir copia después de recargar no inicia el modelo, no envía nada y conserva el historial activo si falla. Una pregunta posterior utiliza el contexto recuperado en la ruta de perfiles existente. El historial en la pestaña y el respaldo manual JSON siguen separados.
- El caché de la PWA incluye el nuevo módulo estático, no incluye texto, copias ni credenciales. No se sincroniza ni es un respaldo único fiable: el navegador puede borrar su almacenamiento, y una frase olvidada no se recupera.

## Reproducir la regresión

Desde `supercerebro360`:

```sh
node --test test-chat-runtime.mjs test-mobile-voice.mjs test-mobile-install.mjs \
  test-device-check.mjs test-chat-role-context.mjs test-local-bridge.mjs \
  test-chat-backup.mjs test-chat-session.mjs
```

56/56 pruebas ejecutadas con fuentes de la rama: WebCrypto real de Node; la interfaz y el generador se simulan. Incluye copia/restauración/borrado, frase errónea, manipulación de los datos cifrados, consentimiento denegado y almacenamiento no disponible. No se ha probado Android físico, una instalación PWA real ni inferencia en esta rama.

## No declarar cerrado

El chat móvil experimental todavía usa su modelo 0.6B en navegador. El chat de WORK usa un endpoint distinto de solo lectura, vinculado a `127.0.0.1` y protegido con clave; actualmente toma una única pregunta. La memoria persistente del motor y el puente autorizado IA 360–Qwen 4B siguen pendientes. No exponer el bucle local a red móvil, no guardar su clave en navegador y no enviar historiales a una ruta nueva por defecto. La validación siguiente exige un canal autorizado al motor y reanudación comprobable sin réplica de secretos.
