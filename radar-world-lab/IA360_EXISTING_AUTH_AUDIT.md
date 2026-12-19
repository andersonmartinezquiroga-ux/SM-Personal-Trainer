# IA 360 — auditoría de autenticación existente

Fuente inspeccionada: `ia360-render-receipt-lab/auth.mjs` en `lab/sjm-work-neon-readonly-20261216`.

## Resultado
`authenticatedPreview(req,env)` valida un JWT OIDC de **despliegue Vercel preview**, no una identidad individual de la persona que usa IA 360. Exige emisor Vercel, audiencia de equipo, `sub=owner:<slug>:project:<project>:environment:preview`, `owner_id` de equipo, `project_id`, `deployment_id`, entorno preview y firma RS256 con JWKS. Su respuesta es un booleano.

**No usar el booleano ni el `owner_id` del token Vercel como `session_owner` personal para escribir órdenes Radar.** Un token de despliegue no demuestra que el usuario actual sea propietario de una tarea. Tampoco cambiar el lector Neon de solo lectura a escritor.

## Integración permitida
- Reutilizar el validador Vercel solo como comprobación de **despliegue autorizado**, no como autorización de usuario final.
- La puerta de enlace debe demostrar además una sesión de usuario real y derivar un identificador de usuario estable, sin tomarlo del cliente.
- La entrada permanece desactivada si no se puede verificar esa identidad o si no coincide con el propietario aislado que atiende el trabajador.
- Mantener 401 para sesión inválida y 503 para dependencia indisponible, sin borrar recibos ni reintentar POST.
- No crear credenciales ni ampliar permisos sin autorización; no tocar producción.

## Evidencia pendiente
Localizar el verificador de sesión **del usuario final** ya existente en la app principal, documentar su contrato y conectar únicamente después de pruebas sintéticas de aislamiento entre usuarios.
