# SJM360-MEMORIA-DISCO-20261212 — laboratorio SQLCipher
## Base revisada
- WORK 057: `lab/sc360-cierre-integrado-057`, commit `c5d7c09462f13aa4109e8ff05c47a3945bf27f15`.
- La memoria previa `PrivateChatMemory` usa SQLite estándar, HMAC para namespace y permisos 0700/0600; no cifra el contenido.
- La aceptación WORK 056 ya aprobó SQLite real y reinicio de proceso, pero declaró explícitamente que el archivo permanece sin cifrar. No se repiten las pruebas Qwen ni se modifica el adaptador existente.
## Candidato evaluado
SQLCipher Community Edition + `sqlcipher3==0.6.5` (DB-API para SQLCipher 4.x, Python >=3.9). El wheel empaqueta SQLCipher; su build declara `SQLITE_TEMP_STORE=2`. La capa nueva es una subclase compatible con `PrivateChatMemory`, separada en `.sc360-private-chat-sqlcipher/memory.sqlite`; no abre, migra ni sobrescribe la base previa en claro.
La clave sintética de 32 bytes se convierte a passphrase hex de alta entropía y SQLCipher aplica su KDF documentado. La clase exige clave, usa URI `mode=rw`, verifica clave con lectura real de `sqlite_master`, exige `TEMP_STORE=2` y `temp_store=MEMORY`, y solo usa WAL. La clave nunca se guarda en disco, argumentos, entorno o logs. En una integración real deberá proceder de un almacén de claves del sistema; no se ha implementado ni autorizado ese almacén.
## Pruebas ejecutadas y salida
- Rama: `lab/sc360-memory-sqlcipher-20261212`
- Commit de aceptación: `ce2a5f48d50fdc4f121ec18354eda2775000f4c3`
- GitHub Actions: run `49064653234` — SUCCESS.
- Runner: Ubuntu 24.04, Python 3.12.3.
- Driver: `sqlcipher3==0.6.5`; motor reportado: SQLCipher `4.20.0 community`, SQLite `3.54.1`.
- Salida: `Ran 4 tests in 1.084s — OK`; `status=PASS`; `personal_data=false`; `production=false`; `qwen_tests_repeated=false`; `radar_touched=false`.
- El diagnóstico nativo de rechazo de clave de SQLCipher se capturó y se escaneó como archivo de registro; no contenía la frase sintética ni la clave.

El workflow instala una versión fijada con wheel binario y ejecuta solo la aceptación SQLCipher. No inicia Qwen, no toca Radar ni accede a servicios de producción.
1. Marcador sintético dinámico guardado en la base cifrada.
2. Lectura binaria del archivo principal, WAL, SHM y rollback journal mientras están presentes; búsqueda del marcador.
3. SQLCipher exige build `TEMP_STORE=2` y activa `temp_store=MEMORY`; se fuerza ordenación y tabla temporal, y se comprueba que el directorio temporal no recibe archivos.
4. Registro genérico sin texto de conversación, lectura y recuperación desde un proceso Python nuevo; clave y marcador solo por stdin del subproceso.
5. Clave incorrecta: falla en la primera lectura de página y los bytes del archivo principal permanecen idénticos. Clave ausente: rechazo antes de abrir o crear, bytes idénticos.
6. El adaptador es instancia de `PrivateChatMemory` y lo acepta el `make_chat` existente con transporte sintético.
## Límites
No hay migración de la base en claro, integración de un keystore real, interfaz ni uso en producción. La prueba acredita el comportamiento del artefacto SQLCipher instalado en el runner, no la seguridad de un dispositivo Android, del swap/crash dumps o del futuro gestor de claves. Si cualquier comprobación falla, se detiene el candidato y se informa el bloqueo; no se crea cifrado casero.
