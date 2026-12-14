# CONTROL y OPERATIVO · Cierre parcial de laboratorio

Base 88990fca33c53d25253b98f4663a979ac87b07c1. Rama lab/sc360-work-integral-20261213. Código probado fe3c7790caa804ed21e12cc324d7c2ea38f41bce. Prueba adicional 453b46cf9ce55d2d4b6dd63ab9dca1f4b0a468be. Solo adiciones. Integrar los módulos Python sin activar el flujo de laboratorio en otras ramas.

## IA 360 y memoria
[Job 151330476818](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49192418080/job/151330476818) ejecutado por fb64546d2079ce746a903b3cde2272a8bcff35b7. En supercerebro360/work con el entorno de .github/workflows/sc360-work-integral.yml se ejecutó `PYTHONPATH=.. python3 acceptance_integral_lab.py --model`. Dos llamadas HTTP /api/chat-memory con clave binaria efímera, segunda instancia del servidor y pregunta sin el código sintético. Sin navegador. No se habilitó SQLite sin cifrar.

```
PASS IA360 SQLCipher reopen recall=true digest=359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7
seconds=13.823 python_peak_kib=36124 child_peak_kib=0
qwen3:4b    359d7dd4bcda    3.2 GB    100% CPU     4096       llamacpp    4 minutes from now    
```

El tamaño de Ollama es el del modelo cargado. El pico Python excluye Ollama.

## WORK y contrato de OPERATIVO
Resultados locales de pruebas nuevas desde supercerebro360/work.

```
PYTHONPATH=.. python3 acceptance_integral_lab.py
PASS parallel=2 killed=1 restarted=1 final_outputs=2 stale_write=rejected
PASS MCP work_status 401 403 413 400 deny_run
seconds=0.944 python_peak_kib=17536 child_peak_kib=17024

PYTHONPATH=.. python3 acceptance_fleet_lab.py
PASS roles=5 jobs=49 duplicate_submissions=80 idle_restarts=2
PASS isolated_applications=2
seconds=1.092 max_child_kib=17408
```

integral_lab.supervise(fleet(root), stop) mantiene cinco procesos mientras vive el coordinador. Tres reinicios máximos por proceso con espera creciente. Usar solo una raíz sintética aislada. La interrupción probada ocurrió después de reservar y antes de escribir. No certifica caída después de un efecto externo ni reinicio del equipo.

Para OPERATIVO, status_api(worker, token) devuelve servidor HTTP local por aplicación con clave aleatoria independiente secrets.token_urlsafe(40). POST /api/v1/mcp con Bearer y JSON, 4096 bytes, timeout de socket 3 s, sin Origin. JSON-RPC 2.0 initialize, notifications/initialized, tools/list y tools/call. Única herramienta work_status, arguments {"job":"<64 hex minúsculas>"}. Solo lee estado, sin datos del trabajo. No habilitar escritura ni enviar claves al modelo.

Pendiente de validación por OPERATIVO con su cliente y catálogo de APIs. No se identificó una rama de contrato MCP de OPERATIVO. CONTROL debe verificar la integración en su matriz final. Estas pruebas acotadas no certifican operación permanente, recuperación del coordinador ni uso global de recursos. Sin cambios de producción.
