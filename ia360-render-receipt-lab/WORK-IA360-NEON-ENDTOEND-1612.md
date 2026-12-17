# WORK — aceptación extremo a extremo IA 360 → Render → Neon

16-dic-2026, 19:18 Bogotá. Samuel autorizó integrar IA 360. Vercel SJM Pruebas: Hobby activo, sin métodos de pago, saldo IA $0, recarga automática desactivada. Render Hobby sin tarjeta y plan del lector free. Sin producción, sin cambios de acceso titular, sin migración de datos privados, sin orden real ni proveedor de pago.

## Vista privada

Base exacta: dpl_2C3nfJiBEZYiMgDk7Kmb4P6vke21. Nueva vista lista/READY: dpl_786ah3ADYy4HUp5sz2Wts22kuJw3; URL https://sjm-ia-360-privado-ubd0618o0-sjm-pruebas.vercel.app/. Target preview, sin alias asignados. Se usaron referencias SHA originales de 83 archivos de la base, sin descargar ni transformar su contenido. La lista de fuentes compiladas confirmó 84 archivos: los 83 originales con la misma ruta y UID exactos, uno nuevo `src/api/neon-receipt.js`; función `out/api/neon-receipt` compilada. Se abrió el inicio y se observó el menú, editor y selector de motor.

En el lector Render aislado se cambió exclusivamente el pin de deployment al nuevo preview y NEON_STARTUP_PROOF=0, activando una sola compilación de `b3a48978ebd0df3aa49ef1d6401bbd9efd58d5b2`, despliegue dep-dchik92jnfac73b081g0 live. El piloto original no se modificó. La consulta sintética de arranque se desactivó para evitar usos repetidos (incluidos arranques en frío). Mantener autoDeploy desactivado.

## Comprobación real en navegador autorizado

GET https://sjm-ia-360-privado-ubd0618o0-sjm-pruebas.vercel.app/api/neon-receipt

Respuesta observada:
```json
{"state":"complete","id":"kairos-4d10c54205f859d2923234aaed46895e5c27519afb150185","result":{"sourceIntegrity":"passed","original":{"fingerprint":"f16d05ec6b29248d2c61adb1e9263f78e4f7bace1b955014a2d17872cfe4064d","targetSha256":"41cf6794ba4200b839c53531555f0f3998df4cbb01a4d5cb0b94e3ca5e23947d"},"checks":[{"name":"ia360","reachable":false,"status":null},{"name":"kairos","reachable":true,"status":401},{"name":"pilot","reachable":true,"status":200}],"dispatchAuthorized":false},"receipt":"8bb846e3483008eae82b9ab0e7c5ed55388890e5965c5b034645c6c5a45a198e"}
```

Se verificó la identidad y huella originales, desde la función privada de IA 360 hasta el servicio Render y PostgreSQL Neon con credencial limitada. El campo result.checks es **fixture sintético anterior**, no un diagnóstico nuevo de esos servicios. El contrato rechaza modificaciones y no envía tareas. No se tocó producción, UI o el piloto original. No se abrió enlace compartido temporal y no se introdujo ninguna credencial en navegador/chat.

## Restante

La lectura de un comprobante sintético está verificada de punta a punta; no implica que Neon contenga historial de Supabase/Radar. /api/status devolvió configured=false y model_verified=false (modelo WebGPU se comprueba en el dispositivo); /api/ecosystem-health de la misma vista devolvió integrated=false y diagnóstico sin respuesta válida de Kairós/ejecutor antiguo/Control en la llamada. Servicios gratuitos pueden estar en arranque; no afirmar caída definitiva. Supabase/connector requieren autorización; Radar y auxiliares requieren datos/autorización; motor gratuito de nube aún no verificado. No promover production. Control puede tomar esta vista exacta como base y conservar todos los archivos; si crea una vista nueva con el proxy, actualizar el pin del lector aislado al nuevo ID, nunca desactivar OIDC. El siguiente frente debe ser una única consulta de motor gratis real, no nuevas pruebas de almacenamiento. Separar migración de información de la prueba sintética.

## Disponibilidad luego del arranque

Una sola consulta posterior a /api/ecosystem-health, 2026-12-17 00:20:29 UTC, devolvió `responding` para los tres servicios existentes: Kairós (standby, espera orden), piloto Render (servicio listo), ejecutor Control (disponible). El estado global permanece `integrated:false` porque no certifica motor ni tarea real ni acceso a datos. No hubo POST, despacho, cambio de configuración ni sondeo periódico. Las tres instancias constan free y not_suspended. El inventario de variables de proyecto Vercel no devolvió ninguna variable configurada; no se introdujo API key ni se llamó a un proveedor de modelo. No se repiten comprobaciones.
