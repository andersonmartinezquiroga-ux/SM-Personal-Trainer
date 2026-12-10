# America relay assignment gate — isolated candidate (2026-12-10)

**Status:** live schema and cron role inspected read-only; PostgreSQL 17 compatibility rehearsal passed with 34/34 assertions. Candidate remains isolated, not deployed, not applied to Supabase, not merged, and no active America assignment is created.

## Provenance

- Diagnostic event: `sjm_ops.control_continuity_events_v1.id = 1736`.
- Diagnostic base checkpoint revision: `519`.
- A prior checkpoint revision `497` contained `america_exclusive_assignment_v1 = {state: active, worker: cierre}`; revision `519` did not contain that key.
- Live selector definitions and ACLs were inspected in a read-only PostgreSQL 17.11 snapshot.
- Cron 13 and cron 27 both run as `postgres`; these are the actual caller paths for the operational and America feed-handoff selectors.

## Candidate design

The migration adds a dedicated append-only event table, `sjm_ops.c360_route_assignment_events_v1`, and one helper, `sjm_ops.c360_america_relay_assignment_event_v1()`.

The insert guard serializes America assignment writes through transaction commit and server-stamps each event. The helper first selects the newest America assignment event by server-recorded time and identity, then validates it. It returns an event ID only when all conditions hold:

- latest event is `state='active'`;
- `worker='cierre'`;
- non-empty explicit `assignment_ref`;
- `valid_from <= statement_timestamp() < valid_until`;
- `valid_until > valid_from`.

A later `paused`, `revoked`, invalid, wrong-worker, or expired event is the newest event and therefore returns no assignment. The helper does not fall back to an older active event. No event means no assignment and zero America rows.

Both selectors use that same helper. The operational selector preserves the prior checkpoint-existence behavior for `cierre`, `europa_mena`, and `asia_africa`; only America changes its gate. The relay selector preserves Cierre's checkpoint-based behavior and keeps other route values empty as before. The existing `revision` output column remains checkpoint metadata when a checkpoint exists (and is NULL if none exists); it is not used to authorize America.

## Live security contract

The read-only live snapshot confirmed:

- both selectors are owned by `postgres`, SECURITY INVOKER, and EXECUTE is granted only to `postgres`;
- `c360_radar_claim_gate_v1(text,text,smallint)` returns `text` and is also owner-only SECURITY INVOKER;
- the scheduled cron caller is `postgres`; `service_role` has schema USAGE but no selector EXECUTE or direct SELECT on the inspected tables;
- `anon` and `authenticated` have no USAGE on `sjm_ops`.

The migration captures each selector's original owner and `prosecdef` flag before replacement, then explicitly restores the original SECURITY INVOKER mode. It preserves the original owner-only ACLs.

The new helper is SECURITY DEFINER only inside the non-API `sjm_ops` schema, uses an empty search path and schema-qualified objects, has PUBLIC EXECUTE revoked, and is executable only by the existing selector owner. The trigger guard also has PUBLIC EXECUTE revoked. The new assignment table has RLS enabled, no policy, and no direct API-role grants. If an INVOKER selector is PUBLIC-callable, the migration aborts before DDL rather than widening helper access.

## PostgreSQL 17 compatibility and rollback evidence

The live-shaped fixture contains the captured live selector and claim-gate definitions, actual function signatures, owner-only ACLs, SECURITY INVOKER modes, and relevant schema types.

CI run [48625723157](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48624649673): **42 assertions passed; 0 failed** on PostgreSQL 17.12. It verifies:

- original America selectors are closed when the latest checkpoint lacks the assignment key;
- migration preserves the live SECURITY INVOKER modes and owner-only ACLs;
- no default America activation;
- active event permits six synthetic America rows;
- a technical note does not cut an active assignment;
- the Cierre path still calls the live smallint/text claim-gate contract;
- later pause wins without fallback;
- PUBLIC EXECUTE on an INVOKER selector fails closed before DDL;
- the read-only post-application verification SQL is executed successfully and checks the expected role, RLS, helper, route and assignment-log state;
- the operator rollback SQL restores the captured selector source logic, owners, ACLs and SECURITY INVOKER modes;
- rollback removes the private helper but preserves the append-only event table, sequence, index and guard triggers;
- rollback preserves earlier assignment events and appends a final PAUSED event;
- after rollback, America remains closed and Cierre remains available.

The test used only synthetic rows and temporary NOLOGIN roles in a disposable PostgreSQL database. It executed the exact operator rollback artifact, including its pause-event append and history-preservation checks. The live Supabase project was read only; no production DDL/DML was applied.

The production application and rollback sequence is documented in [the operator runbook](AMERICA_PRODUCTION_RUNBOOK_2026-12-10.md).

## Separate security follow-up

Supabase flags four existing `mando18*` tables with RLS disabled. Current catalog ACLs show no direct schema/table access for `anon` or `authenticated`; do not change those policies as part of this America migration. The advisor also reports 14 public SECURITY DEFINER RPCs executable by authenticated. Seven SJM owner/control functions were reviewed and contain owner/session checks or delegate to a checked helper; seven business/CRM/inventory/notice RPC findings remain for a separate review. No permissions were changed here.

## Separate issue intentionally untouched

Diagnostic 1736 also recorded SQLSTATE `42703` for `q.priority` in the closure-team queue query. The inspected `sjm_ops.sjm_closure_team_queue_v1` schema has `priority_order`, not `priority`. This issue is documented separately and is **not** changed by this candidate.

## Explicit exclusions

- No Supabase production DDL/DML or function replacement.
- No `control_continuity_checkpoints_v1` revision added.
- No main-branch changes, merge, deployment, cron forcing, search, schedule or permission changes.
- No America reactivation or active assignment seed.
- No changes to the separate `q.priority` issue.
