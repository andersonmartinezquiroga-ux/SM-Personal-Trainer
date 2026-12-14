# Auditoría de los 40 puestos de Operativo

14 de diciembre de 2026. Rama lab/sjm-ops40-work-auditoria-20261214, base 3eaa5690070a6d2eef02c84f8df8122e42ce83ba. Sin cambios de producción.

## Resultado observado

La consulta agregada de solo lectura en la cola de Control encontró cero órdenes del piloto y cero vínculos de turno para ese contrato. El número de auxiliares activos en otros canales sigue siendo desconocido. El relevo de Control 6810da8d64a51866f3c29f071886ca7dd90c3928 confirmó el navegador local y dejó pendiente la vía de despacho autenticada.

## Corrección

Antes del cambio fallaron tres pruebas de regresión. El resumen aceptaba tiempos fuera del intervalo individual, reutilización de turnos o referencias y datos terminales en una ejecución todavía abierta. Ahora rechaza duplicados y deja sin comprobar las filas contradictorias.

El servidor puede pasar a auditRoster la nómina privada de 40 posiciones, las pruebas originales disponibles y el verificador independiente del proveedor. La función solo lee el conjunto entregado. No consulta chats, no despacha y no modifica la cola. El modo de laboratorio cuenta resultados sintéticos por separado. El modo real exige evidencia del panel y una función de atestación de confianza por cada posición. No conectar a solicitudes directas del navegador. El resumen no contiene identidades ni rutas y no habilita el inicio masivo.

## Reproducción

Ejecutar `sh work-check-local.sh` desde esta carpeta. Pasaron 31 pruebas de Node y ocho escenarios de Python. Las siete pruebas nuevas se pueden repetir con `node --test work-roster.test.mjs`.

Con datos sintéticos, 40 informes de finalización produjeron 40 documentos válidos. Tras alterar un documento quedaron 39 válidos y 40 informes. En ambos casos hubo cero aceptaciones reales. Una prueba con el mismo identificador de admisión en dos posiciones se detuvo antes de consultar al verificador.

## Pendiente

El primer recorrido real depende de una orden autenticada del panel, de la admisión del proveedor en el turno exacto de un auxiliar existente y de la lectura independiente de su resultado. Ninguna prueba de este lote sustituye esa evidencia. La rama se puede descartar sin migraciones.
