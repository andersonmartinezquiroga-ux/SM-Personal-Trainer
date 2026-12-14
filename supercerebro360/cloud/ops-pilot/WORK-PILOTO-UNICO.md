# WORK, Control y Súpercerebro · Una orden por piloto

Integración en laboratorio sobre a212ea99c89e72dfb04c493ba3572a12a3e49820. Participaron dos agentes de esta sesión. No se activaron los chats originales, no se modificó producción y no se recibió una admisión nativa.

## Punto de entrada privado

Usar runPrivatePilot de work-control-pilot.mjs como única entrada del anfitrión. La función anterior dispatchHeldOnce solo protege una orden frente a repeticiones de esa misma orden. La nueva entrada añade la comprobación de otras reservas antes de la confirmación privada del dueño y del destino.

Las dos sentencias se ejecutan por separado, cada una con confirmación automática, en un mismo servidor primario con visibilidad completa. Todos los remitentes deben usar la entrada nueva, sin borrar reservas ni liberar intentos. Si hay dos reservas ya confirmadas, ninguna obtiene autorización de envío. Si la primera ya había obtenido permiso, la segunda no puede obtenerlo aunque se pierda la respuesta de la primera.

El adaptador limita la espera de cada llamada al anfitrión. El límite local no cancela por sí solo una escritura ya iniciada en otro sistema. Configurar también un plazo en PostgreSQL y conservar cualquier reserva incierta. Una respuesta tardía no reabre el envío.

## Evidencia

Se ejecutaron 49 pruebas locales con node --test *.test.mjs. La prueba adicional con PostgreSQL usa una base temporal independiente y un remitente sintético. El escenario de órdenes simultáneas fuerza que ambas reservas queden confirmadas antes de permitir la siguiente consulta. El escenario de respuesta perdida abre otra conexión y verifica que no hay reenvío. La operación de reinicio de datos solo pertenece al entorno desechable de pg_virtualenv.

La integración nativa sigue dependiendo de que el anfitrión privado de Control aporte el canal original, la autorización de un solo auxiliar y el registro del comprobante. El límite global permanece cerrado ante cualquier ambigüedad.

[Prueba de PostgreSQL aprobada en GitHub](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49355694493/job/151888777851). Revisión 2cdc64e32a486bd9334b4e05b620a49853cad506. Pasaron los cuatro escenarios de órdenes distintas, incluida la revocación del permiso.
