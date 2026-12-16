# SJM-KAIROS-1612-SALIDA-SEGURA — relevo para Control

**Aceptación de laboratorio: 9/9 pruebas nuevas. Pendiente de integración real.**

## Alcance y base

- Rama aislada `lab/kairos-superagent-20261214` del repositorio SJM; base exacta `b4b49899eabb908b89fc81107db597d86dcd62c9`. Se recuperaron y verificaron por SHA de Git 11 blobs existentes del cliente, contrato, ingreso y ejecutor. No se modificaron los originales ni se repitieron las dos pruebas Chromium que Control reporta aprobadas (no se las cuenta como nuevas verificaciones de esta ronda).
- Defecto encontrado en el cliente anterior: el único slot local conserva ID y comprobante, pero no asocia la identidad verificada de dueño. El ingreso preexistente verifica la autorización por alcance; no enlaza por sí solo cada recibo con un sujeto distinto. No modificar el ejecutor, la cola ni el proyecto de WORK.
- Capa añadida `ia360-kairos-session-bound.mjs`: envuelve `createKairosLabClient`, conserva la misma ruta `/api/kairos-lab`, el mismo cuerpo `{operation,requestId}`, un único slot y la misma exclusión Web Locks. No hay otro ejecutor, cola, almacén remoto, proveedor, clave ni esquema HTTP nuevo.

## Contrato de integración con Control (solo preview privada autorizada)

1. Reemplazar **la llamada directa del cliente en interfaz** por `createSessionBoundKairosLabClient`. El cliente original sigue intacto como componente de bajo nivel; no utilizarlo directamente para mostrar resultados entre sesiones.
2. `readSession({signal})` es lectura del verificador de sesión existente **sin iniciar sesión, renovar credenciales ni reintentar el login**. Devuelve `{status:200, authenticated:true, owner:true, scope:"kairos.lab.diagnostic", subject, epoch}` únicamente tras comprobación confiable. Subject es identificador opaco estable del dueño (no email/nombre/token); epoch es generación opaca de esa sesión y cambia al salir/cambiar de cuenta. Devuelve 401 si no está autenticado/venció, 503 si no puede comprobar, 403 si no tiene alcance. Ausencia de identidad confiable falla cerrada. Límite de espera de comprobación: 3 s por lectura, sin reintento ni automatización.
3. Adaptar el transporte autorizado existente a `request(path, options, {subject,epoch})`: debe **atar atómicamente la sesión realmente usada** al contexto esperado, o no efectuar solicitud, y devolver `{response,subject,epoch}` con identidad/generación realmente usadas, no copiadas ciegamente de la expectativa. Ese contexto es metadato local entre funciones confiables, no una cabecera HTTP de seguridad ni un dato que el usuario pueda declarar. No usar un transporte que reenvíe POSTs ni siga redirects. No se cambió el contrato del servidor.
4. El slot se envuelve con `{schema:"sjm.ia360.kairos-session-bound.v1",ownerBinding,slot}` en la misma clave `sjm.ia360.kairos.lab.v1`. No se guarda token ni epoch. Un slot antiguo v1 sin dueño verificado (pendiente o completo) queda retenido e intacto: no atribuirlo a la sesión actual, no borrarlo ni generar otra orden. Conciliar solamente a partir de evidencia autorizada de la identidad original.
5. Cuando la sesión expira, cambia o sale, la interfaz debe llamar `invalidateSession()` desde su evento de sesión existente y proporcionar `onSessionInvalidated` para limpiar **sincrónicamente la vista en memoria**, no el almacenamiento. Comprobar `isViewCurrent(result.viewGeneration)` en la misma instancia inmediatamente antes de renderizar cualquier resultado exitoso asíncrono. Esto impide que una respuesta anterior vuelva a aparecer después de cambiar de sesión. No se ha cambiado el diseño ni montado este hook en la aplicación real.
6. `inspect()`, `recover()` y `submit()` comprueban sesión y dueño dentro de la exclusión; también se comprueba la generación antes de despachar, después del transporte, después de leer el cuerpo y al retornar. Otro dueño no recibe ID ni recibo ni accede al ingreso. Al regresar el dueño original con una sesión nueva y válida, podrá **recuperar**, nunca reenviar. Las denegaciones de sesión son redacted: no devuelven ID, recibo ni ownerBinding.
7. 401 y 503 son estados distintos: 401 = sesión vencida/no verificada; 503 = servicio/verificador indisponible, no es logout demostrado. La interfaz debe mantener reserva, informar el estado y no iniciar sesión automáticamente. Se expone `httpStatus` únicamente si el transporte observó esa respuesta; `status` identifica la puerta bloqueante actual. 403 = alcance/identidad incorrecta, 409 = slot legado o inválido. Ningún error elimina el registro ni vuelve a enviar.

