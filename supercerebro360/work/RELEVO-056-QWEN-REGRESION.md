# Relevo de laboratorio: WORK 056 y reparación Qwen

- Coordinación de partida: `b4c2721d56349d6f1c29a11cbd32a5b10384963b`. Su CI integrada original comprobó 229 regresiones, pero la prueba posterior con Qwen del mismo código detectó que los perfiles WORK 01 y 03 proponían una página en vez de una calculadora.
- Candidata integrada reproducible: rama `lab/sc360-closure-056-full-green-20261212`. La regresión comprobó `ae76c6923e41e935011a7430d191149ebcf1ed4c`. Este relevo documental no cambia código.

## Evidencia complementaria sobre los mismos archivos de aplicación

| Gate | Evidencia |
|---|---|
| Qwen 4B real, loopback | [CI 49011763814](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49011763814), job 150752494314, éxito; head `d7878852d9ea5867a1fd38735dfa79f373286ff1`. 62 regresiones focalizadas; misión de cuatro etapas con hashes; IA360 HTTP local 401/200 y SQLite optativa con recuperación, aislamiento y borrado; 8/8 perfiles WORK existentes, incluyendo operación exacta en 01, 03 y 08; 09/10 no registrados, correctamente bloqueados en WORK; 10/10 perspectivas de chat. |
| Regresión integrada sin segunda descarga del modelo | [CI 49013216029](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49013216029), job 150757208712, éxito. La prueba verificó que los archivos de aplicación son idénticos a los del gate de Qwen real. 232 pruebas aprobadas: 15 Python Kairós, 56 JS web/móvil, 159 Python WORK/documentos/memoria/IA360 y 2 JS IA360. El validador de inventario pasó por separado con 24/24 fichas; no certifica 24 componentes terminados. Un ResourceWarning de archivo de pruebas también aparecía en la CI base y no hizo fallar las pruebas. |

No sumar las 62 pruebas focalizadas a las 232 si se informa cuántas regresiones integradas pasaron: se superponen. IA360/memoria no se vuelven a probar con el motor real porque el código es el mismo y el resultado real ya se verificó; los módulos sí corrieron en la regresión offline completa. La memoria opcional probada en Python no quedó conectada a la página IA360: la ruta HTTP sigue deliberadamente sin historial.

## Portabilidad y diff

Respecto a coordinación, solo cambian tres archivos de aplicación/pruebas:

- `supercerebro360/work/mission_planner.py`: 37 líneas añadidas, 2 retiradas; restringe a la calculadora y operación explícitas sin saltarse aprobación y rechaza respuestas incompatibles incluso en fallback.
- `supercerebro360/work/test_specialists.py`: 37 añadidas, 2 retiradas; regresiones de roles restringidos, reintento, operación incorrecta y menciones no imperativas.
- `supercerebro360/work/acceptance_role_matrix.py`: 4 añadidas, 2 retiradas; exige operación exacta cuando aplica.

Commits de código en orden: `8e70e4230204c441181b2d374e32537e82078950`, `2deb85f42628ae3bee67d75331dd6c8a03247be2`, `aa587960b11ade1892b09cb09a19e137aa0093b8`. No cambia esquema SQLite, contrato HTTP, instalación, ningún flujo de aprobación o archivos de producción. Los dos YAML añadidos solo se disparan en sus ramas de laboratorio; no es necesario portarlos si el coordinador incorpora exclusivamente el código.

No hubo costos añadidos, despliegues, cambios en permisos o actividad de Radar. Continúan fuera de esta aceptación: Android/Motorola físico, MacroDroid y Floot reales, operación permanente y pruebas de producción.
