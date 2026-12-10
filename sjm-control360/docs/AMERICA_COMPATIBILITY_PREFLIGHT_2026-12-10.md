# America relay — live-schema compatibility preflight

**Date:** 2026-12-10  
**Branch:** `control360/america-relay-assignment-isolated-20261210`  
**Validated code commit:** `960c2b588ad70b45555e591f0043fe3b9df16f40`  
**Candidate migration SHA-256:** `df03dd8f6b60b2080adc62793f936ddc1ec222f4ff6ef4271e76074cb5761130`  
**Disposition:** live catalog and runtime context inspected read-only; PostgreSQL 17 rehearsal passed; **not deployed / not approved for production application**.

## Scope and non-actions

This work advances the previous synthetic preflight by capturing the live `sjm_ops` catalog in an explicit read-only transaction, identifying the actual cron caller roles, and rebuilding the disposable test fixture from the live function definitions and relevant schema types.

The live snapshot was read-only. No production DDL or DML, role/grant changes, cron changes, checkpoint writes, `q.priority` edits, merges, or deployments were performed. The CI rehearsal used only synthetic rows and temporary NOLOGIN roles in a disposable PostgreSQL 17 database, which was dropped after the run.

## Read-only live snapshot

Captured at **2026-12-10 16:13:44 UTC**:

- Server: PostgreSQL **17.11**.
- `session_user = postgres`, `current_user = postgres`.
- `transaction_read_only = on`.
- `sjm_ops` owner: `postgres`.
- Schema ACL: `postgres=USAGE,CREATE`; `service_role=USAGE`.
- The snapshot captured relation kinds, columns, constraints, indexes, triggers, RLS flags, policies, function definitions/owners/security modes/ACLs, relevant default privileges, role memberships and effective relation privileges. It did not read table rows, credentials, `pg_authid`, API keys, or tokens. The raw catalog dump is not committed; this file records the necessary sanitized findings.

### Actual scheduled callers

| Cron job | Schedule | Command | DB role | Last three recorded runs |
|---|---|---|---|---|
| 13 | `*/15 * * * *` | `SELECT sjm_ops.orchestrator_tick();` | `postgres` | 16:15, 16:00, 15:45 UTC — succeeded |
| 27 | `*/30 * * * *` | Includes `SELECT sjm_ops.radar_mundial_america_feed_handoff_v1();` | `postgres` | 16:00, 15:30, 15:00 UTC — succeeded |

`orchestrator_tick()` is SECURITY DEFINER, owned by `postgres`, and dispatches `route_identified_cases()`; that function is also SECURITY DEFINER/owned by `postgres` and calls `radar_mundial_operational_batch_v2(text)`. Cron 27 invokes `radar_mundial_america_feed_handoff_v1()`, which calls `radar_mundial_relevo_lote_v1(text)`. The handoff function is SECURITY INVOKER and owner-only. Thus `postgres` is the effective runtime role for both selector paths; `service_role` is not their caller.

### Live function contracts

| Function | Owner | Security mode | Execute ACL | Contract |
|---|---|---|---|---|
| `radar_mundial_operational_batch_v2(text)` | postgres | INVOKER | postgres only | Existing table result ending in `closure_candidates jsonb` |
| `radar_mundial_relevo_lote_v1(text)` | postgres | INVOKER | postgres only | `revision bigint, order_id bigint, radar_id integer, tarea text, last_at timestamptz, last_hint text` |
| `c360_radar_claim_gate_v1(text,text,smallint)` | postgres | INVOKER | postgres only | `RETURNS text` |

Relevant live types and object kinds confirmed:

- `control360_radar_queue_reconciled_v4.resolved_radar`: `smallint`.
- `c360_mando18_routing_v1.route_priority`: `bigint`; the view is `security_invoker=true`.
- `mando18_avances.orden`: `bigint`; `referencia` and `detalle` are NOT NULL.
- `control_continuity_checkpoints_v1.revision`: `bigint GENERATED ALWAYS AS IDENTITY`.
- `mando18_disponibles` and `control360_radar_queue_reconciled_v4` are views.
- The three candidate object names were absent at snapshot time.

Effective access checks:

- `service_role` has `USAGE` on `sjm_ops`, but no direct SELECT on `mando18_avances` and no EXECUTE on either selector.
- `anon` and `authenticated` have no `USAGE` on `sjm_ops` and no direct privileges on the four inspected `mando18*` tables.
- Both selectors are owner-only SECURITY INVOKER functions. The migration must preserve that exact state; it must not grant the selectors to `service_role`, `authenticated`, or PUBLIC.

## Security observations — separate from the America candidate

Supabase's table inventory flagged four existing tables with RLS disabled: `sjm_ops.mando18`, `mando18_avances`, `mando18_decisiones`, and `mando18_modo`. A direct catalog privilege check found no schema USAGE or table privileges for `anon`/`authenticated` on these objects. The warning is therefore not evidence of direct access by those roles under the current ACLs, but RLS remains a defense-in-depth issue. No RLS policy was changed automatically.

