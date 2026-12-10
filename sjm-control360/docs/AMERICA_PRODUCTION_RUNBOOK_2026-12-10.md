# America relay — production apply and audit-preserving rollback runbook

**Date:** 2026-12-10  
**Status:** prepared for operator review only. Nothing in this runbook authorizes production execution.  
**Branch:** `control360/america-relay-assignment-isolated-20261210`  
**Candidate path:** `sjm-control360/sql/candidates/20261210_america_relay_assignment_gate_candidate.sql`  
**Rollback path:** `sjm-control360/sql/rollback/20261210_america_relay_assignment_gate_rollback.sql`

## 1. Current verified baseline

Latest read-only Supabase snapshot captured on 2026-12-10 at **19:17 UTC**:

- PostgreSQL 17.11; `session_user=current_user=postgres`; transaction read-only.
- Both selectors are owned by `postgres`, SECURITY INVOKER, with empty `search_path`, and ACL `{postgres=X/postgres}`.
- Current selector definition MD5 fingerprints:
  - `radar_mundial_operational_batch_v2(text)`: `e8c2149b118b3f00220ce830fa909447`
  - `radar_mundial_relevo_lote_v1(text)`: `e8c877b631ecdc460dbb9f702afc40a5`
- Latest continuity checkpoint: revision **548**; no `america_exclusive_assignment_v1` key.
- Candidate table, helper and guard function were absent at this inspection.
- Cron 13 (15-minute orchestrator) and cron 27 (30-minute America handoff) run as `postgres`; both are active and their last three recorded executions succeeded. Latest successful runs were 19:15 UTC (job 13) and 19:00 UTC (job 27). No cron schedule changes are part of this procedure.

Candidate file identity at the latest completed rehearsal:

- Git blob: `06a29e9811efca94ebcc0a2d297984b29a2c9a24`
- SHA-256: `df03dd8f6b60b2080adc62793f936ddc1ec222f4ff6ef4271e76074cb5761130`
- CI run: [48625723157](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48625723157)
- Result: **42/42 assertions passed** on PostgreSQL 17.12.
- Rollback SQL SHA-256: `6d98d1831ca0a7fe225d202777c26c439682aef1265ed9c735b32607b84a0256`.
- Read-only post-application verification SQL SHA-256: `ddedf77ce82b2cf26350821b0f26dba29b4b8fa0cbf8337d22c1686c23a9aab1`.
- Artifact: `america-compatibility-preflight` (ID `16444124419`).
- The updated workflow executed the read-only post-application verification query and the actual audit-preserving rollback SQL, checked selector restoration and verified that the event history remained intact with a final PAUSED event.

## 2. Hard stop conditions

Do not apply if any condition below is true:

1. The current branch head, candidate file hash, or successful CI run does not match the reviewed version.
2. PostgreSQL is not major version 17.
3. The current database role is not `postgres`.
4. Either selector signature, owner, SECURITY mode, ACL, or `search_path` differs from the baseline above.
5. Either candidate object already exists, or the live latest checkpoint explicitly says America is active for worker `cierre`.
6. Cron 13 or 27 is currently running, has a failed recent run, or its command/role differs from the captured baseline.
7. The candidate SQL cannot run as one atomic transaction or the operator cannot preserve the output and transaction result.

Never compensate for a failed preflight by granting broader EXECUTE, changing RLS, changing roles, editing `q.priority`, forcing cron, or writing a global continuity checkpoint.

## 3. Gate A — pre-application read-only checks

Run the following in a read-only transaction immediately before the change:

```sql
BEGIN TRANSACTION READ ONLY;
SELECT
  current_setting('server_version') AS server_version,
  current_user AS current_user,
  session_user AS session_user,
  current_setting('transaction_read_only') AS transaction_read_only,
  (SELECT p.proowner::regrole::text
     FROM pg_catalog.pg_proc p
    WHERE p.oid='sjm_ops.radar_mundial_operational_batch_v2(text)'::regprocedure) AS operational_owner,
  (SELECT p.prosecdef
     FROM pg_catalog.pg_proc p
    WHERE p.oid='sjm_ops.radar_mundial_operational_batch_v2(text)'::regprocedure) AS operational_security_definer,
  (SELECT p.proacl::text
     FROM pg_catalog.pg_proc p
    WHERE p.oid='sjm_ops.radar_mundial_operational_batch_v2(text)'::regprocedure) AS operational_acl,
  (SELECT md5(pg_catalog.pg_get_functiondef(p.oid))
     FROM pg_catalog.pg_proc p
    WHERE p.oid='sjm_ops.radar_mundial_operational_batch_v2(text)'::regprocedure) AS operational_md5,
  (SELECT md5(pg_catalog.pg_get_functiondef(p.oid))
     FROM pg_catalog.pg_proc p
    WHERE p.oid='sjm_ops.radar_mundial_relevo_lote_v1(text)'::regprocedure) AS relay_md5,
  pg_catalog.to_regclass('sjm_ops.c360_route_assignment_events_v1') IS NULL AS assignment_table_absent,
  pg_catalog.to_regprocedure('sjm_ops.c360_america_relay_assignment_event_v1()') IS NULL AS assignment_helper_absent,
  pg_catalog.to_regprocedure('sjm_ops.c360_route_assignment_event_guard_v1()') IS NULL AS assignment_guard_absent;
SELECT revision,
       summary ? 'america_exclusive_assignment_v1' AS has_legacy_america_key,
       summary->'america_exclusive_assignment_v1'->>'state' AS legacy_america_state,
       summary->'america_exclusive_assignment_v1'->>'worker' AS legacy_america_worker
FROM sjm_ops.control_continuity_checkpoints_v1
ORDER BY revision DESC LIMIT 1;
COMMIT;
```

