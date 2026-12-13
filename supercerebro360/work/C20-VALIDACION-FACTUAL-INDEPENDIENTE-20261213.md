# SJM360 — Validación factual independiente C20
**Fecha:** 13 de diciembre de 2026 (Colombia)  
**Rama aislada:** \`lab/sc360-c20-factual-oracle-20261213\`  
**Commit de código probado:** \`affc4a9d2f5aa09408d4e6c1c7e80780dd1b75e2\`  
**CI:** [49078347934](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49078347934), job \`150967452952\`  
**Resultado:** PASS de laboratorio con fixtures sintéticos; no es aceptación con datos reales ni autorización de producción.

## Alcance estricto

Se trabajó exclusivamente C20, sobre la versión de laboratorio existente y sus módulos \`supercerebro360/collective.py\` y \`supercerebro360/test_collective.py\`.

No se añadió proveedor/modelo, no se volvió a ejecutar Qwen, SQLCipher, concurrencia ni C09. No se tocó \`main\`, producción, despliegues, permisos, Radar ni candidaturas. Costo: **0 COP**.

## Cambio

Se añadió \`DeterministicFactOracle\`, un comparador local puro, independiente de \`invoke\` y del generador. Recibe la respuesta estructurada como JSON (\`facts\`) y evidencia suministrada por separado. Compara valores JSON canónicos; no hace llamadas de red ni de modelo.

- Coincidencia exacta y evidencia para todos los campos: \`status=confirmed\`, \`verified_facts=true\`.
- Discrepancia: \`status=discrepancy\`, resultado general \`incomplete\`, \`verified_facts=false\`. Registra campo, motivo y SHA-256 del valor propuesto y del valor de evidencia; el resultado queda persistido en la memoria SQLite del ensayo.
- Evidencia ausente: \`status=abstain\`, \`reason=no_evidence\`; no confirma.
- Campo sin evidencia correspondiente: \`status=abstain\`, \`reason=missing_evidence_fields\`; no confirma.
- Respuesta no JSON o sin objeto \`facts\`: abstención, no confirmación.

La revisión del rol auditor sigue separada: por sí sola nunca se trata como verificación factual. Cuando no se pasa evidencia a \`Collective.run\`, el campo \`fact_check\` queda explícitamente en abstención y \`verified_facts=false\`. Si se solicita una comprobación con \`evidence=None\`, el trabajo queda \`incomplete\`.

Los valores de las discrepancias no se guardan en claro; el registro conserva el campo, la razón y los dos hashes.

## Casos sintéticos y resultado

| Caso | Respuesta del generador de prueba | Evidencia determinista | Resultado esperado | Resultado CI |
|---|---|---|---|---|
| Coincidencia | \`{"facts":{"population":1000}}\` | \`{"population":1000}\` | Confirmar | PASS |
| Discrepancia | \`{"facts":{"population":999}}\` | \`{"population":1000}\` | No confirmar; registrar diferencia | PASS |
| Sin evidencia | \`{"facts":{"population":1000}}\` | \`None\` | Abstenerse | PASS |
| Campo sin respaldo | \`{"facts":{"population":1000}}\` | \`{"city":"Fusagasuga"}\` | Abstenerse | PASS |

La prueba de discrepancia además lee el registro SQLite y comprueba que el estado \`discrepancy\` y el campo discrepante quedaron persistidos.

## Comando reproducible

Desde la raíz del repositorio:

\`\`\`bash
cd supercerebro360
python3 -m unittest -v test_collective
\`\`\`

El workflow ejecutó exactamente \`python3 -m unittest -v test_collective\` en \`supercerebro360\`.

**Evidencia CI 49078347934:** los cuatro tests nuevos \`test_c20_*\` terminaron \`ok\`; el conjunto aislado de \`test_collective\` terminó **14 tests, 0 fallos, OK** (0.045 s). No se ejecutó la batería Qwen, SQLCipher, C09 ni concurrencia.

## Trazabilidad de roles 01 y 07

Se conserva la corrección de Samuel: los encargos 01 y 07 sí fueron recibidos y devolvieron CI \`49045777205\` y \`49044479422\`. **No se reenviaron** ni se modificó su asignación o registro. Esta tarea no reabre sus pruebas.

## Veredicto C20

**PASS EN LABORATORIO SINTÉTICO; PARCIAL PARA ACEPTACIÓN REAL.**

La prueba demuestra que el generador no se autocertifica: el oráculo determinista bloquea una discrepancia, registra evidencia de la discrepancia y se abstiene si falta respaldo. La integración todavía acepta únicamente hechos JSON estructurados y evidencia que el llamador suministra. La procedencia/autenticidad de evidencia primaria, la conexión con fuentes reales y la cobertura de prosa libre siguen fuera de esta prueba. Las dependencias C06, C09, C10 y C22 no se alteraron.

CRISTO REINA. AMÉN.
