# IA 360 — Programador Android (laboratorio)
Rama: `lab/ia360-programador-motores-20261218`. No se modifica producción.

## Alcance real
- `engine-response.mjs`: valida respuestas de motores; no invoca modelos ni descarga pesos.
- `mobile-chat.mjs`: adaptador sin dependencias para chat, historial local limitado a 100 mensajes, interfaz de voz inyectada, y envío/consulta de tareas con ID estable.
- `*.test.mjs`: pruebas de contrato con Node >=22 y datos sintéticos.
- Las rutas `/api/chat` y `/api/tasks` son **suposiciones configurables**, NO rutas confirmadas del ejecutor cloud. Antes de integrarlas, acordar endpoint, autenticación, formato de recibo y estado con su responsable.
- Historial local no sustituye persistencia segura por usuario en servidor. No almacenar datos sensibles en almacenamiento local sin cifrado.
- Voz necesita adaptador de síntesis del navegador/Android, autorización del usuario y prueba en Motorola.
- El control de mensajes concurrentes es por instancia; la idempotencia de tareas depende también del servidor.
- No hay UI integrada ni despliegue. No se ha afirmado compatibilidad real con producción.

## Verificación pendiente
Ejecutar `node --test lab/ia360/engine-response-20261218/*.test.mjs` en un clon de la rama. El entorno de ejecución disponible no pudo clonar GitHub por fallo de DNS; por ello no se reportan pruebas aprobadas. Después validar Android: teclado, 320/360/412 px, textos largos, historial tras recarga, 401/503, micrófono, TTS, recibo y GET sin POST repetido.

## Integración
No editar archivos de Cloud, Kairós, Radar ni producción. Solicitar al coordinador contrato real y realizar una integración en la misma rama aislada antes de cualquier propuesta de promoción.

## Prueba local del bloque móvil — 2026-12-17/18
Se reconstruyeron localmente los contenidos de `engine-response.mjs`, `mobile-chat.mjs` y `mobile-chat.test.mjs` (incluida la corrección del mock GET), y se ejecutó `node --test mobile-chat.test.mjs` en Node v22.16.0. Resultado TAP: **5 tests, 5 pass, 0 fail**, duración 230.712839 ms. No se clonó el repositorio debido a limitación de DNS; la prueba es de copia local del código inspeccionado, no de CI ni de Android real. Quedan pendientes integración y validación en Motorola.
