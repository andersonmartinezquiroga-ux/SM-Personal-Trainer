# SJM-WORK-CONTINUIDAD-RENDER-1612

## Contrato y alcance

Base inmutable del piloto: `64ec90da419e6dc3da6eb8f2d075f8ce128b841c`, rama `proof/ia360-render-receipt-20261216`. Se reutiliza la tabla y fórmula ya existentes en `kairos-route.mjs`, sin alterar el servidor, rutas, autenticación original, ejecutor o cola:

* Identidad = `kairos-` + primeros 48 hex de SHA256 de `['v1', team, project, deployment].join(':')`.
* Comprobante = SHA256 de JSON.stringify(['render-kairos-v1', identity, resultText]); se conserva resultText íntegro, sin reserializar.
* Solo fila completada de slot 1, misma identidad, mismo resultado, mismo vencimiento de admisión; no se devuelve autorización de ejecutar.
* La huella adicional del archivo cubre también slot, estado y vencimiento. Ambas huellas deben estar ancladas por separado en una fuente de confianza; un SHA sin autenticación no acredita procedencia. No se recupera una orden incompleta ni se permite sobrescribir una fila ocupada.
* El destino debe estar aislado, con el esquema original y ejecutor detenido. No arrancar el servidor contra un destino vacío si falta o no se confirma el respaldo. La ausencia simultánea de respaldo y ancla no es recuperable. No hay endpoint de copia/restauración ni nueva credencial.
* `copyReceipt({db,scope,expectedReceipt})`; `restoreReceipt({db,archive,scope,expectedReceipt,expectedArchiveSha256})`. Adaptador ya usado por el piloto: db.query(sql,params) -> {rows}. La restricción única de slot e identidad y ON CONFLICT DO NOTHING protegen contra repetición; SELECT posterior verifica la fila exacta. El operador debe aportar identidad autorizada y ambas huellas de una fuente confiable. No utilizar la propia copia no verificada para obtener esos valores.
* Copia de un comprobante completado, no recuperación de una base completa ni del otro piloto de cálculo. No extrae ni ejecuta resultados reales.

## Una prueba focalizada realmente ejecutada

```sh
cd ia360-render-receipt-lab
node --test receipt-archive-test.mjs
```

Node 24.24.0, SQLite 3.54.1 mediante node:sqlite, archivos en carpeta temporal, sin dependencias de red. El SQL coincide con el contrato PostgreSQL existente; NO se probó el motor PostgreSQL/PGlite o el proveedor remoto en esta intervención. La prueba crea exclusivamente una fila sintética completada, copia a un archivo privado local, cierra y borra la base fuente, restaura en una base separada, repite restauración, cierra y reabre, y verifica una sola fila inalterada. Rechaza alteración del vencimiento, resultado, identidad ajena, huella de archivo ajena, comprobante ajeno y slot ocupado en estado running. El vencimiento sintético ya pasado (1) no se amplía; no se ejecutó el diagnóstico ni el cálculo. Una prueba nueva aprobada, cero fallidas; no se repitieron pruebas anteriores. La carpeta temporal se eliminó al terminar.

Evidencia observada:

```json
{"identity":"kairos-1ee0d1718531d35ada0f183b7a15a2d28a1137875dc27648","receipt":"1fbd827f16e1ddba7d50853881da0e02e8d3dd31d6fd83cb2223e133e8246a5f","archiveSha256":"07be30272a643e1e171cc824337630e8c9cfcd53e5473170b6e37c6044ec7298","sourceDeleted":true,"reopened":true,"restoredRows":1,"expiredDeadlinePreserved":1,"diagnosticsExecuted":0}
```

## Inventario remoto de solo lectura, sin consultar filas ni secretos

* Render: la única instancia PostgreSQL listada es ia360-render-receipt-db-kyv3, plan free y expiración 2027-01-15 21:33:45 UTC (16:33:45 Colombia). No hay Key Value; el piloto no tiene disco persistente en el inventario. Los nombres de variables configuradas no muestran un almacenamiento de respaldo independiente. Se leyeron únicamente los metadatos, sin conexión a la base activa.
* Vercel: equipo SJM Pruebas, lista Edge Config vacía. No se creó ni habilitó ninguno.
* Supabase: únicamente sjm-control, ACTIVE_HEALTHY, base activa excluida expresamente; no se consultó ni modificó su contenido.
* D1: sin conector D1 disponible en esta sesión; acceso Wrangler revocado según orden del titular, no se intentó usarlo. No hay endpoint HTTPS de escritura/lectura limitado al comprobante confirmado/autorizado para esta intervención. No se pidieron ni crearon tokens.
* GitHub: repositorio de trabajo de visibilidad pública, permitido para código y evidencia estrictamente sintética; NO es un almacén privado de resultados reales. No se usó como respaldo real.

Bloqueo exacto: ningún destino externo gratuito, privado y de alcance restringido para este piloto se ha verificado como disponible y autorizado. **No está resuelta la caducidad remota.** El candidato offline solo demuestra el mecanismo de copia/restauración; no se promete permanencia ilimitada.

## Siguiente y único paso de aceptación

Control debe disponer de un destino ya autorizado, gratuito, aislado del resto, con alcance solo al comprobante (por ejemplo, un recurso D1 por HTTPS si el titular confirma el alcance, escritura/lectura y costo cero) y un ancla confiable separada. Antes del vencimiento de Render, probar una sola copia sintética por el canal privado autorizado, recuperar el mismo archivo y huella, restaurar exclusivamente en un destino PostgreSQL de laboratorio separado y verificar el mismo receipt, una fila y el vencimiento original. No iniciar el ejecutor hasta validar restauración. No tocar base activa, producción, credenciales, facturación, permisos, Radar, horarios ni main. Si el canal no existe, detener y reportar sin ampliar acceso.
