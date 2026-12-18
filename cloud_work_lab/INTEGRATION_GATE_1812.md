# Cloud ↔ Work lab integration gate (2026-12-18)

Coordination: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/issues/14

Existing implementation: `lab/ia360-work-autonomo-1812/ia360-work-lab/`.
Do NOT modify that shared branch without coordination. No deployment or migration authorized.

## Inspected existing code
- `postgres-store.mjs`: unique(owner_id,idempotency_hash), atomic claim with SKIP LOCKED, expiring leases.
- `worker-bridge.mjs`: allowlisted handler map; requires resultRef.
- `postgres-schema.sql`: lab task table; does not contain a receipt-event table.
- Render `sjm-playwright-executor`: plan free, branch `sjm-executor-render`, auto deploy disabled; latest listed deploy live (not a functional execution test).

## Required acceptance tests (NOT yet passed)
1. Insert synthetic task with unique owner/idempotency key in authorized lab PostgreSQL; repeat same key -> one task.
2. Two workers claim concurrently -> only one gets task.
3. Simulate crash after claim; lease expires; new worker reclaims; stale worker cannot finalize (fencing token per attempt).
4. Handler fails transiently -> retry_wait with bounded backoff, eventually succeeded or failed at limit.
5. Persist immutable receipt and task completion transactionally, read by authenticated owner after process restart.
6. Close IA 360, restart browser/session, query same task id -> same receipt and no duplicate execution.
7. External side effects: approval required, idempotency enforced by destination, never auto-replay uncertain outcome.
8. Validate isolation: no write permission through Radar restricted reader; no production changes.

## Integration boundary
`POST /v1/work/tasks` authenticated; Idempotency-Key required.
`GET /v1/work/tasks/:id` owner-scoped; no unauthenticated receipt access.
Worker claims tasks with bounded leases and fencing tokens.
Allowlist specific reviewed handlers; no arbitrary browser URLs, scripts, shell, or generated code.
The executor is not to be deployed until the owner approves a private lab target and the coordinator confirms the contract.

Evidence policy: distinguish inspected code, unit test, live deployment, real DB transaction, and end-to-end autonomous execution.
