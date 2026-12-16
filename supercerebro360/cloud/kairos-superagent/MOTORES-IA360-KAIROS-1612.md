# SJM-IA360-MOTORES-1612-K — relevo para Control

**Resultado:** ingreso privado HTTP candidato comprobado en laboratorio. Enlace desplegado IA 360 → Kairós **no verificado**. No se modifica la aplicación v10 ni se habilita el botón.

## Revisión del ingreso existente (solo lectura)

- Revisión de Kairós: `cf12b7b88d9c80f3962f5d260e92717fa74a2e21`, rama `lab/kairos-superagent-20261214`; se comprobaron los blobs de los nueve módulos existentes usados en la prueba, sin modificarlos.
- Preview privada Vercel examinada: `dpl_H91X8ozZ8cavBDcuUuBRbni6uDXH`, estado READY, target null, sin alias; listado completo de 78 archivos (78/78, truncated=false).
- Las funciones listadas son `/api/brain`, `/api/chat`, `/api/ecosystem-health`, `/api/gemini-probe`, `/api/research`, `/api/status`; no hay función dedicada a Kairós en el listado. `src/api/ecosystem-health.js` (uid `9427429f2fbec7e2934f3a9677cd6058f5a74555`) declara explícitamente Kairós en `not_verified`, con evidencia «No existe acuse real enlazado a esta solicitud». Se leyó la porción devuelta por el conector; los archivos grandes estaban truncados. `src/vercel.json` (uid `d282a3622d6bd7e99af091e6fa1f6ce03c7bb2e2`) se leyó completo y solo contiene una reescritura de ecosistema y cabeceras, no una regla de Kairós.
- `src/api/status.js` (uid `d931dbffd740185671335d1dfd56582a68839246`) se leyó completo: declara configuración del motor, no ejecución de Kairós. Una comprobación de Origin no autentica al propietario; no se reutiliza una ruta de conversación como ejecutor ni se consulta un motor.
- Bloqueo exacto: el inventario y el diagnóstico no prueban un ingreso propietario válido conectado al ejecutor. No se dispone aquí de una función de verificación de la sesión real de IA360/Control ni de un almacén persistente de laboratorio autorizado para montarla. No se ha inspeccionado ninguna clave, variable de entorno secreta ni permiso. No se intentó un POST a la preview ni a producción.

## Pieza nueva aislada

`ia360-private-ingress.mjs` ofrece un handler HTTP Node para `POST /api/kairos-lab`, pendiente de montaje autorizado en un servidor que entregue el flujo HTTP crudo (no se ha comprobado la compatibilidad de middleware que ya haya consumido el cuerpo). Usa el contrato y ejecutor existentes de `authenticated-order.mjs`; no modifica los modelos ni las seis pruebas aprobadas.

- Configuración **inyectada por servidor**: `verifyOwnerSession(authorization)` debe comprobar la identidad del dueño real y la autorización concreta antes de devolver `{authenticated:true, owner:true, scope:"kairos.lab.diagnostic"}`. Se eligió Bearer como interfaz de prueba; el adaptador del dueño debe confirmar el esquema real de sesión existente. No hay valor predeterminado; Origin es solo una barrera adicional. La prueba utiliza valores de fixture sintéticos, no credenciales reales ni nuevas.
- El host debe aportar el directorio exclusivo y durable de laboratorio y la llave HMAC ya autorizada por el contrato de Kairós. No se devuelve ni se almacena la llave en el cliente. El handler nunca autoconfigura credenciales ni permisos.
- Cuerpo JSON de hasta 512 bytes: `{"operation":"submit","requestId":"id-unico"}` o `{"operation":"recover","requestId":"id-unico"}`. El servidor construye el único diagnóstico permitido de salud, sin aceptar target, acciones, mensajes, enlaces ni aprobaciones del navegador. No hay acceso CORS amplio, no hay caché, no hay órdenes de trabajo externas.
- Respuesta 200 solo con recibo correlacionado (ID de orden, ID de recibo, ID de ejecución, SHA-256, tiempos, indicadores de recuperación). Toda respuesta marca `labOnly:true,cloudVerified:false,dispatchAuthorized:false`. Una respuesta ambigua no genera reenvío: conservar ID y usar exclusivamente recover. Si el resultado aún no existe o no coincide, responder 409 y mantener sin verificar.
- El cliente de IA360 deberá integrar esta llamada solo en una preview autorizada, reutilizar su sesión existente, conservar el ID localmente antes de la primera solicitud y mostrar éxito únicamente si se verifica el recibo correspondiente al mismo ID. No autogenerar otro ID ante timeout. El host debe controlar la vida de la petición y preservar el almacén; no se garantiza recuperación ante pérdida total del registro.
- Reversión: no hay despliegue; el commit añade solamente el candidato, su prueba y este relevo. Se puede omitir el montaje sin afectar la aplicación.