The Supabase security advisor also reports 14 public SECURITY DEFINER RPCs executable by `authenticated`. Seven SJM-related functions were inspected: `sjm_c360_mobile_read_v1`, `sjm_c360_good_news_v1`, `sjm_c360_owner_panel_snapshot_v1`, `sjm_kairos_owner_siga_v1`, and `sjm_mando18`/ `v2` / `v3`. The reviewed paths enforce owner/session/allowlist checks directly or delegate to a checked helper. Seven other findings remain outside this America task and require separate review: business create/member-role, CRM advance-stage, inventory movement, Kairós notice-confirm/read-status, and UI alert RPCs. No permissions were changed.

## Candidate security behavior

The isolated migration now:

1. Captures both selectors' original owner and SECURITY mode before replacement, then restores their actual SECURITY INVOKER mode.
2. Preserves the original owner-only function ACLs.
3. Adds the append-only assignment event table with RLS enabled and no API-role grants or policies.
4. Uses a narrowly scoped helper in the private `sjm_ops` schema, with an empty search path and no PUBLIC EXECUTE.
5. Grants helper EXECUTE only to the existing selector owner (`postgres` in the live snapshot).
6. Revokes PUBLIC EXECUTE from the trigger guard.
7. Fails closed before DDL if an INVOKER selector is executable by PUBLIC; it does not broaden helper access to make that unsafe path work.

The helper selects the newest event first. A later pause, revocation, invalid event, wrong worker, or expired event therefore blocks the route instead of falling back to an older active event. A technical progress checkpoint is not assignment configuration.

## PostgreSQL 17 rehearsal

- CI run: [48625723157](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48625723157)
- Result: **42 assertions passed; 0 failed**.
- CI engine: PostgreSQL 17.12; live snapshot: PostgreSQL 17.11.
- Candidate SHA-256: `df03dd8f6b60b2080adc62793f936ddc1ec222f4ff6ef4271e76074cb5761130`.
- Rollback SHA-256: `6d98d1831ca0a7fe225d202777c26c439682aef1265ed9c735b32607b84a0256`.
- Read-only post-application verification SQL SHA-256: `ddedf77ce82b2cf26350821b0f26dba29b4b8fa0cbf8337d22c1686c23a9aab1`.
- Artifact: `america-compatibility-preflight` (ID `16444124419`).
- The disposable database and all synthetic roles were dropped.

The fixture uses the captured live definitions of both selectors and the claim-gate function, with the actual signatures, owner/ACL/security modes and relevant column types. It also models the actual `postgres` cron caller and the `service_role`/authenticated access boundaries.

Verified:

- The original live selector bodies return zero America rows while the latest checkpoint has no assignment key.
- The candidate migration preserves both owner-only SECURITY INVOKER selectors.
- No assignment means zero America rows.
- An explicit synthetic active event permits six rows; a later technical note does not cut the assignment.
- The operational selector retains the live join to `mando18_disponibles`; an orphan routing row is excluded by both selectors.
- The Cierre path still calls the live `(text,text,smallint) RETURNS text` claim gate.
- A later pause blocks America without falling back.
- A PUBLIC-callable INVOKER selector makes the migration abort before creating candidate objects.
- The read-only post-application verification SQL executes successfully and confirms the expected empty assignment log, RLS/ACL state, closed America routes and available Cierre routes.
- The actual operator rollback SQL restores the captured selector source logic, owner, ACL and SECURITY mode; removes the private helper; retains the append-only assignment table and guard; preserves existing events; and appends a final PAUSED event.
- After rollback, America remains closed and Cierre remains available.

The older PostgreSQL 16 workflow was converted to manual-only because it retained a stale pinned-blob guard. Its earlier failure is not a candidate SQL failure. The PostgreSQL 17 run above is the current authoritative rehearsal. The manual rerun workflow also uses the same current PostgreSQL 17 test and rollback artifacts.

## Final pre-deployment recheck — 2026-12-10 19:17 UTC

A second read-only Supabase check confirmed the original state is still intact:

- PostgreSQL 17.11; `session_user=current_user=postgres`; transaction read-only.
- Selector owners, SECURITY INVOKER modes, empty search paths, ACLs and MD5 fingerprints are unchanged from the captured baseline.
- The candidate event table, helper and guard function remain absent.
- Latest continuity checkpoint is revision **548**, with no `america_exclusive_assignment_v1` key.
- Cron 13 and 27 remain active under `postgres`; their last three recorded runs succeeded. Cron 13's latest run completed at 19:15 UTC; cron 27's latest run completed at 19:00 UTC.

## Decision and remaining gate

**Keep the candidate isolated. Do not apply or deploy it yet.** The live catalog/runtime snapshot and the PostgreSQL 17 compatibility rehearsal are now complete. The audit-preserving rollback SQL and operator runbook are now included and exercised in CI. What remains is explicit production-application approval and an operator-reviewed deployment/rollback window. No active America assignment is seeded by this migration; activating one is a separate action and is not authorized by this test.

The separate `q.priority` issue remains untouched. No change was made to `main`, production roles, schedules, or global checkpoints.
