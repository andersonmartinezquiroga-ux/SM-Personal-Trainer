# WORK · Integridad del resultado por orden

14 de diciembre de 2026. Rama aislada sobre WORK 7c4462431e8fea8c5005db8e153ba17c92631aaa. Revisión del hallazgo del puesto 35 registrado por Control en 91ccbe0. Sin despacho, escritura en cola real ni cambios de producción.

El caso sintético «other order slot 1» falló con el verificador anterior. Dos referencias coincidentes podían apuntar a otra orden. El verificador ahora exige el identificador hexadecimal de 64 caracteres, el primer intento y el nombre derivado del tipo autorizado por el servidor. Limita a 1 000 000 bytes. Mantiene el HTML por defecto y permite omitir MIME para lectores anteriores. Cuando el verificador recibe mediaType, exige text/plain o text/html según corresponda. No inspecciona el contenido ni autentica el origen. El lector independiente y la comprobación del panel siguen siendo necesarios. Referencias opacas antiguas quedan rechazadas.

## Reproducción local con Node 24.24.0

Desde este directorio ejecutar node --test operations-bound-result.test.mjs work-single-admission.test.mjs. Para la comprobación conjunta copiar a un directorio temporal los módulos de este directorio y añadir únicamente sc-final-pilot-acceptance.mjs y sc-final-pilot-acceptance.test.mjs de la misma ruta en cd2dc0ba00add9404b05aef6ae281d0d2463a851. Incluir el tercer archivo de pruebas en el comando.

Pasaron los 11 casos del ejecutor de Node. Uno contiene 651 comprobaciones internas, 11 originales y 640 combinaciones sintéticas de 40 posiciones, dos formatos y ocho escenarios. Las otras diez pruebas cubren admisión y aceptación. No se ejecutaron 40 auxiliares. No se repitió el piloto.

Para retirar el candidato basta conservar la base de WORK. Sigue pendiente acreditar mediante un lector autorizado que una orden del panel y el resultado pertenecen al mismo turno nativo. Mantener deshabilitado el arranque masivo.
