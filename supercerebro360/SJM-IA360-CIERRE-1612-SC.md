# SJM-IA360-CIERRE-1612-SC — evidencia del frente motor

Fecha de revisión: 2026-12-16 (UTC).

## Resultado
La prueba real IA 360 → Gemini gratuito queda BLOQUEADA por el diseño actual del gateway de laboratorio. No se realizó ninguna llamada externa ni se utilizaron claves o datos privados.

## Evidencia de código inspeccionado
Rama: `lab/sc360-motores-20261215`.

1. `supercerebro360/gateway.py` (blob `eb16a2deb3d9821b8bd79edbbbd11d78f99e6a17`): el gateway acepta exclusivamente un JSON con la clave `text` y llama a `service.run(..., allow_external=False, private=True)`.
2. `supercerebro360/service.py` (blob `3bdca7f378953b7b0df06231efc6115462d716b9`): calcula `remote = allow_external and not private and not evidence`. Con los argumentos anteriores, `remote` siempre es False. También evita reenviar evidencia local a proveedores externos.
3. `supercerebro360/providers.py` (blob `11118c587bc865be325fed16a3f8d28ad23a14fc`): configura adaptadores externos para Groq y Cloudflare solo cuando hay claves presentes Y el proveedor figura en `free_only_verified`. Configura Qwen local mediante `SJM_LOCAL_QWEN_MODEL`. No existe adaptador Gemini en este archivo inspeccionado.
4. `supercerebro360/core.py` (blob `e2a575213f57b9ffc60936033b85871e2d63b471`): vuelve a bloquear adaptadores externos si `allow_external` es False o `private` es True; el presupuesto monetario está fijado en cero.
5. El esquema actual del gateway no admite una declaración/afirmación 18+: exige exactamente `{"text": ...}`. Por tanto, esta ruta no permite acreditar la condición 18+ en el propio gateway.

## Pruebas de regresión añadidas
`supercerebro360/test_gemini_external_gate.py` usa un servicio simulado (sin red ni credenciales) para verificar:
- El gateway fuerza `allow_external=False` y `private=True`.
- El campo `age_confirmed_18_plus` no está admitido por el esquema actual.
- Un token inválido no alcanza el servicio.

Estas son pruebas de contrato del bloqueo; NO son una prueba de Gemini real ni de elegibilidad 18+.

## Bloqueo exacto / siguiente requisito
Para probar IA 360 → motor gratuito sin habilitar cobros:
- Identificar y revisar el cambio de protección 18+ del gateway Gemini de laboratorio que debe integrarse (no se encontró en las rutas conocidas de esta rama).
- Añadir un adaptador Gemini explícitamente clasificado como gratuito y verificado para la cuenta/proyecto, con endpoint/modelo permitidos, cuota diaria acotada, límites de entrada/salida y manejo de errores.
- Implementar la señal de edad 18+ en la capa de autenticación/consentimiento de confianza; no confiar en un booleano enviado libremente por el navegador como verificación de edad.
- Mantener el bloqueo por defecto; habilitar solo para una prueba sintética aprobada y con prueba de costo/cupo cero. No se incluyó ni imprimió ninguna clave.
- Ejecutar la prueba real únicamente cuando estén disponibles el adaptador y la verificación de cuenta sin cobro.

## Seguridad / alcance respetado
No se contactó a Gemini, no se realizaron solicitudes externas, no se accedió a secretos, no se modificó producción, permisos, horarios ni facturación. No se tocó editor ni Kairós.
