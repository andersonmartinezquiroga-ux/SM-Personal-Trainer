# SJM-WORK-1612-EJECUCION-NUBE · Entrega a Control

**Fecha:** 16 de diciembre de 2026. Base exacta `b80e37a909687cf6d5eed8222fdaab36e8525461` (integración OPS40 más comprobación de vigencia). Frente aislado de WORK, sin cambios en IA 360, cliente Kairós, Radar, acceso del titular, producción/main, permisos, horarios ni facturación. No usa modelos, red ni acciones externas. No se declara un servicio de nube operativo.

## 1. Contratos existentes, reutilizados sin nueva cola

| Pieza original | Reutilización y límite |
|---|---|
| `work-single-admission.mjs` (onePilot, pilotKey) | Admisión exclusiva del trabajo de texto fijo; clave única, una fila `command_jobs`, validación del permiso en el anfitrión. El SQLite adjunto ya existente representa el contrato local de la cola. |
| `delivery-lab.mjs` | Se añade modo exclusivo `--independent-queue` para un directorio privado marcado; conserva la admisión, UPDATE condicional, diario `single-attempt.json`, lectura independiente y archivos. No crea un hijo al admitir. No permite mezclar el modo anterior con el nuevo. |
| `delivery-worker.py`, `work/work01.py` | `IndependentReserved` extiende `Reserved` y llama al `Worker.run_once(role='06')` original. El supervisor sondea la misma fila existente; no hay tabla jobs nueva, un segundo ejecutor de herramientas, navegador, servidor HTTP ni cola alternativa. |
| `work/execution_lock.py` + `work/document_tool.py` | Bloqueo local de proceso ya existente; renderizado determinista, escritura temporal y reemplazo atómico. Se sincroniza archivo y directorios antes de confirmar terminal. |
| `result`, `evidence`, `deliverables/<job>/1/documento.txt` | Mismo ID, intento y contenido fijo; SHA-256 calculada sobre bytes y comparada. Se devuelve un recibo estable derivado de los campos persistidos (no un ID de turno nativo), incluyendo identidad y tiempo de cierre. El cliente no recibe una ruta privada. |
| `control-private-claim.sql`, `control-pilot-cap.sql`, `control-owner-binding-read.sql` | Contrato remoto previo de PostgreSQL: retención `needs_authorization`, clave de solicitud, reserva UUID, confirmación de tope, JSONB, vigencia de asociación servidor/orden. El SQLite de laboratorio no equivale a esa tabla remota. No se ejecutaron esas sentencias en Supabase ni se añadió DDL. |

Dependencias del ensayo: Linux, Python 3.12.16 (biblioteca estándar: sqlite3, fcntl, hashlib, subprocess), Node 24.24.0 (node:sqlite, crypto, fs). No partidas de costo, librerías nuevas ni inferencia. Las pruebas de regresión heredadas tienen dependencia Playwright instalada para importar su arnés, no abren navegador.

### Estado y recuperación

El anfitrión *de laboratorio* suministra al proceso de admisión su capacidad efímera por stdin y el plazo máximo de cinco minutos por argv, no datos de un cliente remoto. Esto **no autentica al titular real**. La reserva conserva `mode`, `admittedAtMs` y `authorizationExpiresAtMs` en la fila y el testigo. Se comprueba vigencia al reservar y justo antes de la primera ejecución. Nueva sesión de lectura no prolonga la autorización original.

- `queued`: una sola reserva con testigo durable; todavía no acredita ejecución. La admisión puede terminar inmediatamente. Supervisor separado, acotado 1–120 s, puede comenzar antes o después. No se activa automáticamente en nube.
- `local_running`: registra inicio con milisegundos, una reserva y bloqueo de rol 06. En lectura independiente sin señal de proceso se devuelve `readback_required` (no se infiere actividad a partir de la fila).
- `verified`: únicamente tras terminal correlacionado, comprobación de reloj, intento, ruta canónica, tamaño, contenido y huella de los bytes. Reabrir y repetir admisión no reescribe ni ejecuta si ya terminó.
- Caída con archivo ya escrito: dentro del mismo bloqueo, se verifica y sella ese archivo, aun si expiró el permiso después de haber comenzado. No vuelve a ejecutar el renderizado.
- Caída sin archivo: únicamente para este trabajo puro y determinista se permite hasta una recuperación bajo la **misma** reserva, si sigue vigente la autorización. No se promete una sola invocación física de CPU ante una caída en medio de la computación. Lo probado es una reserva, una publicación de documento y un resultado terminal, no exactly-once para acciones externas.
- Límite, caducidad antes de comenzar, resultado de admisión incierto, fila o testigo ausentes/contradictorios: bloquear sin nueva reserva. Si se pierde el testigo y la cola a la vez no hay garantía; no restaurar a ciegas. Una caída entre la transacción de onePilot y el compromiso de la reserva queda por confirmar, no se vuelve a admitir. No borrar estado para recuperar.
- Falta de almacenamiento duradero equivalente al disco local o bloqueo compartido entre instancias remotas impide promover el ensayo.

