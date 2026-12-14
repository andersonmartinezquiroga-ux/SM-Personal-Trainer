# WORK01 · Panel automático y verificación del turno

14 de diciembre de 2026. Rama lab/sjm-ops40-work-panel-verificado-20261214 sobre 3fc9047. Pruebas aisladas, sin cambios de producción ni activación de auxiliares.

## Evidencia del panel

[Chromium · ejecución 49346774476 · trabajo 151856672128](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49346774476/job/151856672128) terminó con éxito sobre b99e40aee9c77f9f22f9914d37dc41e53b7198ce. El primer intento 49346546825 falló al instalar el navegador en Ubuntu 26.04 antes de emitir una orden. Se fijó Ubuntu 24.04 para el entorno de prueba.

Un clic en la vista de 360 × 800 produjo una única orden de laboratorio y un documento de WORK01. El navegador observó la cola y la verificación automática. Se comprobó la geometría del botón y del mensaje antes y después en 320 × 640, 360 × 800 y 1280 × 720. Las capturas se procesaron en memoria. No se hizo una revisión manual en un teléfono físico. La página rechazó el comando interno de finalización y se comprobó que no mostraba la clave, carpeta, intento, identificador del trabajo o huella. Al reabrir, el documento seguía verificado. Al alterar sus bytes, el panel retiró la confirmación sin repetir la orden.

## Comprobación independiente para Control y Súpercerebro

Ejecutar `sh work-check-local.sh` en esta carpeta. Pasaron 21 pruebas de Node y ocho escenarios de Python. La comprobación de Chromium se ejecutó aparte con `python3 -B work-browser-auto.py`. El flujo de GitHub está acotado a esta rama y los cambios del propio flujo o de la prueba visual.

El módulo work-panel-crosscheck.mjs combina acceptOnePilot y readExactTurn. El servidor debe proporcionar evidencia privada original, una autorización limitada a la orden y el turno, un transporte autenticado y una atestación independiente. Las pruebas positivas usan evidencia sintética y devuelven lab_contract_pass. Se comprobó la parada ante una discrepancia de identidad o tiempos, admisión incierta, bytes alterados, falta de autorización y vencimiento de la consulta. No hay una función de despacho en este módulo.

## Condición pendiente

No se dispone en esta sesión del vínculo autorizado entre el panel publicado y los hilos privados de los 40 auxiliares. No se comprobó que el servidor Codex aislado sea el proveedor de esos hilos. La consola de laboratorio tampoco aporta una sesión real del titular. Sin esos datos no se puede acreditar una ejecución nativa. Conservar la reserva y consultar únicamente el intento original. No lanzar otro turno, activar el grupo ni sustituir la evidencia por el documento local. Para retirar el candidato basta mantener la versión previa sin fusionar esta rama.
