# KAIRÓS 360 — Lector Android auxiliar (0.1)
Aplicación **separada** del ejecutor KAIRÓS 0.3.42.

## Funcionalidad implementada
Servicio de accesibilidad que examina solo la ventana de Google Chrome y busca en los nodos visibles de la página SJM los textos:
- SJM CONTROL 360
- COMPROBAR SERVIDOR VERCEL
- VERCEL CONECTADO y API RESPONDIÓ

Si todos aparecen, guarda **solo** las palabras de resultado y la hora en las preferencias privadas del dispositivo. Pantalla con botones grandes para activar accesibilidad, actualizar y limpiar prueba anterior.

## Seguridad y límites
No pide permisos de Internet, no accede a otras aplicaciones, no hace capturas, no toca ni envía nada. Es una prueba **local**, no vinculada aún a trabajos de Supabase ni a un clic autónomo. No debe tratarse como prueba independiente de acción física.

## Compilación
JDK 17, SDK 35, Gradle 8.10.2, Android Gradle Plugin 8.7.3. Desde la raíz de este directorio:
```sh
gradle assembleDebug
```
El APK debug está en `app/build/outputs/apk/debug/app-debug.apk`.
La rama se compila también con GitHub Actions si se habilita el flujo de trabajo.

## Prueba en Motorola
1. No desinstale KAIRÓS 0.3.42; instale este lector solo como aplicación auxiliar.
2. Abra `KAIRÓS · Lector de prueba` y habilite el servicio de accesibilidad.
3. Si Android bloquea el servicio de una app instalada por archivo, revise `Información de aplicación → ⋮ → Permitir ajustes restringidos`; no conceda permisos si la procedencia del APK no está verificada.
4. En Chrome, abra `https://sjm-control-360-respaldo.vercel.app/` y toque `COMPROBAR SERVIDOR VERCEL`.
5. Regrese a la app auxiliar, pulse `ACTUALIZAR RESULTADO`. Debe mostrar el resultado observado y la hora. Use `BORRAR PRUEBA ANTERIOR` antes de otra prueba para evitar confundir evidencias antiguas.

## Integración pendiente
Para adjuntar lectura a un job real: mecanismo de emparejamiento autenticado y acotado que reporte el ID del job y un comprobante temporal, sin exponer nunca claves service_role en APK. Requiere una nueva versión de integración y prueba real en el Motorola.
