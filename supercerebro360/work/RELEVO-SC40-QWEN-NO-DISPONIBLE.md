# SJMSC40-CIERRE-20261213-07 — Qwen no disponible en IA 360

**Resultado de aceptación: APROBADO en laboratorio.**

## Evidencia comprobable

- Rama: `lab/sc360-closure-056-ia360-memory-ui-sqlite-20261212`
- Commit probado: `13c196069d034d6739ca87de0435cdc522841f8f`
- Workflow aislado: [49146608648 — SUCCESS](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49146608648)
- Contrato: `SJM-SC40-QWEN-UNAVAILABLE/1`

La prueba sirvió la página real `IA360_LOCAL_PAGE` desde el servidor WORK real en `127.0.0.1`. El catálogo local de modelos fue fijado deliberadamente como vacío, por lo que `qwen3:4b` no figuraba instalado.

La interfaz envió la consulta al endpoint autenticado de WORK. El servidor respondió HTTP `503` con `model_not_installed`. La interfaz mostró exactamente:

> El motor local no está disponible.

La zona de respuesta quedó vacía. No se generó ni mostró una respuesta de reemplazo.

## Salida de CI

```json
{
  "status": "PASS",
  "contract": "SJM-SC40-QWEN-UNAVAILABLE/1",
  "interface": "actual default IA360_LOCAL_PAGE JavaScript served by WORK",
  "http": "actual authenticated WORK HTTP on 127.0.0.1",
  "model_catalogue": "empty; qwen3:4b absent",
  "api_status": 503,
  "api_error": "model_not_installed",
  "visible_status": "El motor local no está disponible.",
  "fabricated_answer": false,
  "answer_rendered": false,
  "inference_calls": 0,
  "memory_access": false,
  "external_inference_calls": 0,
  "personal_data": false,
  "production": false,
  "device_tested": false
}
```

## Alcance y distinción

- **Real:** servidor HTTP de WORK, ruta de API autenticada, respuesta 503 y JavaScript real de la página IA 360.
- **Simulado deliberadamente:** catálogo vacío de modelos, para representar que Qwen no está instalado.
- **DOM:** simulado mediante Node VM; no es una prueba visual en navegador gráfico.
- No se arrancó Ollama ni se descargó Qwen en el workflow aislado.
- No se llamó a un servicio de inferencia externo; cero llamadas de inferencia.
- No se accedió a memoria, no se usaron datos personales, dispositivos ni producción.
- El repositorio es público; el workflow aislado usó un runner estándar de GitHub Actions, sin compra de servicios ni gasto personal COP.

## Pendiente concreto

1. Verificar por separado la variante en que Ollama está apagado o no responde (conexión rechazada). Esta aceptación cubre modelo ausente del catálogo, no servicio Ollama detenido.
2. Verificar visualmente el aviso en navegador gráfico de escritorio, dentro del laboratorio. No se probó teléfono.
3. Mantener el estado de indisponibilidad como bloqueo: no sustituirlo por una respuesta fabricada ni habilitar producción.

## Nota de ejecución

La aceptación dedicada de SC40 ejecuta únicamente esta prueba de indisponibilidad y no toca memoria. Al añadir la prueba a la pipeline compartida, esa pipeline general también ejecutó automáticamente su regresión sintética de memoria existente; no se usó esa regresión como evidencia de este encargo. Su etapa posterior de Qwen real expiró por el límite de 45 segundos del subproceso de interfaz. El workflow aislado de SC40 terminó correctamente.

**Conclusión:** cuando el catálogo local no contiene Qwen, la interfaz informa que el motor no está disponible y no inventa una respuesta. Resultado aprobado solo para el escenario probado de modelo ausente.
