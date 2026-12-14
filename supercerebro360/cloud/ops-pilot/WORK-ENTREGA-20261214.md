# SJM-OPS40-WORK-ENTREGA-20261214

Rama lab/sjm-ops40-work-entrega-20261214. Base 1738f9da2817fafc65e19a7c209ec7f58ca70f65. Código probado 56db32515983f2fde41d03879c65aa80623b9be7. Solo laboratorio. Ningún cambio al panel publicado ni a los permisos de la cuenta. No hay calendario. El flujo nuevo solo escucha cambios en su propio archivo en la rama de laboratorio.

## Uso reproducible

Desde el directorio supercerebro360/cloud/ops-pilot con Linux, Python 3.12, Node 24, Playwright Python 1.55.0 y su Chromium instalado:

```sh
timeout 60 python3 -u -B delivery-acceptance.py
python3 -B delivery-disable-test.py
```

La pantalla HTML requiere el arnés local de Playwright. No es una URL publicada. El arnés autentica al proceso dueño con una capacidad efímera por IPC. No transmite el secreto al documento. En el navegador solo se exponen click y read. No hay cookies, cuenta real, navegación externa ni sesión de ChatGPT. La identidad permitida es de laboratorio. Un intento con clave errónea debe fallar antes de admitir.

## Correspondencia y límites

Se reutiliza onePilot en work-single-admission.mjs y una sola tabla de prueba sjm_ops.command_jobs en SQLite. La reserva condicional y el cambio a estado incierto adaptan las condiciones de 0bd726fac1352938a161b51574464e4367b23d96. Esa revisión implementa SQL PostgreSQL para una orden retenida que requiere autorización. No se ejecutó ese SQL contra la cola real ni se reinterpretó su permiso. La prueba conserva el contrato local queued y una reserva exclusiva con número de orden, clave fija, identificador de intento y huella del trabajo.

El adaptador hereda Worker de WORK01. Sustituye únicamente el almacenamiento, la reserva y el cierre por operaciones sobre la misma fila. Conserva run_once, el bloqueo de rol 06, la ejecución de documento de texto y la escritura verificada. No crea la tabla jobs de WORK01. El lector independiente de Node compara la ruta canónica, longitud, SHA-256 de los bytes, contenido fijo, trabajo e intento. La pantalla recibe solo estados permitidos. El arnés libera la pausa de observación al confirmar que el dueño vio la fase de ejecución. El botón no es un mecanismo de despacho de chats.

La falta del ID se inyecta después de la reserva y antes de lanzar WORK01. Es una simulación del límite de admisión, no una pérdida real de respuesta del proveedor. El intento queda retenido y sin reenvío aun si se repite el clic. El control con fallo del lector no borra el comprobante. Al restaurar la lectura vuelve a verificar el mismo archivo. Tras un fallo dentro de la transacción de reserva se conserva la fila original, sin intento ni documento. No se recupera automáticamente un trabajador muerto ni se garantiza ejecución remota exactamente una vez.

## Reversión

1. Ante duda, detener nuevas admisiones mediante la operación privada rollback del arnés. Persistir el indicador admission-disabled en la misma raíz y conservar cola y evidencia. Este mecanismo no cancela un trabajo ya iniciado. No hay botón de administración en el documento.
2. Confirmar con una lectura que sin orden previa aparece Ingreso deshabilitado. Con una orden previa conservar su último estado comprobable. No liberar ni volver a enviar una reserva incierta. Solo reconciliar en modo lectura si se recibe prueba autoritativa del mismo intento.
3. Cerrar el proceso y descartar la integración de esta rama o volver en una copia separada a la base 1738f9d. No borrar registros ni usar reinicio destructivo. Los directorios temporales del ensayo contienen exclusivamente datos sintéticos y se eliminan al terminar.

## Acceso observado y documentación oficial

- [Estado de conversaciones en la API](https://developers.openai.com/api/docs/guides/conversation-state/) documenta objetos de Conversations y Responses propios de la API.
- [Herramientas MCP](https://developers.openai.com/plugins/build/mcp-server) documenta herramientas disponibles para ChatGPT y Codex. No acredita despacho desde este panel a un chat existente.
- [GPTs en ChatGPT](https://help.openai.com/en/articles/8554407-gpts-in-chatgpt) distingue el uso de GPTs dentro del producto y las integraciones externas de API.
- [Facturación separada](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform). No se utilizó inferencia de pago.

El inventario de herramientas de esta sesión no ofreció al panel envío nativo a un auxiliar concreto y lectura autenticada del mismo turno mediante la clave del intento. La acción de automatizaciones disponible ejecuta una tarea ya habilitada con su instrucción guardada. No se invocó. Los antecedentes de Control sobre historial y envío directo no equivalen a un contrato de despacho para el panel. No se inspeccionaron chats ni se intentó usar el turno más reciente para resolver la ambigüedad. Esta limitación se refiere al acceso y documentación comprobados, no a todos los productos futuros.

Control debe validar la correspondencia con su superficie autorizada. Súpercerebro puede revisar los cambios y la evidencia de la revisión exacta. La bandera de arranque masivo sigue sin habilitarse.

## Evidencia

[CI 49340800312 · job 151835215798](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49340800312/job/151835215798) finalizó con éxito. El intento inicial 49340359635 agotó su tiempo. Se corrigió la espera errónea de una segunda respuesta al reabrir una fila en cola y se limitó la espera del lector. El comando independiente delivery-disable-test.py también comprobó en local cero admisiones tras reabrir el bloqueo.

```text
OWNER ready Listo para una orden local.
PASS owner surface ready; invalid capability denied
OWNER running WORK01 está preparando el documento.
OWNER verified Documento terminado e integridad verificada.
OWNER readback_required Estado sin confirmar. Solo se consultará la orden existente.
OWNER verified Documento terminado e integridad verificada.
PASS Chromium click: queued > running > verified; rejected wrong key; one reservation and file 4ab323e4bd4a3afb305cd3fe1e4d384f98c2721cf1c30b9280f4b8ec3172fa28
PASS reader failure, restart, changed bytes rejected, original verified without dispatch
OWNER readback_required Estado sin confirmar. Solo se consultará la orden existente.
PASS missing acknowledgement ID: same attempt after restart, no file, no resend
OWNER queued En cola. Aún sin ejecución confirmada.
PASS reservation rollback preserves queued row, restart never dispatches it
OWNER disabled Ingreso deshabilitado.
PASS disabled on reopen
```
