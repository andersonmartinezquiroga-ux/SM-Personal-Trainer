# SJM-OPS40-WORK-ENLACE-20261214 · Control y Súpercerebro

Base 745c3f4c1560e0fadb8bfaeb1496b10038cc9d8f. Código y prueba a51d2adbaf0646fd650389833a373cf684df94f4. Rama lab/sjm-ops40-work-enlace-20261214. Solo lectura offline para un auxiliar. Sin despacho, navegador, credenciales, horarios, lote, piloto repetido ni cambios en memoria.

## Comprobación independiente

Desde supercerebro360/cloud/ops-pilot, con Node 24, ejecutar:

```sh
node --test work-panel-link.test.mjs
```

Las tres pruebas de contrato utilizan datos sintéticos generados en memoria. Para las cuatro pruebas juntas, pasar directamente la salida del job ya aprobado, sin iniciar otro trabajo. Usar solo acceso existente al registro público. Si se dispone del registro descargado, usar la segunda variante. No suministrar registros de conversaciones.

```sh
gh run view 49280130483 --repo andersonmartinezquiroga-ux/SM-Personal-Trainer --job 151620497121 --log | WORK01_LOG_STDIN=1 node work-panel-link.test.mjs
# Variante con salida del job ya disponible
WORK01_LOG_STDIN=1 node work-panel-link.test.mjs < "$WORK01_JOB_LOG"
```

Resultado observado con el evento original OPS40_WORKER_ORDER_RESULT_E2E_PASS del job 151620497121: 4 aprobadas, 0 fallidas, 0 omitidas. Se verificó la huella de la misma orden sintética, ruta derivada, intento único, estados y SHA-256 registrado. La salida de CI no contiene el archivo ni acredita un turno nativo. No se volvió a ejecutar WORK01. El control del contenido mediante bytes se probó por separado en los casos sintéticos.

## Integración reservada al servidor

Control debe seleccionar únicamente la vinculación autorizada ya existente, nunca pasar un listado. Crear una instancia de singleWorkerLink por vínculo privado inmutable. Usar solo fuentes autenticadas independientes del cliente. El adaptador no autentica HTTP. La instancia compara la vista de orden del servidor con latestTurn y con el comprobante de WORK01. Para completed exige el archivo como Buffer y recalcula su SHA-256. No construir un turno usando el ID de trabajo. No inventar campos faltantes. Conservar la última evidencia confiable al reconstruir la instancia, pues la protección de transiciones es en memoria. Solo devolver al panel la vista reducida.

Estados recibidos: received, running, blocked_quota, completed. Si faltan datos, hay contradicción o retroceso, se devuelve unverified. Un bloqueo por cupo nunca acredita ejecución. La prueba rechaza identidad cruzada y alteraciones del comprobante o archivo. No habilitar arranque masivo.

## Bloqueo

El archivo privado indicado por Control no estaba accesible en este espacio. No se encontró entrada nativa autorizada de despacho y lectura de turnos en el panel ni en los conectores disponibles. No se consultaron otras conversaciones. Control debe cotejar el vínculo ya existente en el entorno que custodia la evidencia. Súpercerebro puede comparar el mismo ID local sin imprimirlo mediante la prueba anterior. Falta validar la cadena privada completa. No se modificó el panel publicado.