### Ejemplo ilustrativo (no activar sin el verificador real y la correlación de transporte)

```js
import { createSessionBoundKairosLabClient } from './ia360-kairos-session-bound.mjs';
const client = createSessionBoundKairosLabClient({
  storage: localStorage, locks: navigator.locks,
  readSession: existingVerifiedSessionRead, request: existingSessionBoundTransport,
  onSessionInvalidated: clearVisibleKairosReceipt
});
// Desde el evento existente de logout/cambio de sesión: client.invalidateSession().
// Al renderizar un resultado ok, comprobar client.isViewCurrent(result.viewGeneration).
// Tras recuperar la sesión del mismo dueño, client.recover(); nunca submit de nuevo.
```

## Prueba reproducible (nueva)

```sh
node --test supercerebro360/cloud/kairos-superagent/ia360-kairos-session-bound.test.mjs
```

Node 24.24.0: **9 aprobadas, 0 fallidas, 0 omitidas**. Una sola orden real de laboratorio vía HTTP loopback y directorio persistente temporal, identidad/credencial efímera sintética, una sola ejecución. La respuesta exitosa inicial se pierde para el cliente por cierre de sesión durante su lectura; otro usuario válido no accede siquiera al HTTP. La recuperación recibe 401 y 503 reales del ingreso sin parsear sus cuerpos y sin alterar la reserva; después responde 200 para el dueño original y enlaza ID, recibo, ejecución y SHA256 exactos. La interfaz queda invalidada sin eliminar el comprobante. Se verifican también cambios de generación antes y después de la solicitud, identidad de transporte ajena, legado sin dueño, verificador caído, timeout, denegación de alcance y limpieza de vista. Los otros casos usan fixtures de sesión, no un navegador real ni datos privados. La prueba no genera otro envío real.

Evidencia exacta del caso HTTP observado en log (copia sin firma/clave, directorio de prueba eliminado al concluir):

```json
{"httpStatuses":[200,401,503,200],"parsedStatuses":[200,200],"actualSubmits":1,"actualRecovers":3,"ownerSwitchBlockedBeforeNetwork":true,"slotPreserved":true,"lateResponseHidden":true,"recovered":{"requestId":"ia360_55baf0cb-15a5-4478-9d7b-bf127c4cfa54","receiptId":"rec_35af23e19da431dd4923b472d8d98f754cd1c0e4187beb24","executionId":"kr-8bce817e0ae4398ad9a0410959f98bd3","sha256":"7fb89251cbc256b4c0071ba23a11ee007fab7330cd09a6fc5588d222a348094e","submittedAt":"2026-12-16T17:04:27.567Z","confirmedAt":"2026-12-16T17:04:27.644Z","executed":false,"reopened":true},"actualReceipt":{"schema":"sjm.kairos.diagnostic-result.v1","resultId":"kr-8bce817e0ae4398ad9a0410959f98bd3","taskId":"kauth-ia360_55baf0cb-15a5-4478-9d7b-bf127c4cfa54","attemptId":"attempt-0001","diagnostic":"source-integrity-read-only","target":"task-journal.mjs","targetSha256":"cb690a917e3209b4d4dac107a59c728dd4d696257ded5ca77ac8c28ab158af01","runtimeNode":"24.24.0","outcome":"passed","fingerprint":"8d5eb1131b7290ba4d797fc775b60b7e85d8b9aca6ba67620681e02e8f539e07"},"cloudVerified":false}
```

Se recalcularon SHA256 del comprobante íntegro, fingerprint interno y correlación de identidad del resultado observado. El archivo de cliente permanece idéntico ante las denegaciones.

## Bloqueo exacto y alcance de seguridad

Falta que Control confirme el identificador opaco estable y la generación de **su verificador real de sesión ya autorizado**, acople el transporte a esa misma sesión de manera fiable y conecte el evento de salida/limpieza en preview. El ingreso original solo comprueba dueño/alcance, no tiene todavía enlace autoritativo dueño↔orden por sujeto. No se modificó porque el encargo limita este frente a continuidad de interfaz. **La protección del cliente no sustituye la autorización de propiedad en el servidor; localStorage sigue siendo visible para código del mismo origen o herramientas de depuración.** Antes de exponer datos reales, el servidor debe verificar dueño↔orden al recuperar y el almacenamiento real debe aislar información privada. En este bloque solo hubo recibos sintéticos. No declarar seguridad multiusuario completa ni activar producción con esta prueba. No tocar sesión real, claves, permisos, horarios, Work, Radar ni candidaturas. $0 COP.
