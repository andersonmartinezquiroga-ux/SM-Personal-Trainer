# IA 360 — auditoría Render para integración sin duplicados

Fecha de revisión: 18 dic 2026. Solo lectura, sin despliegue ni cambios de variables.

| Servicio existente | ID | Runtime | Rama | Auto-deploy | Variables pertinentes |
|---|---|---|---|---|---|
| sjm-ia360-neon-reader-1612 | srv-dchif68u01pc73b4ttp0 | Node, free | lab/sjm-work-neon-readonly-20261216 | OFF | DATABASE_URL, PILOT_NEON_READONLY |
| ia360-render-receipt-lab-kyv3 | srv-dchg7neq1p3s73amop00 | Node, free | proof/ia360-render-receipt-20261216 | OFF | DATABASE_URL |
| sjm-kairos-lab-alterno | srv-dbn9tqff3r2c7381i320 | Node, free | feature/kairos-render-lab-v1 | ON | sin DATABASE_URL visible |

Todos son web services existentes; NO hay evidencia de un background worker permanente. El servicio lector es explícitamente de solo lectura y NO debe convertirse en escritor de tareas por conveniencia. La presencia de DATABASE_URL no prueba que corresponda a la rama Neon lab-kairos-admission-1612, ni permiso INSERT/UPDATE, ni uso seguro para esta cola.

## Recomendación técnica de integración
1. No crear un servicio adicional hasta que el coordinador confirme qué servicio existente puede albergar el módulo sin afectar a su función actual.
2. No modificar el servicio de lectura Radar ni ampliar permisos de ia360_receipt_read.
3. Obtener confirmación de la rama real del endpoint Neon y del rol de escritura mínimo, sin mostrar valores de credenciales.
4. Mantener deshabilitado IA360_SUPERBRAIN_LAB_ENABLED hasta completar preflight y autorización explícita de despliegue.
5. Evitar prometer 24/7 o cada minuto en Render Free; la instancia puede suspenderse.

## Evidencia técnica
- Código aislado en lab/ia360-work-autonomo-1812.
- GitHub Actions 50222312911 aprobado.
- Prueba transaccional real Neon de queued -> running -> heartbeat -> succeeded -> recibo -> limpieza completada.
- NO se ha demostrado worker real conectado a Neon desde Render.
