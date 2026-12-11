# WORK 049 — integración de controles de chat
11-dic-2026 Colombia. Fecha objetivo 14-dic. Solo SUPERCEREBRO.
- Refactor bindChat(win,document,loadTransformers) permite inyectar dependencias en las pruebas; navegador conserva el proveedor y la descarga con consentimiento.
- Seis pruebas nuevas de integración con DOM y generador de prueba: arranque y rechazo de consentimiento; flujo restaurar/cargar/preguntar/rutear/exportar; respaldo inválido o demasiado grande; error de carga; error de generación; borrado y actualización de botones.
- No confundir el generador simulado en estas pruebas con inferencia real. No se despliega, no se instala APK, no se modifica producción, CONTROL ni Radar.
- Commits 06fa5a4, 84c19ab, feb6619. CI verificada para commit feb6619: run 48874108072, job 150298109789, 44/44 pruebas, 0 fallos, 189.274 ms. https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48874108072
- Siguiente: probar interfaz en preview protegido si se dispone de entorno gratuito, avanzar motor privado y verificar en dispositivo. No repetir aceptación Qwen3:4b del WORK039 sin nueva hipótesis. No gastos.
