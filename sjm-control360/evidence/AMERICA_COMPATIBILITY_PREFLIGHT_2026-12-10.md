# America relay assignment — live-schema compatibility evidence

**Date:** 2026-12-10  
**Branch:** `control360/america-relay-assignment-isolated-20261210`  
**Validated code commit:** `960c2b588ad70b45555e591f0043fe3b9df16f40`  
**Candidate migration SHA-256:** `df03dd8f6b60b2080adc62793f936ddc1ec222f4ff6ef4271e76074cb5761130`

## Live snapshot

A read-only catalog snapshot was captured from the connected Supabase project at **2026-12-10 16:13:44 UTC** in PostgreSQL **17.11**, with `session_user=current_user=postgres` and `transaction_read_only=on`.

Cron 13 (`*/15 * * * *`) runs `sjm_ops.orchestrator_tick()` as postgres and dispatches the operational selector path. Cron 27 (`*/30 * * * *`) runs the America feed-handoff function as postgres. The last three recorded executions of both jobs succeeded.

Both selector functions are owner-only SECURITY INVOKER functions owned by postgres. The claim gate is `c360_radar_claim_gate_v1(text,text,smallint) RETURNS text`. The live snapshot confirms `resolved_radar smallint`, `route_priority bigint`, and the relevant view/table object kinds.

`service_role` has schema USAGE but no selector EXECUTE or direct SELECT on the inspected tables. `anon` and `authenticated` have no `sjm_ops` schema USAGE. The raw catalog output was not committed; this evidence records the sanitized compatibility facts only.

## PostgreSQL 17 CI result

- Run: [48625723157](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48592370184)
- Result: **42 assertions passed; 0 failed.**
- Engine: ephemeral PostgreSQL 17.12, matching the live PostgreSQL 17 major version.
- Artifact: `america-compatibility-preflight` (ID `16444124419`).
- Disposable database and all synthetic NOLOGIN roles were dropped after the run.

The test fixture uses the captured live definitions of both selectors and the claim gate, plus the live owner, ACL, SECURITY INVOKER, function-signature and relevant column-type contracts.

## Verified

1. The original live selector bodies return zero America rows when the latest checkpoint has no assignment key.
2. Both selectors retain their live SECURITY INVOKER mode, owner and owner-only ACL.
3. The claim gate remains `(text,text,smallint) RETURNS text`; Cierre can still call it.
4. The new helper has no PUBLIC EXECUTE and is limited to the existing selector owner.
5. The new assignment table has RLS enabled and no API-role grants.
6. `service_role` and `authenticated` cannot invoke the owner-only selectors or read the assignment table.
7. PUBLIC EXECUTE on an INVOKER selector causes the candidate migration to abort before creating objects.
8. No assignment means zero America rows; an active event permits six synthetic rows; a technical checkpoint note does not cut the assignment; a later pause blocks it without fallback.
9. The operator rollback SQL restores the captured selector source logic, owners, ACLs and SECURITY INVOKER modes.
10. Rollback removes the helper but preserves the append-only assignment table, its prior event rows and guard triggers, and appends a final PAUSED event.
11. After rollback, the legacy selectors remain fail-closed for America while Cierre remains available.

## Separate security findings

The Supabase inventory flagged RLS disabled on `sjm_ops.mando18`, `mando18_avances`, `mando18_decisiones`, and `mando18_modo`. Direct catalog checks found no `anon`/`authenticated` schema USAGE or table privileges on those objects; this remains a defense-in-depth review, not a proven direct-access path.

The security advisor reports 14 public SECURITY DEFINER RPCs executable by `authenticated`. Seven SJM owner/control RPCs were inspected and contain owner/session/allowlist checks directly or through a checked helper. Seven business/CRM/inventory/notice RPC findings remain outside this America task. No permissions or RLS policies were changed.

## Operator rollback and production runbook

The read-only post-application query is `sjm-control360/sql/diagnostics/20261210_america_post_apply_verify.sql`; it was executed inside a read-only transaction in CI. The exact rollback SQL is `sjm-control360/sql/rollback/20261210_america_relay_assignment_gate_rollback.sql`. It was executed in the disposable PostgreSQL 17 rehearsal. It intentionally preserves audit history instead of dropping the new event table, and it appends a PAUSED event to prevent a later re-application from reusing an old ACTIVE event.

The production preflight, application gates, post-application checks and rollback stop conditions are documented in `sjm-control360/docs/AMERICA_PRODUCTION_RUNBOOK_2026-12-10.md`.

## Operator verification and rollback

The read-only post-application query `sjm-control360/sql/diagnostics/20261210_america_post_apply_verify.sql` was executed in the disposable PostgreSQL 17 rehearsal. The audit-preserving rollback SQL `sjm-control360/sql/rollback/20261210_america_relay_assignment_gate_rollback.sql` was also executed; it restores the original selector logic and preserves the append-only event history while adding a final PAUSED event.

The production apply, verification and rollback gates are documented in `sjm-control360/docs/AMERICA_PRODUCTION_RUNBOOK_2026-12-10.md`.

## Final live-state recheck — 2026-12-10 19:17 UTC

A read-only recheck confirms PostgreSQL 17.11, the original selector owner/ACL/security fingerprints, and absence of all candidate objects. The latest checkpoint is revision **548** with no America assignment key. Cron 13 and 27 are active under postgres and their last three recorded runs succeeded. No production mutation was made.

## Remaining production gate

**Do not deploy or activate America yet.** The live catalog and runtime-role context are now captured and the PostgreSQL 17 compatibility rehearsal passes. Production application and rollback still require explicit approval and an operator-reviewed window. The migration does not seed an active assignment.

No change was made to `main`, `q.priority`, production roles, schedules, Supabase production, or global checkpoints.
