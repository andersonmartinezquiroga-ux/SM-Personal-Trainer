# Cambio mínimo de laboratorio para una copia Kairós 02

**No importar, instalar ni modificar la macro existente.** No se publica exportación porque el formato concreto de captura del estado HTTP y la coerción de tipos del diccionario no están validados en la versión instalada. El archivo encontrado está desactivado y no tiene ninguna opción de guardado de código HTTP configurada. Lo que sigue es un guion de edición y prueba para una futura copia aislada, no un archivo MacroDroid.

1. Conservar el orden GET de consulta → JSON → condición → notificación lógica → POST de acuse. Usar únicamente la conexión de laboratorio que se autorice; esta entrega no usa URLs privadas, claves ni dispositivos.
2. Crear variables locales distintas de estado HTTP (entero), cuerpo (texto) y diccionario para consulta y acuse. Reiniciar ambos estados, cuerpos y diccionarios al comenzar cada intento; no reutilizar respuestas previas. Hacer que ambas acciones HTTP esperen su propia respuesta; guardar el estado y el cuerpo en sus variables respectivas.
3. Con GET 200 y JSON válido, requerir `ok`, `connected` y `shouldNotify` booleanos **verdaderos** junto a `command.type = ping` e ID válido, no comparar el texto bruto. La ausencia de orden (`shouldNotify === false` y `command === null`) no genera aviso ni acuse. Si MacroDroid convierte un texto o entero a booleano en su comparación, detener la prueba y no habilitar la macro.
4. Conservar por intento el ID recibido, generar `{commandId, result:"received"}` para ese mismo ID y evitar un segundo aviso para una entrega repetida en el ensayo. Concluir «acuse de laboratorio confirmado» solo si el POST propio devolvió 200 y `ok` y `acknowledged` son booleanos verdaderos. El ID se correlaciona al intento que originó el POST, no a un campo supuesto en la respuesta. Ante rechazo, estado anterior, error, expiración o falta de cuerpo: no confirmado. No confundir acuse con ejecución física.
5. Probar con fixture desconectado: booleana real vs. cadena/número, JSON con espacios, duplicados o inválido, HTTP 401/503/410, respuesta anterior a un reintento y GET repetido. Guardar como evidencia el resultado mínimo, no el cuerpo ni mensajes con datos sensibles.

Reproducción de laboratorio, desde `supercerebro360/`:

```sh
python -B -m unittest -v test_kairos_receipt_lab test_kairos_receipt_loopback test_kairos_macro_response_fixture
```

15 pruebas locales, 3 de transporte HTTP real restringido a loopback y 5 de entrada HTTP cruda simulada; MacroDroid, Floot en vivo y Motorola físico quedan no probados. La validación de importación, semántica de tipos y captura real de estado/cuerpo de la copia de MacroDroid debe hacerse en una prueba autorizada por separado.
