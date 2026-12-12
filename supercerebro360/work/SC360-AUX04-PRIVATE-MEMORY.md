# Auxiliar 04 — memoria de conversación, piloto local

Base WORK 054: 4f9caa004c21ed57a25f9f6b96435710df2d6f75. Sin datos personales, endpoints nuevos, despliegue, navegador, MacroDroid ni Radar Mundial. No reemplaza el snapshot cifrado del navegador.

- El flujo existente `make_chat(model)(pregunta)` no crea archivo ni retiene historial.
- La integración Python recibe opcionalmente `PrivateChatMemory(root_privado_existente, owner_key)` en `make_chat`. La clave local tiene 32 bytes, es estable y debe mantenerse fuera del repositorio, sin compartirla con el modelo; la conversación usa un ID aleatorio opaco de 32 dígitos hexadecimales.
- En cada llamada, `use_memory=True` agrega hasta dos turnos acotados del mismo espacio e hilo al modelo local; no guarda. `retain=True` guarda un intercambio completo después de una respuesta válida; no carga historial. Se pueden elegir ambos explícitamente. Los dos son falsos por defecto. No se registra ni se envía fuera del proceso salvo el contexto aceptado al transporte de modelo local ya existente.
- Carpeta de laboratorio 0700 y archivo SQLite 0600; rechazo de enlaces y archivos compartidos por modo/propietario. El espacio se deriva de la clave con HMAC y no comparte consultas con otros hilos/espacios. **No es cifrado en reposo**; una persona con acceso al disco bajo la misma cuenta del sistema puede leer el SQLite. No utilizar para datos personales o sensibles de producción. Sin clave estable no se recupera la vista autorizada; no hay copias automáticas.
- Retención acotada: 12 turnos por conversación y 120 por espacio. Borrado explícito y scoped con `forget(id,consent=True)`; no garantiza eliminación de copias de seguridad externas.

```sh
cd supercerebro360/work
PYTHONPATH=.. python3 -m unittest -v test_private_chat_memory test_local_chat
```

Los fixtures utilizan texto sintético y transporte de modelo inyectado. La persistencia SQLite, sus permisos y el reinicio por subproceso son reales; la integración con Qwen real, el control de acceso de una futura ruta HTTP, memoria semántica permanente y el Motorola no se acreditan aquí.