## Prueba new: transporte HTTP real con una sola orden sintética

```sh
node --test supercerebro360/cloud/kairos-superagent/ia360-private-ingress.test.mjs
```

Node 24.24.0, loopback 127.0.0.1. Tres pruebas nuevas, tres aprobadas, cero fallos. No se repitieron las seis pruebas de cf12b7b. Se simuló la pérdida de la respuesta **después** de la comprobación por Kairós (destrucción de socket real). El cliente efectuó un único POST submit, luego un POST recover; recibió HTTP 200 con comprobante persistido idéntico. Un recover con otro ID recibió 409. Los bytes, inodos y marcas de modificación del directorio no cambiaron al recuperar. Las pruebas de frontera HTTP bloquearon falta de sesión, sesión inválida, no dueño, dueño con alcance distinto, verificador caído, origen distinto, método, acción arbitraria, JSON inválido y cuerpos demasiado grandes antes de escribir. No se ejecutó otra orden.

### Evidencia exacta del caso (resultado observado en el log; fixture eliminado al concluir)

```json
{"lostHttpResponse":true,"submittedRequests":1,"readOnlyRequests":2,"httpRecoveryStatus":200,"receipt":{"requestId":"ia360_d99d4465-e0b1-4ac2-9ff1-c1c1a2217db6","receiptId":"rec_e08b34ca4750a05bf14a8214115eadb5cc69675655e3bc5d","executionId":"kr-71e353865c7fdde893b18c30e6b8cfc7","sha256":"4333b37734335146f60317c146c81ee574578f59e05e26349b5eaf797a707e59","submittedAt":"2026-12-16T13:09:04.119Z","confirmedAt":"2026-12-16T13:09:04.160Z","executed":false,"reopened":true},"executorFingerprint":"edc3d0a1d6b993682a585144df3dfc84305a613a2f160b3c8426cc0e1e5aed44","actualReceipt":{"schema":"sjm.kairos.diagnostic-result.v1","resultId":"kr-71e353865c7fdde893b18c30e6b8cfc7","taskId":"kauth-ia360_d99d4465-e0b1-4ac2-9ff1-c1c1a2217db6","attemptId":"attempt-0001","diagnostic":"source-integrity-read-only","target":"task-journal.mjs","targetSha256":"cb690a917e3209b4d4dac107a59c728dd4d696257ded5ca77ac8c28ab158af01","runtimeNode":"24.24.0","outcome":"passed","fingerprint":"edc3d0a1d6b993682a585144df3dfc84305a613a2f160b3c8426cc0e1e5aed44"},"inventoryUnchanged":true,"wrongIdRejected":true,"cloudVerified":false}
```

Se comprobó por separado la huella SHA-256 del comprobante íntegro y su fingerprint interno a partir del resultado observado. No se conservan firmas de acceso ni credenciales.

## Decisión para Control

**Aceptar el eslabón aislado HTTP**. El único siguiente paso de este frente es proporcionar, en una intervención autorizada, el verificador existente de propietario de IA360/Control y el almacenamiento durable de laboratorio, montar el handler en preview y comprobar una orden con sesión real (no una sesión de fixture). No habilitar públicamente ni declarar motor o agente integrado hasta esa evidencia. No se han cambiado accesos, horarios, Radar, producción ni gastos; $0 COP. No se enviaron candidaturas ni solicitudes a agentes externos.
