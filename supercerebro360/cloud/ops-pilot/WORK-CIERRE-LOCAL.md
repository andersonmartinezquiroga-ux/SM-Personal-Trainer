# WORK · Entrega a Control y Súpercerebro

14 de diciembre de 2026 · Laboratorio aislado · Base efc1464376ce86daf4c0d895e598edd213bd57a3

## Resultado

Un clic del panel local o una invocación de consola admite una orden fija de texto. WORK01 produce el documento sin pedir una segunda acción para terminar. El lector comprueba orden, intento, archivo y contenido. Si la fila desaparece y subsiste el comprobante independiente, bloquea el reenvío. No hay garantía si se destruyen ambos registros. El bloqueo de ingreso conserva el trabajo ya reservado.

La sesión usa una clave efímera local por proceso. No demuestra identidad de una cuenta remota. La cola es SQLite local. El panel publicado, Supabase, las 40 conversaciones y sus permisos permanecen intactos. Un documento de WORK01 no se presenta como resultado de un chat.

## Reproducción

Desde supercerebro360/cloud/ops-pilot en Linux con Node 24.24.0, Python 3.12, paquete Playwright, timeout y Codex CLI 0.172.0-alpha.2, ejecutar lo siguiente.

```sh
sh work-check-local.sh
```

Pasaron 16 pruebas de Node y ocho escenarios de Python en esta revisión. Las 651 comprobaciones de integridad están incluidas dentro de una prueba de Node. La regresión del botón ejecutó el JavaScript real, con DOM simulado y servidor y ejecutor locales reales. No se pudo probar el renderizado actual porque falta el binario de Chromium. La prueba anterior en Chromium corresponde a otra revisión.

Para comprobar manualmente el piloto local, elegir el panel con Chromium instalado o usar la consola. Comparten una única carpeta privada de laboratorio en el directorio personal. El documento contiene solo el texto fijo de prueba.

```sh
python3 -B work-console.py panel
python3 -B work-console.py iniciar
python3 -B work-console.py consultar
```

Para cerrar nuevas admisiones ejecutar `python3 -B work-console.py detener`. Conservar la carpeta, la fila, el documento y el comprobante. No borrar datos ni recrear el intento. Para retirar el código, descartar la rama candidata sin fusionar. No hay despliegue que deshacer.

## Control

El lector work-turn-reader.mjs recibe del servidor un vínculo previamente autorizado y un transporte autenticado que correlaciona solicitudes y respuestas. Solo consulta thread/turns/list con itemsView notLoaded, hasta cuatro páginas de 25. Busca el ID exacto, descarta resultados ambiguos y devuelve estado y tiempos en segundos. No certifica el documento. El anfitrión debe limitar el tiempo de espera del transporte. Contrato cotejado con el esquema generado por codex app-server generate-json-schema y la [documentación de App Server](https://developers.openai.com/codex/app-server/).

La prueba con servidor Codex real utilizó un directorio vacío y un identificador aleatorio inexistente. El servidor lo rechazó. La lectura positiva se probó con respuestas sintéticas. No se inspeccionaron historiales privados. Falta demostrar que el proveedor de los auxiliares expone ese contrato, vincular una sesión autorizada y obtener el recibo original de admisión. No deducir el turno por la hora ni elegir el último.

## Súpercerebro

Se incorporó el verificador de cd2dc0ba00add9404b05aef6ae281d0d2463a851 y la prueba de concurrencia de af28ee57833e002ae482f1aade2d767388aef14f. La nueva prueba de contradicciones falló antes de la corrección. Ahora se detiene antes de solicitar atestación ante doce variaciones de estado, identidad, cronología y tipo de archivo. La aprobación real exige la misma orden del panel, intento, admisión, turno, ejecución, bytes leídos independientemente, respuesta al dueño y atestación del servidor. No fabricar los campos ausentes. Mantener la activación masiva deshabilitada y detenerse ante incertidumbre sin reenviar.
