# WORK · Comprobación de la orden retenida

14 de diciembre de 2026. Rama lab/sjm-ops40-work-control-readonly-20261214 sobre 9375fe56a115c9246768f378a136e498d0f4175c. Sin despliegue, cambios de permisos, horarios, despachos o escrituras en la cola.

## Resultado operativo

La consulta agregada del contrato de Control en sjm_ops.command_jobs encontró cero filas candidatas al momento de la lectura. Tampoco se encontró un intento incierto ni un vínculo nativo de este contrato. Este recuento no mide auxiliares activos en otras superficies. No se han importado conversaciones, claves privadas ni identificadores reales.

## Comprobación reproducible

Desde esta carpeta ejecutar `sh work-check-local.sh`. Pasaron 24 pruebas de Node y ocho escenarios de Python. Ejecutar work-control-fixture.sql como una sola consulta de solo lectura para comprobar ocho casos sintéticos en PostgreSQL. Se observaron ocho casos y cero fallos. La consulta usa filas temporales de una expresión WITH sin crear objetos. El lector parametrizado se comprobó también en la tabla existente con una clave sintética sin coincidencias.

## Integración privada

El servidor autorizado entrega a checkHeldReceipt una copia de la evidencia independiente y un adaptador privado. authorize limita la lectura al intento original. rpc consulta exclusivamente metadatos. attestLive debe atestiguar la evidencia original de producción. nativeDigest debe recuperar la huella del turno exacto de la fuente autorizada. No deducirla de la orden. readOnly ejecuta work-control-read.sql con siete parámetros, una conexión de solo lectura y límite de tiempo. El anfitrión debe separar recursos de laboratorio y producción.

El lector compara la orden, la clave completa, el intento, la huella nativa, la huella de los bytes y las fechas de admisión y cierre en segundos. Por diseño, solo contrasta un comprobante ya existente con pruebas externas. Una fila que permanece en needs_authorization no puede otorgar permiso ni certificar ejecución. El lector no crea una orden, no despacha y no modifica la fila. Una ausencia o una contradicción deja el resultado sin confirmar.

## Límite de la entrega

Para validar el recorrido real falta una orden del dueño desde un panel habilitado, el vínculo privado con el proveedor que admite el turno y el comprobante de ese mismo intento. Ninguna automatización consultada proporcionó ese contrato. No sustituir el turno por uno nuevo, un identificador inferido o una orden local. La rama se puede retirar sin migraciones conservando la revisión anterior.
