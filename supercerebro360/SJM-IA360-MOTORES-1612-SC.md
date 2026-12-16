# SJM-IA360-MOTORES-1612-SC — continuidad de enrutamiento privado

Fecha: 2026-12-16.

## Trabajo realizado
- Se añadió `supercerebro360/private_motor_route.py`: selección explícita de un único adaptador Qwen local verificado, con `external=False`, sin fallback remoto y una sola invocación.
- El mismo módulo acepta por inyección un adaptador Gemini sintético ya existente; no construye ni registra un proveedor Gemini nuevo. La llamada queda limitada a una pregunta sintética literal, una sola invocación, y requiere una señal de verificación de edad 18+ de procedencia de servidor y confirmación separada de gratuidad.
- Se añadieron pruebas con adaptadores simulados para comprobar selección Qwen local, ausencia de fallback, condiciones 18+/gratuidad, pregunta allowlist y máximo una llamada.
- Se actualizó `.github/workflows/gemini-gate-lab.yml` para ejecutar las pruebas del gateway y del enrutamiento privado.

## Evidencia de fuente
En la rama `lab/sc360-motores-20261215` se confirmó:
- `supercerebro360/providers.py`: solo construye Qwen local desde `SJM_LOCAL_QWEN_MODEL`; Groq/Cloudflare requieren inclusión explícita en `free_only_verified` y credenciales presentes. No se habilitaron.
- `supercerebro360/service.py`: la cadena privada calcula `remote = allow_external and not private and not evidence`; la cadena privada no puede ejecutar motores externos.
- `supercerebro360/gateway.py`: el endpoint existente fuerza `allow_external=False`, `private=True`.

## Límite y estado de la prueba Gemini
No pude localizar ni leer en este repositorio la vista privada v10 ni el adaptador sintético Gemini que Control indica haber montado. Por tanto, no conecté una implementación duplicada, no llamé a Gemini y no afirmo una prueba real. El nuevo enrutador puede invocar el adaptador existente cuando Control lo inyecte y aporte la señal de edad confiable y la verificación de gratuidad desde el backend.
La señal de edad no debe ser un booleano enviado por el navegador; el tipo de contrato en este módulo no sustituye la integración con el proveedor de identidad/edad real.

## CI
Se configuró GitHub Actions para ejecutar:
- `test_gemini_external_gate.py`
- `test_private_motor_route.py`

A la hora de redactar este informe, GitHub no devolvió todavía una ejecución asociada al último commit del workflow; los tests están añadidos pero el resultado de CI sigue pendiente.

## Restricciones respetadas
Sin claves ni credenciales expuestas; sin llamadas externas; sin fallback de pago; sin activar Groq o Cloudflare; sin cambios en producción, permisos, horarios o facturación; sin tocar editor ni Kairós.
