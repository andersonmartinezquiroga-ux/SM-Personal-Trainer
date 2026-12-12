# IA 360 · Puente al motor local de WORK (laboratorio)

- Base WORK 054 `4f9caa004c21ed57a25f9f6b96435710df2d6f75`.
- Nueva vista fija `/ia360/` en el servidor WORK que ya se vincula a `127.0.0.1`. La vista reutiliza el POST `/api/chat`, su control de origen y su clave de sesión.
- No se amplía el origen, no se añade conexión a un proveedor externo, y no se habilitan herramientas. Es una pregunta explícita por solicitud, sin historial ni adjuntos. La clave no se incorpora al HTML, la URL, el cuerpo enviado ni el almacenamiento; se borra del campo antes de llamar al servidor. No se incluye esta vista en la PWA pública.

## Prueba

Desde `supercerebro360/work`:

```sh
PYTHONPATH=.. python -m unittest -v test_ia360_local_page test_work_panel
node --test test-ia360-local-page.mjs
```

12 pruebas Python pasan: HTTP de bucle local real, mismo origen, autorización existente, cuerpo estrictamente limitado y regresión del panel. 2 JS pasan con DOM/transporte simulados, confirmando la petición y los estados de error. El adaptador Qwen del servidor es el existente, pero el transporte hasta Ollama se simuló en esta prueba. El modo real exige iniciar el WORK ya instalado con la opción de modelo explícita `--model qwen3:4b`; no se afirma aquí que una respuesta del modelo haya sido probada.

Para el usuario que ejecute WORK en su propio equipo, la URL es `http://127.0.0.1:<puerto>/ia360/`. Desde un teléfono que no ejecuta WORK localmente, `127.0.0.1` es el teléfono, no el servidor de otro equipo. Falta una ruta móvil privada aprobada, autenticada y probada físicamente. No abrir el puerto a la red ni copiar secretos para resolver ese bloqueo. El historial cifrado del navegador sigue siendo una prueba separada y la vista no lee o retiene memoria Python.
