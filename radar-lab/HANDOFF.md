# Radar Mundial — verified handoff (2026-12-18 UTC)
## Scope
Isolated GitHub branch only. No deployment, credential, permission, schema or production changes.
## Verified Neon inventory
Project `polished-wave-08652827` (`sjm-ia360-comprobantes-lab`):
- Default branch `production`: `ia360_lab.receipt_probe` only among user tables.
- Branch `work-ia360-receipt-1612`: `ia360_lab.receipt_probe` only among user tables.
- Branch `lab-kairos-admission-1612`: `ia360_lab.receipt_probe` and `ia360_lab.planner_admission`.
- `ia360_receipt_read` exists on `work-ia360-receipt-1612`. Its tested privileges on `ia360_lab.receipt_probe` are SELECT=false, INSERT=false, UPDATE=false; schema USAGE=false. This does not establish permissions on a Radar table in another database.
- No Radar-named table was found in the examined branch. Counts of opportunities and cases are **not verified**.
- One synthetic receipt probe row on default branch is not an external application acknowledgment.

## Integration contract
`task-contract.mjs`: owner-bound task IDs, idempotency key and receipt correlation; no send action.
`query-contract.mjs`: authenticated owner-scoped read operations and explicit 401/403/503 handling. These are contracts only; no live adapter or API endpoint has been wired.

## For Cloud / Programador
1. Locate the actual Radar source using existing deployed configuration **without printing secrets**; do not create a duplicate DB.
2. Map existing authenticated server session subject to ownerId; never accept browser-provided owner identity as authorization.
3. Use existing read-only Radar reader for SELECT only; never broaden `ia360_receipt_read` permissions.
4. Adapt real query results to `normalizeRadarReadResult`; preserve source provenance, IDs and pagination.
5. Persist task and receipt data only through separately authorized existing write paths; no external submission without explicit authorization.
6. Verify same owner can read a saved record after closing and reopening the session, and a different owner cannot.
7. Run `node --test radar-lab/*.test.mjs` in a Node-capable checkout; tests are synthetic and must not be reported as live integration tests.

## Blockers
Actual Radar data source, existing backend reader and cloud worker endpoints are not yet identified. No claim of production integration, 889 opportunities, 172 cases, or verified candidacy acknowledgments is warranted.
