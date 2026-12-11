# WORK 045 — 2026-12-11 Colombia

## Alcance
Integración aislada de enrutamiento de perspectivas de trabajo en la conversación móvil. No se modificó main, CONTROL 360, radares ni el despliegue Vercel existente.

## Evidencia previa verificada
- WORK 039: GitHub Actions run 48213074929, success. Qwen3:4b real en runner temporal: aceptación 5/5 (autenticación, AZUL, 17×6=102, traducción Good morning, cero trabajos creados) y 20/20 pruebas de código. Metadatos Ollama: done=true, done_reason=stop, thinking_length=0. Esto valida esa configuración de laboratorio, no el teléfono ni un servidor permanente.
- Android 042: run 48216759663, success; pruebas de consentimiento/voz y regresión.
- Android 043: run 48217710836, success; pruebas de diagnóstico de dispositivo y permisos.
- Portal existente: deployment dpl_GdaJo7ToJKv1ouQFR736DzQDXUw7 READY, alias https://sjm-supercerebro-lab034.vercel.app/. Las páginas actuales se inspeccionaron: chat Qwen3 0.6B experimental en navegador; device-check no ejecuta inferencia.

## Cambios WORK 045
- Nueva rama aislada: lab/sjm-supercerebro-045-role-router.
- Nuevo chat-role-context.mjs: selecciona hasta tres perspectivas según la pregunta, conserva la perspectiva previa en seguimientos generales y limita la salida a un único modelo sin herramientas externas.
- chat-runtime.mjs: conecta el enrutador con el chat local y comunica las perspectivas activadas.
- chat.html: explica que son diez perspectivas de trabajo sobre un único Qwen3 0.6B, no diez modelos/agentes autónomos; agrega enlace al diagnóstico del celular.
- test-chat-role-context.mjs: cobertura de los diez roles, seguimiento, cambio de tema, fallback y rechazo de historial inválido.
- CI .github/workflows/sjm-work045-role-router.yml: run 48853889784, success; 31/31 pruebas en 0.573 s (router, local bridge, sesión, voz y diagnóstico).
- Commits de la rama: 1d53a89, 4f449fc, ccba580, 6d83da6, 6bc8cc9.
- Se consultó Vercel por la rama de trabajo: cero deployments. No se desplegó ni alteró producción.

## Estado y límites
- Qwen3:4b funciona en aceptación aislada de GitHub Actions; CI es temporal, no alojamiento.
- El portal publicado todavía ofrece Qwen3 0.6B experimental, sin servidor de inferencia ni acciones externas.
- WORK 045 integra el enrutamiento de perspectivas en la rama de desarrollo, pero no está desplegado ni probado en el Motorola.
- Los diez perfiles son perspectivas de prompt/ruteo de una sola instancia; no diez cerebros independientes.
- No hay evidencia de inferencia aprobada en el Motorola, instalación PC del propietario, servicio persistente ni operación 24/7.
- No se descargó el modelo en el teléfono ni se solicitó permiso de micrófono durante esta intervención. No hubo gastos.

## Siguiente acción
1. No desplegar a producción. Mantener la rama aislada hasta que se revise.
2. En Motorola, abrir https://sjm-supercerebro-lab034.vercel.app/device-check.html, ejecutar voluntariamente las comprobaciones y compartir aquí el informe copiado. El diagnóstico no prueba inferencia.
3. Si el equipo lo permite, probar el chat actual con Wi-Fi y solo si el titular acepta descargar aproximadamente 618 MB. Registrar carga, RAM y respuesta real; no escribir información sensible.
4. Después de prueba física, valorar un preview protegido o integración de motor 4B en entorno privado. No usar CI como servicio persistente y no asumir que el 4B cabe en el celular.

CRISTO REINA. AMÉN.
