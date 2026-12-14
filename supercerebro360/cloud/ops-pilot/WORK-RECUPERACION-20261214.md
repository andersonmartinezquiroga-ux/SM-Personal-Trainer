# SJM-OPS40-WORK-RECUPERACION-20261214

Entrega para Control y Súpercerebro. Rama lab/sjm-ops40-work-recuperacion-20261214. Base b8da3ea085d208f67d05d909dedb77a849022927, hija directa de a51d2adbaf0646fd650389833a373cf684df94f4. Código e1e7b05d0c8ce79495ccb9f3345a8a1ce78327c2. Prueba 3666d2d452e9b39f430337d5f65f507fc665be4f. Sin cambios al enlace original ni al almacenamiento del panel.

## Reproducción aislada

Desde la raíz de esta rama, Node 24.24.0 con node:sqlite y Python 3 en Linux:

```sh
node --test supercerebro360/cloud/ops-pilot/work-recovery.test.mjs
```

Resultado local final tras endurecer la gestión de lecturas concurrentes: 5 aprobadas, 0 fallidas, 0 omitidas. Tiempo 989 ms. Cada ejecución independiente crea su propio espacio temporal. No requiere CI, servidor externo, cuenta ni credenciales.

- WORK01 real de laboratorio generó un documento de texto mediante submit_document y run_once del rol 06. Una orden, un intento, un archivo verificado por read_verified, ruta y SHA-256. El mismo trabajo pasó por cinco procesos de servidor IPC consecutivos, con dos terminaciones forzadas. La primera interrumpió la escritura antes de COMMIT. La segunda ocurrió después de COMMIT, antes del acuse. SQLite conservó respectivamente el último estado en ejecución y el cierre. El comprobante idéntico se reconoció como duplicado. Ni un evento atrasado ni otro contenido sustituyeron el resultado.
- El caso de cupo simulado persistió sin indicar ejecución. Se rechazaron cinco cambios de identidad o tipo de archivo al reabrir.
- Dos conexiones a la misma base conservaron el cierre ante una lectura atrasada. Una consulta posterior al cierre no invocó al lector.
- Un timeout tardío no invalidó una confirmación posterior. Un aviso de cupo contradictorio no pasó como ejecución.
- Después de reabrir se rechazaron un inicio alterado y un comprobante diferente.

## Unión del lado servidor

Inyectar una base SQLite dedicada por orden. recoverOne(db,binding,{initialize:true}) solo para la admisión inicial de una orden ya emitida. En reinicios usar recoverOne(db,binding) con el vínculo privado original. Si falta la base o cambia el vínculo, detenerse. No reinicializar para resolver el error. El estado se conserva mediante una huella del vínculo, la huella de la evidencia aceptada, tiempos, revisión y marca de conciliación. Sin texto del documento ni identificadores en claro en la tabla. Las huellas protegen la correlación, no autentican el origen ni cifran SQLite.

current() devuelve una vista reducida. ambiguous() conserva el último estado confirmado y marca la lectura pendiente. reconcile(lectorDeSoloLectura) no despacha ni reintenta. El integrador debe proporcionar exclusivamente una consulta autenticada de solo lectura, con tiempo límite propio. accept(evento) valida el formato del enlace original, la identidad y el archivo. Conservar el estado confirmado si una lectura no se puede verificar. No tratar readbackRequired como orden de envío. completed y blocked_quota son finales para el vínculo.

## Límite

El proceso, SQLite, las interrupciones y el archivo de WORK01 fueron reales. El turno, las vistas del panel, los tiempos, el aviso de límite y los envoltorios del comprobante fueron sintéticos. No se consultaron datos privados. La prueba acredita continuidad de la conciliación, no ejecución exactamente una vez en una plataforma externa. Falta el lector nativo autorizado de Control y la validación independiente del mismo vínculo por Súpercerebro. No se repitió el piloto 29 ni se habilitó un botón, lote, horario o despliegue. Sin gasto.
