# WORK 051 — Coordinación técnica y contrato Kairós
Corte 11 diciembre 2026 Colombia. Base exacta WORK 050: 3a26d38751f052cf689262d89be2a967386966e2. Rama de coordinación independiente; no modifica ramas de auxiliares, runtime, producción, permisos, despliegues, macros ni colas. Presupuesto autorizado: 0 COP.

## Recepción de auxiliar 03
Se leyó el inventario C01–C24 en el commit exacto. Comprobación documental independiente: 24 IDs únicos, 24 fichas con los seis campos obligatorios, 0 ciclos en el grafo de dependencias. Estados: 1 prototipo probado, 17 parciales, 6 sin implementación verificable. 0/24 aceptados para producción según WORK 050. Esto valida estructura del inventario, no ejecución de componentes. C01/C02 dependen de C03/C04 en el catálogo; para plan de cierre los proveedores son candidatos alternativos, no obligación de activarlos simultáneamente. No activar proveedor sin verificar costo/permiso.

## Base recuperada para auxiliar 08
Evidencia de configuración: capturas de KAIRÓS 02 MacroDroid: intervalo 5 min, GET phone_poll, análisis JSON, condición shouldNotify truncada, dos mensajes emergentes idénticos, audio, POST. No prueban respuesta real, credenciales válidas ni acuse.
Lectura de código actual Floot SJM CONTROL 360, sin llamadas a endpoints:
- endpoints/kairos/phone_poll_GET.ts: autenticación de dispositivo; actualización de lastSeenAt; devuelve ok, connected, shouldNotify y command. Único comando permitido ping, con id y message. Si no hay comando o vence, shouldNotify=false. Reintento después de 120 s para un despacho sin confirmar.
- endpoints/kairos/phone_ack_POST.ts: requiere dispositivo autorizado, commandId válido y result="received"; confirma solo ping despachado de ese dispositivo no vencido, responde ok:true/acknowledged:true. Repetición de acuse ya registrado responde duplicate:true. 401 no autorizado, 400 entrada inválida, 404 orden no reconocida, 410 vencido, 503 temporal.
Advertencia: GET muta lastSeenAt y puede despachar un ping. No utilizarlo como inspección de solo lectura. Ninguna llamada GET/POST real fue realizada.

## Contrato propuesto para el laboratorio de integración
Separar conversación y acciones: una respuesta de IA no concede autoridad de ejecución. Puente Kairós experimental por adaptador aislado; conservar endpoints y macro actuales sin alteración.
Entrada a receptor de prueba: respuesta sintética con ok, connected, shouldNotify (booleano), command (null o ping con id y message). Solo autorizar notificación y acuse de prueba si ok===true, connected===true, shouldNotify===true y command.type==="ping" con id válido. Comparar booleano analizado, no mera presencia de clave. No ejecutar órdenes genéricas ni comandos sugeridos por modelo. Sin credenciales en repositorio.
Salida de acuse de prueba: commandId igual al id recibido, result="received". No confundir recepción con ejecución de una acción, lectura en voz o comprobación física. No declarar conexión confirmada sin acuse real aceptado.
Pruebas propuestas (no ejecutadas): caso sin orden; ping válido con una sola notificación lógica; booleano falso o texto "true"; tipo no permitido; id ausente/incorrecto; respuesta inválida o 401/503; repetición de mismo id sin duplicar efecto; confirmación de otro dispositivo o ping vencido rechazada; ausencia de confirmación debe permanecer no verificada. Usar fixtures sintéticos y transporte simulado, luego prueba física autorizada separada.
Dueño funcional: auxiliar 08; auxiliar 10 verifica aislamiento. Coordinador valida contrato y recibe evidencias. No se despacha trabajo a auxiliares: CONTROL conserva reparto.

## Integración general
Auxiliar 03: inventario documental recibido, falta verificar implementación y cierre. Auxiliar 08: contrato basado en código existente, no bridge operativo certificado. Auxiliares restantes: no afirmar nuevos avances sin entregables. Priorizar C22/C23/C24, C05, WORK01 y memoria; interfaces pueden desarrollar contra fixtures sin afirmar inferencia real. Entregables deben indicar base, commit, prueba, entorno, resultado, límites y archivos afectados.
Fecha objetivo 14 diciembre; no prometer cierre integral sin aceptación. 42 radares fuera de alcance. Ningún despliegue ni modificación de producción realizada.
