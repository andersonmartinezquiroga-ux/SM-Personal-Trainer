# Relevo Kairós → Control — cliente privado de IA360 (16-dic-2026)

**Aceptación:** cliente de laboratorio y transporte HTTP comprobados; sesión real, navegador real y montaje en preview siguen pendientes. No habilitar la función en producción con esta evidencia.

## Estado revisado

- Base de Kairós: `0b841fcaa464eb4a5506403f9253da4d43783cea`, rama `lab/kairos-superagent-20261214`. Los blobs de los 10 módulos existentes del contrato, ingreso y ejecutor se cotejaron con GitHub; no se modifican ni se repiten sus pruebas anteriores.
- Primera preview examinada: `dpl_BAzmg2dMHYoW9zijDEma2Nfx69Vx`, 89/89 archivos, READY, target null. Durante el trabajo apareció `dpl_F6cRnYwk7Y66XvVsuoMKXYDKKNkD`, 89/89 archivos, READY, target null, URL privada https://sjm-ia-360-privado-552zx1ctq-sjm-pruebas.vercel.app/ .
- En ambas se listan las seis funciones brain, chat, ecosystem-health, gemini-probe, research y status; no consta un endpoint dedicado a Kairós. El blob de ecosystem-health y la configuración vercel.json siguen idénticos al relevamiento anterior. No se llamó un motor ni se modificó la preview; READY no significa integración.
- Estado de infraestructura: falta el montaje de `ia360-private-ingress.mjs` con verificador real de dueño, alcance `kairos.lab.diagnostic` y un almacén durable autorizado. No usar almacenamiento efímero de una función de Vercel como si garantizara que la orden sobrevivirá. No reutilizar un token de conversación como prueba de identidad del dueño.

## Entrega para la UI de Control

`ia360-kairos-client.mjs` es un módulo ESM sin dependencias Node para integrar **solo** en la vista privada una vez que el servidor haya comprobado la sesión real. No modifica diseño, menús, chat, motores ni otras funciones. El cliente necesita el transporte de sesión privada existente; no guarda credenciales, no solicita claves, ni inicia ningún proveedor.

- Usar una única clave local `sjm.ia360.kairos.lab.v1` y Web Locks de origen para excluir dos pestañas. Si falla almacenamiento o falta Web Locks, no enviar. No crear una alternativa insegura de bloqueo en memoria.
- Al solicitar el diagnóstico, reservar y verificar el ID local antes del único POST a `/api/kairos-lab` (mismo origen). Al volver a abrir la página se recupera el mismo ID; no se crea otro.
- `submit()` nunca vuelve a enviar una orden retenida; después se usa exclusivamente `recover()`. `inspect()` lee el estado local para localizar el ID; su recibo en caché no acredita ejecución nueva ni conectividad.
- Una respuesta HTTP 200 solo se acepta con ID de orden, ID de recibo, ID de ejecución, SHA256 y tiempos correlacionados; no reemplazar el recibo si cambia su identidad o huella. La prueba negativa de almacenamiento concurrente comprueba que el cliente no sobrescribe una modificación ajena.
- Decisión técnica: un tope de espera de cliente de 15 segundos (por llamada, no automatización) evita dejar bloqueada indefinidamente la interfaz. Vencer el plazo **no cancela** una ejecución en servidor ni implica que no ocurrió. Mantener la reserva, liberar la espera y consultar solo recover. No hay reintento automático.
- El transporte existente debe conservar el mismo origen, no seguir redirects ni reintentar POSTs. La aplicación debe controlar su sesión y mantener el almacenamiento de servidor; pérdida total de ambos registros no se resuelve con este cliente.

Integración ilustrativa, **no ejecutar sin que el ingreso privado esté montado y autorizado**:

