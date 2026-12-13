# WORK 057 — Cierre técnico integrado
Base exacta f50ce787276f106069ff7a4929430e51f91def49. CI 49044748622/job 150859291665: misión Qwen real conjunta aprobada, crash-resume, primer artefacto intacto, auditoría una vez, sin repetir al terminar. Base anterior 244/244 CI 49043063498.
Fuentes nuevas verificadas:
- Motor 102a33196e8c8ed159761f0c62e6dd01a7bee88a: CI 49045777205/job 150862719133, tres sesiones reales, caída y recuperación del mismo Qwen, sin fallback. Se conserva el control de modelo exacto; se adaptan exclusivamente respuestas de fixtures sintéticos que omitían el campo model.
- IA360 72c82c0acfca74e834730f12ff17bf30871bef3d: CI 49044479422/job 150858426992, HTTP loopback real, SQLite real, DOM simulado, Qwen real y fixture separados; recuperación tras reiniciar proceso y borrado. Se incorporan harness y documentación, sin reemplazar work_panel combinado ni sus gates.
- Móvil 6306915606e0571fa300e9149efd05552a84ff18: CI 49011586372/job 150751914190, 41/41. El job Android 150751914534 FALLÓ durante ADB/emulador. No es prueba física, APK ni instalación aceptada. Se incorporan mejoras de accesibilidad y código del ensayo Android sin reejecutar el emulador.
- Kairós: evidencia 18 pruebas loopback de la rama combinada. Ninguna modificación de macro, teléfono o servicio real.
El nuevo CI utiliza pruebas controladas, no vuelve a ejecutar inferencia real aprobada. Las pruebas de fuente real anteriores no certifican el nuevo HEAD íntegro. Resultado conjunto pendiente al crear este documento.
Recepción chat: 8/10 según último informe de CONTROL; 01 y 07 no recibidos, sin verificación nueva. No equivale a diez agentes activos.
Bloqueos: Android físico, macro real, servicio permanente, memoria de producción cifrada, capacidades opcionales e inventario individual. No modificar main, producción, permisos, despliegue, Radar ni candidaturas. No servicios pagos contratados.
## Archivos integrados
- supercerebro360/work/local_chat.py 1d6fe800feb9292e094188f1ee216197cc869992
- supercerebro360/work/test_local_chat.py f92a7e86a5349c2a3a7b6ca9f889a6c786aa8f2e
- supercerebro360/work/acceptance_qwen_session_stability.py ff498ac572b07a26bacea5f737cfaec31550e97e
- supercerebro360/work/acceptance_ia360_memory_ui_sqlite.mjs aa64b9c066410b5e360fb74e9b58805942d455c8
- supercerebro360/work/RELEVO-056-IA360-UI-SQLITE-CIERRE.md 4832e7d5a7bb8fbcfde6dd61656a4bbc6b056a8d
- supercerebro360/chat-runtime.mjs 0098905eea66dfc70c69394042cb89ea9622b5ac
- supercerebro360/chat.html d12a611043eb72fb7e360681e4fe1c5f807e1811
- supercerebro360/device-check-ui.mjs 4b7bee97bcb0b1f3c1417adf082339921d8309fe
- supercerebro360/device-check.html 7c4913d35b1e11b04d8e86b9e0d4ff11fa24109b
- supercerebro360/test-chat-runtime.mjs ac72689461b1816c798038e4f67a38ef830b4c96
- supercerebro360/test-device-check-ui.mjs 4b278e1da55ef8be6b7414d54337a41557770b81
- supercerebro360/test-mobile-accessibility.mjs 97b232b1ebb65cbb3c09a57554d059e296a109aa
- supercerebro360/android_pwa_check.py 89ecd93e7ac857b1e3c5c8de30996330c9d451b9
- supercerebro360/work/SC360-CIERRE-20261212-09.md b4d33d13af03d84f2eeda3d07e214ee233cb7508
- supercerebro360/work/test_private_chat_memory.py e243ed363e6f2c65d826601a72180d6ab2cb3b11
- supercerebro360/work/test_ia360_memory.py aa3a4b9b33d4343be2147d728021b87a5bc5d87f
- supercerebro360/work/test_ia360_local_page.py 19bb3e06f5a767e1ee685b41b3be219c6aebbe06
- supercerebro360/work/acceptance_ia360_memory_ui_sqlite.py f2717f44121744bbafcc227e36ef2aca38c9ee91
