# WORK 059 — cierre de recuperación del coordinador en laboratorio

Base WORK058: aa5ea9511f53574dc405bc4b9cc01311b1ac6b74. Candidato probado: 584abd4a11fb436a471c3ace9d656bef42e7284e. Workflow: 3b5351ed96bf1b6ab39da900d66a2706f5718551. CI 49198768295, job 151351048401, SUCCESS. Log inspeccionado.

```
PASS coordinator_sigkill=1 fresh_coordinator=1 recovered_running=1 recovered_queued=1 completed_unchanged=1 stale_write_rejected=1 paused_preserved=1 cancelled_preserved=1 jobs=5
```

Prueba nueva: se mata el grupo real de procesos del coordinador con SIGKILL, se abre el mismo almacén SQLite mediante un nuevo coordinador, se recupera una tarea en curso y una en cola, se conserva sin cambios una tarea completada con hash verificado y se preservan pausa y cancelación. Se rechaza escritura obsoleta y se verifica que los cinco registros no se duplican. No acredita supervivencia ante reinicio físico, servicio 24/7, acciones externas exactamente una vez ni integración de todas las ramas. C18 y C21 mejoran en laboratorio, permanecen parciales. Sin datos reales, producción, proveedores de pago ni cambios de permisos. Próxima prioridad: integración controlada de las entregas de OPERATIVO, seguridad MCP, persistencia y verificación física Android cuando esté disponible.
