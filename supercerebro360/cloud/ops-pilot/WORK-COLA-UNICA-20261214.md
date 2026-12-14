# SJM-OPS40-WORK-COLA-UNICA-20261214

Entrega aislada para Control y Súpercerebro en lab/sjm-ops40-work-cola-unica-20261214. Base compartida c2f72f5860c833229871a95bdba7f1a928750495. Se importó exclusivamente work-recovery.mjs de e1fcd5c09ce3b5e259a042c9373f5efb59777c03 con blob idéntico 97e8c9cf4674d6f1c755334e7219a5621c1b4879. El enlace de texto ya coincidía en ambas ramas. Código e5e17626c3bc043430377aaf987445682eb16bfd. Prueba 513e5c1d93cc74d9e4f87ead04cc28f167174145.

## Reproducción

Desde la raíz, en Node 24.24.0 con SQLite integrado:

```sh
node --test supercerebro360/cloud/ops-pilot/work-single-admission.test.mjs
```

Resultado local final: 6 aprobadas, 0 fallidas, 0 omitidas en 362 ms. Datos exclusivamente sintéticos. No se ejecutó la batería de recuperación ni se lanzó un auxiliar.

1. La superficie exige el verificador del dueño en el servidor tanto para ingreso como lectura. Rechaza falta de sesión activa, confirmación, identidad única, costo, pausa o política incompatible. El cliente solo entrega acción y clave fija. No puede escoger orden, actor, texto ni destino.
2. Se simuló pérdida de respuesta después del commit y se cerró la conexión. Una sola solicitud y una relectura devolvieron el mismo ID 71 de laboratorio. Si ambas respuestas faltan se mantiene readback_required. Usar resume=true después de un resultado incierto.
3. Un fallo de escritura revirtió la admisión. Una fila incompatible con la misma clave bloqueó el ingreso.
4. Una marca completed de la cola sin prueba produjo readback_required. Solo el enlace validado y la evidencia independiente permiten running y completed. La lectura tras reabrir conservó el cierre. El cambio del número de orden quedó rechazado.
5. Dos hilos y dos conexiones compitieron por la misma orden. Una sola fila nueva, mismo ID. La fila de diagnóstico de prueba conservó su estado.
6. La superficie rechazó respuestas de otra clave, resultados contradictorios y habilitación masiva.

## Correspondencias para Control

Una réplica SQLite desechable de las columnas pertinentes de sjm_ops.command_jobs es la única cola del ensayo. Se consultó solo metadato de columnas y restricciones de PostgreSQL. La tabla work_recovery guarda el comprobante de continuidad, no distribuye órdenes. La clave fija global protege el piloto por UNIQUE(request_key). No cambiarla para reintentar. La inserción usa parámetros y transacción. No ejecutar este adaptador SQLite directamente en Supabase.

El ID numérico se conserva como commandId. El servidor debe acreditar por separado el ID de contenido WORK01, el turno, el auxiliar y el comprobante. El campo batch enlaza la clave fija y el commandId separados por dos puntos. Slot 1 y verificación de un texto corresponden solo al contrato de laboratorio. El prototipo no obtiene credenciales ni selecciona chats. El verificador de propietario, la política, el mapeo privado, los eventos de turno y la prueba del documento son entradas de ensayo. No conectar correlate a JSON del navegador.

## Bloqueo real

No hay una entrada autorizada comprobada del panel para admitir esta acción de Operaciones en command_jobs ni un lector autenticado que la relacione con un turno ejecutivo. El diagnóstico de Control y organizar tareas tienen alcances distintos y no se reutilizaron para despachar. Control debe contrastar el mapeo en su entorno autorizado y Súpercerebro validar la evidencia del mismo trabajo. Sin orden real, publicación del panel, despliegue, permisos nuevos, horarios, gasto ni arranque masivo.
