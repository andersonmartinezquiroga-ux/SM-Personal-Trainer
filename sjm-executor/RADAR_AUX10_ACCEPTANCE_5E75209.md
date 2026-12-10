# Radar Mundial Auxiliar 10 — aceptación aislada de guardado y relevo

Fecha: 2026-12-10  
Base exacta: \`5e752099b2dae2824f70202a113a7d61076b1922\`  
Rama aislada: \`radar-aux10-acceptance-5e75209-20261210\`

## Alcance y límite de lo demostrado

La prueba ejecuta el módulo \`sjm-executor/official_receipt_store.py\` incluido en la imagen por el commit base 5e75209, contra PostgreSQL 16 efímero. Aplica el SQL del escritor solamente a esa base desechable y reproduce el cuerpo de la función de relevo \`sjm_ops.safe_job_queue_bridge_v1()\` desde el SQL existente.

Importante: el archivo \`sql/official_receipt_writer_v1.sql\` se identifica en el repositorio como migración propuesta y no aplicada a la base Supabase activa. Por eso esta aceptación demuestra el contrato y el comportamiento en PostgreSQL efímero, no una escritura real en Supabase productivo. No se hizo una llamada al servicio desplegado.

El relevo reutiliza el cuerpo de la función SQL existente, pero omite su cola de REVOKE/GRANT y \`cron.schedule\`; no se cambian permisos ni horarios. La respuesta del portal es una fixture sintética Playwright-like; no se abre el portal ni se realiza POST.

## Dos trabajos sintéticos

1. Caso sintético con la identidad contractual fija del escritor YPAI Motion Performer, UUID \`00000000-0000-4000-8000-000000000123\` y referencia \`SJM-ACCEPTANCE-REF-0001\`. Se guarda el resumen y la evidencia, se cambia el claim a \`receipt_verified\`, y se confirma lectura exacta desde una conexión PostgreSQL nueva. Repetir el mismo payload se acepta como replay sin crear una segunda fila.
2. Siguiente trabajo \`SJM-ACCEPTANCE-NEXT-WORK-001\`, con URL reservada \`https://example.invalid/sjm-acceptance/next-work-item\`. La cola excluye el caso anterior ya enviado y crea exactamente un elemento central y un browser job para el segundo. Una segunda pasada no duplica; al marcar la inspección como terminada con \`submitted=false\`, el relevo reconcilia el elemento a \`done\`.

## Comando reproducible local

Requiere Docker y Python 3.11. El test se niega a ejecutar DDL si el DSN no es loopback, el nombre de base no es \`sjm_acceptance\`, el usuario no es \`postgres\`, o no se declara el consentimiento explícito de base efímera.

\`\`\`bash
docker run --rm -d --name sjm-radar-aux10-pg \\
  -e POSTGRES_USER=postgres \\
  -e POSTGRES_PASSWORD=postgres \\
  -e POSTGRES_DB=sjm_acceptance \\
  -p 55432:5432 postgres:16-alpine

trap 'docker stop sjm-radar-aux10-pg >/dev/null 2>&1 || true' EXIT
until docker exec sjm-radar-aux10-pg pg_isready -U postgres -d sjm_acceptance; do sleep 1; done

python -m pip install "psycopg[binary]==3.3.10"
cd sjm-executor
TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:55432/sjm_acceptance \\
SJM_ACCEPTANCE_ALLOW_DESTRUCTIVE=YES \\
python -m unittest -v test_radar_queue_acceptance
\`\`\`

## Ejecución CI comprobada

- GitHub Actions: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48648828810
- Estado: \`completed / success\`
- PostgreSQL: \`postgres:16-alpine\`, servicio efímero de Actions.
- Test: \`Ran 1 test in 0.156s — OK\`.

Salida emitida por el test:

\`\`\`json
{
  "browser_jobs": 1,
  "exact_identity_readback": {
    "application_url": "https://freelancer.ypai.ai/jobs/openings/motion-performer-co",
    "case_key": "radar:commercial:ingresos-ypai-motion-performer-co-20261124",
    "claim_id": "00000000-0000-4000-8000-000000000123",
    "employer_reference": "SJM-ACCEPTANCE-REF-0001"
  },
  "identical_replay": "accepted_without_duplicate",
  "next_queue_case": "SJM-ACCEPTANCE-NEXT-WORK-001",
  "next_queue_url": "https://example.invalid/sjm-acceptance/next-work-item",
  "portal_contacted": false,
  "production_touched": false,
  "queue_rows": 1,
  "read_only_inspection_submissions": 0,
  "receipt_case_requeued": false,
  "receipt_saved": true
}
\`\`\`

## Commits

- Base ensayada: \`5e752099b2dae2824f70202a113a7d61076b1922\`.
- Prueba PostgreSQL: \`10f74eaa39ea68ba82594055a476825b03cf2b9d\`.
- Workflow CI aislado: \`45204134998e66e1ebb0fec1dc811b2549d7337a\`.

## Exclusiones respetadas

No se tocaron \`main\`, Supabase productivo, Render, portales, postulaciones, envíos, candidatos reales, permisos del repositorio ni horarios. No se creó una programación cron. Los datos y credenciales de la prueba existen únicamente en el PostgreSQL efímero de CI, que se destruyó al terminar el job.


## Segunda ejecución — endurecimiento de aceptación

- Workflow: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48667802024
- Resultado GitHub Actions: \`completed / success\`.
- PostgreSQL: \`postgres:16-alpine\`, efímero y destruido al finalizar.
- Resultado: \`Ran 4 tests in 0.791s — OK\`.

Comprobaciones nuevas:
1. Dos llamadas concurrentes con el mismo payload: ambas reciben confirmación, pero queda una sola fila de resumen, una fila de evidencia y una reserva \`receipt_verified\`.
2. UUID sintácticamente válido pero no reservado: rechazo \`exact_reserved_claim_not_found\`.
3. Referencia sintética previamente vinculada a otro expediente: rechazo \`employer_reference_bound_to_another_case\`; el claim original sigue \`reserved\`.
4. Trigger de auditoría que falla deliberadamente: la transacción revierte el resumen y deja el claim \`reserved\`, comprobado desde una conexión nueva.

Salida de pruebas:
\`\`\`text
test_audit_insert_failure_rolls_back_entire_receipt ... ok
test_concurrent_identical_writes_create_one_receipt ... ok
test_mismatched_uuid_and_foreign_reference_are_rejected ... ok
test_saved_receipt_hands_off_to_exact_next_job_once ... ok

Ran 4 tests in 0.791s
OK
\`\`\`

Commit de endurecimiento: \`1b2af2f8064a591a7aac111d67e2d106189ad160\`.

Esta ampliación continúa siendo una prueba del contrato sobre PostgreSQL efímero; no convierte la migración propuesta en una migración productiva ni certifica el endpoint desplegado.
