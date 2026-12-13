# SJM360 C20 — Prueba de procedencia con fuente primaria
**Base exacta solicitada:** `6a9e949a81dbc59e7833e2548f7b3f751349695c`  
**Commit de código probado:** `dd54ec0c5ffee28b221662215b0bbd6621df5090`  
**Rama aislada:** `lab/sc360-c20-primary-source-20261213`  
**Fecha:** 13 de diciembre de 2026  
**Presupuesto:** 0 COP  
**Alcance:** laboratorio; sin red durante CI, sin producción, main, permisos, despliegues, teléfono, Radar ni candidaturas.

## 1. Fuente primaria real verificada fuera de CI

- **URL oficial:** https://www.rfc-editor.org/rfc/rfc9110.txt
- **Documento:** RFC 9110 — HTTP Semantics.
- **Publicación/versión:** RFC 9110, junio de 2022; IETF Standards Track.
- **Sección:** 15.5.5 — 404 Not Found.
- **Campo extraído:** `http_status_404_phrase`.
- **Valor extraído del encabezado del documento:** `Not Found`.

La URL oficial se abrió y el texto primario consultado muestra la cabecera del documento con RFC 9110 y June 2022, y la sección 15.5.5 con el encabezado exacto `15.5.5.  404 Not Found`. La comprobación en vivo de esa fuente se hizo durante la preparación de este cambio, no desde el job CI.

## 2. Copia fija y huella

Archivo: `supercerebro360/fixtures/rfc9110-15.5.5-excerpt.txt`

El archivo contiene únicamente la línea exacta del encabezado de la sección:

```text
15.5.5.  404 Not Found
```

SHA-256 de los bytes exactos (incluido LF final):

```text
62070bbe20286e52443fa3c61fc2a1d7364be37ab415ce3f43d04013d7e9f1ee
```

El digest está fijado en código. CI no obtiene ni actualiza el documento por red: valida los bytes del snapshot versionado contra ese digest y después extrae el campo de la línea de la sección. La URL, la versión y la sección también deben coincidir exactamente con metadatos fijados en el código.

**Límite de procedencia:** el SHA-256 prueba que el archivo de CI es idéntico al snapshot fijado, no demuestra por sí solo que cualquier archivo fue publicado por el RFC Editor. La autenticidad del origen se contrastó por separado contra la URL oficial. El job es intencionalmente offline y no vuelve a consultar el servidor.

## 3. Integración con el oráculo C20

Se extendió el `DeterministicFactOracle` ya aprobado con `verify_primary_snapshot`, y se añadió el argumento opcional `primary_source` a `Collective.run`. El adaptador no usa el texto generado para construir la evidencia: primero valida URL, versión y sección; verifica SHA-256 de los bytes; extrae `Not Found` del encabezado del snapshot; y solo entonces compara la afirmación JSON del generador contra el valor extraído.

No hay navegador, HTTP, SDK ni llamada dinámica desde el producto. El único artefacto de fuente es el snapshot local, de solo lectura en el ensayo.

## 4. Casos cubiertos

| Caso | Entrada | Resultado esperado |
|---|---|---|
| Fuente oficial fijada + candidato `Not Found` | Snapshot original, URL/versión/sección correctas | `confirmed`; valor de evidencia `Not Found` |
| Texto generado contradice la fuente | Candidato `Found`; snapshot original | `discrepancy`; no confirmado |
| Copia alterada | Se cambia `Not Found` por `Not F0und` | `abstain: source_snapshot_hash_mismatch` |
| URL errónea | URL de otro dominio | `abstain: source_url_mismatch` |
| Versión errónea | RFC 9110 — June 2023 | `abstain: source_version_mismatch` |
| Sección errónea | 15.5.4 | `abstain: source_section_mismatch` |
| Evidencia ausente | `snapshot=None` | `abstain: no_evidence` |

El valor de evidencia solo sale de la línea del snapshot ya validado. El texto generado únicamente aporta el valor que se contrasta.

## 5. Comando CI

Desde la raíz del repositorio:

```bash
cd supercerebro360
python3 -m unittest -v test_collective
```

El workflow de esta rama ejecuta ese comando en GitHub Actions con `contents: read`, sin pasos de red ni descarga de fuentes.

**Ejecución final:** CI `49083287246`, job `150982919542`, commit de código `dd54ec0c5ffee28b221662215b0bbd6621df5090`. Salida real: siete pruebas nuevas `test_c20_rfc9110_*` terminaron `ok`; la suite completa de `test_collective` terminó **21 tests, 0 fallos, OK** en **0.084 s**.

La primera ejecución del commit `e93825c8e1e4af2bebc4c1cf5fca310114c8c2ce` detectó dos fallos de parseo de la expresión regular. Se corrigió el escape del patrón en `dd54ec0c5ffee28b221662215b0bbd6621df5090` y se volvió a ejecutar la suite completa con éxito. El resultado reportado corresponde al commit corregido.

## 6. Límites

- Una fuente primaria y un campo literal de encabezado; no es cobertura general de hechos HTTP.
- El snapshot es una extracción fija de una línea de la sección, no una copia íntegra del RFC.
- CI verifica integridad y procedencia declarada contra metadatos fijados; no hace autenticación en vivo ni comprueba certificados/TLS del RFC Editor.
- No se añadió proveedor ni navegación dinámica al producto.
- No se repitió C09, Qwen, SQLCipher ni concurrencia.

**Veredicto esperado:** PASS de laboratorio para este campo con fuente primaria contrastada por separado y snapshot offline fijado; C20 global sigue parcial.