```js
import { createKairosLabClient } from './ia360-kairos-client.mjs';
const client = createKairosLabClient({
  storage: localStorage,
  locks: navigator.locks,
  request: existingAuthorizedOwnerTransport // función de sesión existente; no inventar credenciales
});
// Asociar submit a un clic autorizado; inspect al abrir; recover si hay ID.
// No presentar la caché como estado actual. Mostrar verified_lab solo por respuesta correlacionada.
```

## Prueba reproducible, nueva

```sh
node --test supercerebro360/cloud/kairos-superagent/ia360-kairos-client.node.test.mjs supercerebro360/cloud/kairos-superagent/ia360-kairos-client.test.mjs
```

Node 24.24.0: **5 aprobadas, 0 fallidas, 2 omitidas** (Chromium). Un solo diagnóstico llegó al ingreso real HTTP loopback, con almacenamiento de archivo real para identidad y recibo, y una exclusión serializada de fixture que representa Web Locks. Dos instancias intentaron iniciar una orden: una envió, otra quedó bloqueada. Una nueva instancia recuperó el mismo ID y comprobante. Se ensayaron almacenamiento fallido, ausencia de llave de exclusión, estado corrupto, recibo ajeno, timeout, mutación ajena y reemplazo del recibo en caché. Las negativas no enviaron órdenes adicionales reales. Ninguna identidad real de Samuel ni credencial nueva.

Las dos pruebas opcionales en Chromium quedan preparadas (dos pestañas y recarga real); el ejecutable faltaba en el entorno, `/usr/bin/chromium` era un lanzador cuyo binario `/usr/lib/chromium/chromium` no existía. No se reportan como aprobadas. Para ejecutarlas, usar una instalación existente de Playwright y Chromium; si el binario está en otra ruta, establecer CHROMIUM_PATH con la ruta real. No instalar servicios ni gastar por esta entrega.

Evidencia exacta del caso HTTP final (observada en el log, fixture temporal eliminado al terminar, ningún secreto):

```json
{"transport":"real_loopback_http","storage":"file_fixture","locks":"serialized_fixture_not_browser","submittedRequests":1,"recoveryRequests":1,"secondSubmitBlocked":true,"receipt":{"requestId":"ia360_45b7a31d-d9a6-4929-9d0f-23528c2376dd","receiptId":"rec_6aed86774099bfb1e4fd1cbdf5a0ffb6412a7cc8c092d0fd","executionId":"kr-37bbb318ece74847a767179ce1078b7d","sha256":"41c3823710206c31cd2674ecfaf076c2b76310b5201558d05a15d84338e0c7be","submittedAt":"2026-12-16T16:38:19.062Z","confirmedAt":"2026-12-16T16:38:19.112Z","executed":false,"reopened":true},"actualReceipt":{"schema":"sjm.kairos.diagnostic-result.v1","resultId":"kr-37bbb318ece74847a767179ce1078b7d","taskId":"kauth-ia360_45b7a31d-d9a6-4929-9d0f-23528c2376dd","attemptId":"attempt-0001","diagnostic":"source-integrity-read-only","target":"task-journal.mjs","targetSha256":"cb690a917e3209b4d4dac107a59c728dd4d696257ded5ca77ac8c28ab158af01","runtimeNode":"24.24.0","outcome":"passed","fingerprint":"c328a7e807f3631db62aa29e13d7ea68e8bbb2c010ebafeb3a91cbc0d20c52da"},"cloudVerified":false}
```

Se recalcularon el SHA256 del comprobante completo y el fingerprint de su contenido. Coinciden con los valores observados; son pruebas de laboratorio, no un acuse de producción.

## Siguiente único paso para Control

Montar en una preview aislada, a partir de la revisión más reciente, el ingreso privado con el verificador de sesión **real ya autorizado** y almacenamiento durable de laboratorio; incorporar este cliente sin cambiar el diseño en curso. Ejecutar las dos pruebas de navegador y luego una sola orden sintética con una sesión real del propietario. No publicar ni activar rutas o motores no comprobados. No tocar Radar, candidaturas, permisos, horarios ni producción. Presupuesto $0 COP.