Expected baseline: server 17.x; current/session user `postgres`; transaction read-only `on`; owner `postgres`; `prosecdef=false`; ACL `{postgres=X/postgres}`; MD5 values match Section 1; all three candidate-object absence checks are true; latest checkpoint has no America key.

Also inspect cron 13 and 27 in `cron.job` and `cron.job_run_details`. Record their current command, schedule, username, active state and last three outcomes. Wait for any currently running invocation to finish. Do not disable or reschedule jobs as part of this runbook.

Capture a fresh schema-only backup/snapshot and retain the exact query output with the change record. Do not export secrets or application table contents.

## 4. Gate B — candidate application (only after separate approval)

1. Verify the candidate file's SHA-256 locally:
   `sha256sum sjm-control360/sql/candidates/20261210_america_relay_assignment_gate_candidate.sql`
2. Verify the value against the reviewed CI artifact and commit. Do not copy a different candidate revision into the SQL editor.
3. Connect through the approved database administration path as `postgres`, not through an application API key or `service_role`.
4. Execute the entire candidate file as one transaction. The file includes `BEGIN` and `COMMIT`; do not split it into separate editor submissions.
5. Require an explicit successful commit result. If any statement errors, stop. PostgreSQL should roll back the transaction; inspect object absence and selector metadata before considering a retry.
6. Do not insert an ACTIVE event. This migration creates the event log empty and leaves America fail-closed.

The candidate must not write to `control_continuity_checkpoints_v1`, modify `q.priority`, alter cron, grant API-role access, or activate America.

## 5. Gate C — post-application verification

Run `sjm-control360/sql/diagnostics/20261210_america_post_apply_verify.sql` as `postgres` in a read-only transaction and preserve its output. The query reports selector metadata, table/RLS/trigger state, API-role privileges and route counts. Inspect cron 13 and 27 separately in `cron.job` and `cron.job_run_details`, then compare the Cierre/Europa-MENA/Asia-África counts with the Gate A baseline.

Required results:

- Both selector functions still have owner `postgres`, `prosecdef=false`, `search_path=""`, and ACL `{postgres=X/postgres}`.
- Both selector bodies call the private assignment helper. The operational selector must retain the join to `sjm_ops.mando18_disponibles`.
- The assignment table exists, is owned by `postgres`, has RLS enabled, has no RLS policies, and has no grants to PUBLIC, `anon`, `authenticated`, or `service_role`.
- The helper is SECURITY DEFINER, owned by `postgres`, uses an empty search path, and is executable only by `postgres`.
- Both append-only guard triggers are enabled; the guard function has no PUBLIC/API-role EXECUTE grants.
- Assignment event count is **zero** immediately after migration.
- Both selector calls for route `america` return zero rows.
- Cierre, Europa/MENA and Asia/África operational selector counts match the recorded pre-application baseline; Cierre relay behavior remains intact.
- Cron 13 and 27 complete their next scheduled executions successfully under `postgres`.

Any mismatch is a stop condition. Do not insert an assignment event to “test” production. The active/pause/revocation cases are covered by the isolated PostgreSQL rehearsal.

## 6. Functional rollback (only if approved)

Use `sjm-control360/sql/rollback/20261210_america_relay_assignment_gate_rollback.sql` as one transaction, as `postgres`.

This is intentionally an **audit-preserving functional rollback**, not a destructive schema purge:

- Restores the exact pre-migration live selector definitions, owner, SECURITY INVOKER mode, empty search path and owner-only EXECUTE ACL.
- Removes the private assignment helper.
- Keeps the append-only assignment event table, identity sequence, index, guard function and triggers.
- Preserves every existing assignment/pause/revocation row and appends a final PAUSED event. A later re-application therefore cannot silently reuse an older ACTIVE event.
- Revokes PUBLIC/API-role access to the retained event table, sequence and guard function.
- Does not write a continuity checkpoint or change cron.

The rollback script fails closed if the selectors have drifted, the table/guards are missing or altered, non-owner grants or unexpected RLS policies exist, or the latest legacy checkpoint still explicitly activates America. If it stops, do not remove the guard, drop the event table, or force a rollback. Escalate for a separate reviewed recovery decision.

After rollback verify: America returns zero rows under the restored selectors; Cierre remains available; the event table and RLS remain; all old events remain; latest event is PAUSED; helper is absent; append-only triggers remain enabled; cron jobs continue without errors.

## 7. Re-application and activation

A later re-application will see the preserved event log. The newest PAUSED event remains authoritative; no older ACTIVE event may be reused. Reactivation requires a separate, explicit authorization and a new ACTIVE event with a documented reference, worker, and bounded validity window. Neither this runbook nor the migration grants that authorization.

## 8. Explicit exclusions

- No production change has been made by preparing this runbook.
- No merge to `main`, deployment, cron rescheduling, permission expansion, RLS policy change, or global checkpoint write.
- No changes to the separate `q.priority` issue.
- No active America assignment is created.
