# Auxiliar 06 — Entregable local de texto

Base WORK 054: `4f9caa004c21ed57a25f9f6b96435710df2d6f75`.

En el panel de WORK local: clave habitual → «Entregable de texto local» → título, contenido → confirmar «Encolar documento TXT» → ejecutar siguiente → descargar entregable. Solo escritura de texto suministrado, en el mismo espacio de trabajo y con nombre fijo `documento.txt`. No expone la función a los planes del modelo ni cambia su aprobación. El hash, el tamaño y la ruta se verifican antes de descargar; la cola deja un registro sin el contenido del documento. No enviar datos sensibles a este laboratorio. Sin red externa desde la herramienta, sin proveedores, sin despliegue.

Reproducir: desde `supercerebro360/work`, ejecutar `PYTHONPATH=.. python3 -m unittest -v test_document_tool test_work_tools test_work_panel`.

Alcance: creación TXT en cola y descarga autenticada en loopback. No confirma navegación, integración con IA360, Android, ni ejecución de herramientas decididas por el modelo.
