# Relevo a WORK — cierre SJM360, 13 dic 2026 Colombia

## Evidencia cerrada de laboratorio
Candidata exacta `88990fca33c53d25253b98f4663a979ac87b07c1`; workflow `b3c1abc382c90b84ee06121f3ede52d249d8f404`; run 49191811318, job 151328540991, SUCCESS. Logs verificados: Qwen3:4b real, tres sesiones (102,72,84), interrupción real de Ollama, diagnóstico runtime_unavailable sin fallback, reinicio y respuesta RECUPERADO con mismo digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`; overall_passed=true, simulated=false. Informe SHA256 archivo `f4475a782cfafe95821e8e749eb2bf847556c10c5a9d513604195c0392ee47ff`. CPU temporal, sin nube, sin dispositivo físico, no servicio permanente. No acredita la integración Qwen+SQLCipher en el mismo flujo. No sumar a las 258 regresiones anteriores.

## Nuevo encargo WORK — prioridad secuencial
1. Integrar Qwen real en el gateway IA360 con SQLCipher existente: usar transporte local real, conservar consentimiento, aislamiento, reinicio y borrado. Probar por HTTP autenticado con datos sintéticos la inferencia real, persistencia cifrada y recuperación después de detener y reiniciar gateway y motor. Verificar digest y ausencia de fallback. No repetir por separado CI 49190237476 o 49191811318. Mantener producto base intacto hasta evidencia.
2. Continuidad de WORK: supervisor de laboratorio con cola persistente, identificadores idempotentes, cuatro trabajos independientes, caída real de un worker y recuperación del checkpoint sin repetir entregables. No afirmar servicio permanente del equipo titular.
3. C11 MCP: cotejar primero entregas de OPERATIVO 17–20; integrar su adaptador si existe. Si no existe entrega verificable, implementar servidor de solo lectura aislado con allowlist y validación de esquema, rechazo de llamadas no autorizadas y pruebas. No duplicar trabajos activos.
4. Consolidar resultados y entregar a Control rama, commit, comando, run/job, resultados exactos, bloqueos y criterios pendientes. No alterar matriz global sin cotejo.

Restricciones: $0 COP, solo ramas lab, sin main, producción, despliegues, cambio de permisos, credenciales reales, datos personales, teléfono ni Radar Mundial. No delegar fuera de canales autorizados. No acreditar ejecución que no se haya comprobado.
