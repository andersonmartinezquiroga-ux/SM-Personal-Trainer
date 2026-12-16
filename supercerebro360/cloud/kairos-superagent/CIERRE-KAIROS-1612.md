# SJM-IA360-CIERRE-1612-KAIROS — entrega para Control

**Aceptación de laboratorio: aprobada. Integración desplegada: no comprobada.**

- Base de Kairós: `67fd8e2a57d42f675ae651afd3742f6dde166249`.
- Contrato compartido: `lab/sjm360-cloud-integration-v1` en `02c6ce0ecd21c1a46f8fb916faef1bee638f2f57`. Se incorporan los dos blobs originales, sin cambios: bridge `4b4f67b2580c79c7174cc8a1cff7d7f99f1ebb27`, evaluador `2758860442bed5bff3d22b92ddae05b0566a945f`.
- Ejecutor reutilizado: `diagnostic-result.mjs`, blob `b5728c0b5345cec2b199256f713d120a1e3759bb`. Registro, ancla, planificador y resultado existentes; no se crea otro ejecutor ni se usa WORK.
- Primer eslabón corregido: el puente compartido solo disponía de un adaptador sintético en memoria y un booleano de aprobación. El adaptador nuevo verifica HMAC-SHA256 de una orden de salud fija con llave de laboratorio inyectada; reserva exclusivamente un manifiesto firmado por directorio, sincroniza disco, ejecuta el diagnóstico existente, enlaza el recibo de reserva con el resultado y usa los lectores del contrato. La recuperación es exclusivamente de lectura, sin llamar a submit ni al ejecutor.
- Rechaza órdenes inválidas, acciones ajenas, IDs modificados, llave incorrecta, carreras, manifiesto parcial o perdido y pruebas adulteradas. Una reserva incierta permanece retenida; requiere conciliación offline, no reenvío. El contrato original se reutiliza, no se presenta su bandera de aprobación como autenticación.
- La prueba usa una llave aleatoria efímera por fixture, no credenciales de Samuel, servicios reales ni secretos del repositorio. El directorio de laboratorio debe ser confiable, exclusivo y persistente; no detecta pérdida o rollback de todos los archivos. No hay garantía de ejecución exactamente una vez ante pérdida total del almacenamiento.
- Bloqueo exacto para producción: este frente no tiene un ingreso privado autorizado de IA 360/Control conectado al adaptador ni una identidad real de dueño validada por ese ingreso. El usuario prohíbe tocar las credenciales, permisos y producción. La prueba demanda HMAC real de laboratorio, no autentica a Samuel ni valida conectividad de la nube o un motor Qwen. No habilitar nada con esta evidencia sola.

## Reproducción (Node 24.24.0)
```sh
node --test supercerebro360/cloud/kairos-superagent/authenticated-order.test.mjs
```
Seis pruebas nuevas, seis aprobadas, cero fallos. Procesos separados y archivos reales temporales, orden y datos sintéticos. No se repitieron las 19 pruebas históricas ni los conjuntos anteriores.

## Evidencia de la ejecución final
Comprobante original leído del archivo persistido en el primer proceso y verificado al reabrir desde el segundo (el fixture se limpia al terminar; esta copia contiene los campos observados, sin firma de acceso ni llave):

```json
{"schema":"sjm.kairos.diagnostic-result.v1","resultId":"kr-f136b65c024385d25140e8ca84627eeb","taskId":"kauth-diag_292dec48-e212-4892-910c-72b0a03c0a91","attemptId":"attempt-0001","diagnostic":"source-integrity-read-only","target":"task-journal.mjs","targetSha256":"cb690a917e3209b4d4dac107a59c728dd4d696257ded5ca77ac8c28ab158af01","runtimeNode":"24.24.0","outcome":"passed","fingerprint":"6e68c18882bdd8121e03d7d74ba0c8bd2e5282a212a8dfb4795a81e748f6100e"}
```

Correlación observada en la misma prueba:

```json
{"requestId":"diag_292dec48-e212-4892-910c-72b0a03c0a91","receiptId":"rec_2de1c3e87e027db31a0f1ee692459166b2cf3bd658d5a35e","executionId":"kr-f136b65c024385d25140e8ca84627eeb","sha256":"c632b2c8e33985635d8548ab725bc988a6341d065ad635bb9d22e60d468024d2","executorFingerprint":"6e68c18882bdd8121e03d7d74ba0c8bd2e5282a212a8dfb4795a81e748f6100e","firstPid":26,"recoveryPid":38,"journalEvents":3,"recoveryExecuted":false,"secondSubmitBlocked":true}
```

Se comprobaron bytes, inodos y marcas de modificación sin cambios al recuperar y al intentar un segundo envío. El ID de orden, el ID de recibo, el ID de ejecución y el SHA256 devuelto coinciden; el registro tiene exclusivamente prepare/reserve/complete. El SHA256 del resultado del contrato es la huella del JSON completo del recibo, y fingerprint es la huella interna del ejecutor (sin dicho campo).

Estado: **cerrado el alcance de laboratorio de Kairós**. Pendiente de Control: validar, en una intervención autorizada por separado, el ingreso privado y la identidad real, usando esta misma prueba como base, sin cambiar la admisión nativa, los horarios ni permisos por este encargo. Presupuesto $0 COP. No hubo candidaturas, Radar, despliegues ni cambios de producción.