## 2. Reproducción exacta (sin navegador)

Desde `supercerebro360/cloud/ops-pilot`. Todos los directorios de pruebas son temporales, de acceso privado y no apuntan a ninguna base real.

```sh
python3 -B delivery-independent-test.py
python3 -B work-console-test.py
python3 -B work-restart-test.py
python3 -B delivery-disable-test.py
python3 -B delivery-contention-test.py
```

Prueba manual en una carpeta NUEVA, local y desechable (no use la carpeta de otro piloto ni la borre mientras el ejecutor la usa):

```sh
ROOT="$(mktemp -d)/work"
python3 -B delivery-independent-cli.py "$ROOT" init
python3 -B delivery-independent-cli.py "$ROOT" admit
# Aquí ya terminó el proceso de admisión.
python3 -B delivery-independent-cli.py "$ROOT" serve --seconds 30
python3 -B delivery-independent-cli.py "$ROOT" read
python3 -B delivery-independent-cli.py "$ROOT" read
```

También se puede lanzar el supervisor primero desde una segunda consola local. El comando de admisión nunca inicia el supervisor. Si el recibo se pierde, usar read sobre la misma carpeta, no crear otra ni repetir el trabajo. Si el ensayo queda por confirmar, conservar todo.

## 3. Evidencia local comprobada

16 casos de la suite nueva cubren: cliente que sale, trabajador ya sondeando, dos admisiones paralelas y dos ejecutores, espera agotada con reserva ya comprometida y proceso de admisión eliminado, expiración antes/durante el relevo, autorización errónea, SIGKILL después de reclamar y después de crear el documento, recuperación posterior a expiración solo por lectura de bytes ya escritos, límite de recuperación ante segunda caída, rechazo de comprobante ajeno y bytes alterados, testigo alterado, fila/archivo de cola perdidos, rollback de reserva y admisión incierta. Las cuatro suites heredadas seleccionadas emitieron ocho resultados PASS. Diez repeticiones adicionales del escenario de concurrencia pasaron antes del último endurecimiento de lectura de cola ausente.

Ejemplo real de la consola local (datos exclusivamente sintéticos): un documento de 38 bytes, comando 1, intento `e84dff81-9259-4591-9769-90e775307512`, SHA-256 `4ab323e4bd4a3afb305cd3fe1e4d384f98c2721cf1c30b9280f4b8ec3172fa28`, recibo `3ae6db62b6fce09dc76021ac0cc764b5e3f83538915c897726f29d13f0669ca2`. Dos lectores independientes devolvieron el mismo JSON; una segunda admisión devolvió el mismo recibo. Se eliminó únicamente esa carpeta temporal al finalizar la prueba. El recibo es del proceso de laboratorio, no una orden real ni un acuse del proveedor de ChatGPT. El proceso real de WORK01 corre en el entorno de ejecución de prueba sin navegador, no un servicio en Render/Vercel.

## 4. Bloqueo de nube y único siguiente paso

Se consultó únicamente el inventario de Render en lectura: aparecen `sjm-playwright-executor` (Docker, free, rama sjm-executor-render) y `sjm-kairos-lab-alterno` (Node, free, rama feature/kairos-render-lab-v1), ambos web_service y no suspendidos. No hay background_worker de WORK01 en el inventario; en esos dos registros no aparece disco persistente. No se comprobó ninguna ruta autorizada, aislada y de costo cero de WORK01 en esos servicios; no se reutilizaron ni modificaron. Supabase reportó sjm-control ACTIVE_HEALTHY, pero el intento de lectura de metadatos de las dos tablas de esta tarea en transacción READ ONLY falló con "Connection terminated due to connection timeout". No se consultaron filas de Radar, ni se escribieron datos, ni se cambiaron permisos.

**Paso único de aceptación remoto a cargo de Control:** conectar este candidato al anfitrión existente expresamente autorizado para el trabajo sintético y costo total cero, adaptando *solo* la implementación de la cola/almacén al contrato PostgreSQL y autorización vigentes ya existentes, con exclusión entre procesos/instancias y persistencia comprobada. Hacer una sola prueba remota: admitir, cerrar cliente, observar un proceso de WORK01 y su byte persistido, reiniciar el proceso y leer el mismo recibo por el canal autorizado. Si no existe anfitrión, acceso de cola/almacén y exclusión duradera comprobables sin nuevos permisos o costo, mantener bloqueado. No promocionar esta rama, no activar servicios o agendas, no usar el servicio de Kairós ni el de Radar, no presentar esta prueba como nube productiva.
