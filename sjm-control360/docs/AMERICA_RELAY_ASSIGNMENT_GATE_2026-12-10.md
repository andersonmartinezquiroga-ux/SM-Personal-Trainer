# America relay assignment gate — isolated candidate (2026-12-10)

**Status:** isolated code candidate and local synthetic test only. Not deployed, not applied to Supabase, not merged, and no active America assignment is created.

## Provenance

- Diagnostic event: `sjm_ops.control_continuity_events_v1.id = 1736`.
- Diagnostic base checkpoint revision: `519`.
- A prior checkpoint revision `497` contained `america_exclusive_assignment_v1 = {state: active, worker: cierre}`; revision `519` did not contain that key.
- Production definitions inspected read-only:
  - `sjm_ops.radar_mundial_operational_batch_v2(text)`
  - `sjm_ops.radar_mundial_relevo_lote_v1(text)`
- The old America predicate read the latest general checkpoint row and required `state='active' AND worker='cierre'`. A routine progress checkpoint without the key therefore suppressed America.

## Candidate design

The migration adds a dedicated append-only event table, `sjm_ops.c360_route_assignment_events_v1`, and one helper, `sjm_ops.c360_america_relay_assignment_event_v1()`.

The insert guard serializes America assignment writes through transaction commit and server-stamps each event. The helper first selects the newest America assignment event by server-recorded time and identity, then validates it. It returns an event ID only when all conditions hold:

- latest event is `state='active'`;
- `worker='cierre'`;
- non-empty explicit `assignment_ref`;
- `valid_from <= statement_timestamp() < valid_until`;
- `valid_until > valid_from`.

A later `paused`, `revoked`, invalid, wrong-worker, or expired event is the newest event and therefore returns no assignment. The helper does not fall back to an older active event. No event means no assignment and zero America rows.

Both selectors use that same helper. The operational selector preserves the prior checkpoint-presence behavior for `cierre`, `europa_mena`, and `asia_africa`; only America changes its gate. The relay selector preserves Cierre's checkpoint-based behavior and keeps other route values empty as before. The existing `revision` output column remains checkpoint metadata when a checkpoint exists (and is NULL if none exists); it is not used to authorize America.

### Selector security and helper ACL

Before replacing either selector, the migration captures its owner and original `prosecdef` flag. After replacement it restores the original `SECURITY DEFINER` or `SECURITY INVOKER` mode; existing selector owners and ACLs are preserved.

The new helper is `SECURITY DEFINER`, has an empty search path, and has default `PUBLIC EXECUTE` revoked. Its EXECUTE grant is restricted to existing selector owners and explicit EXECUTE grantees of INVOKER selectors. The new trigger guard also has `PUBLIC EXECUTE` revoked. No direct SELECT on the new assignment table is granted to callers. If an INVOKER selector has PUBLIC EXECUTE, the migration aborts before DDL rather than widening the helper to PUBLIC.

The migration does **not** change existing selector ACLs, production roles, schedules, `q.priority`, or global checkpoints. It creates only the narrowly scoped ACL entries required for the new private helper. It inserts no active assignment and does not copy the historical JSON key.

## Local tests

Run from the repository root:

```bash
python -m unittest discover -s sjm-control360/tests -p 'test_america_relay_assignment_gate.py' -v
```

The suite uses only Python's standard library and an in-memory SQLite fixture. It exercises both selector predicates with six synthetic America orders and synthetic Cierre/Europe/MENA/Asia/Africa routes. It covers explicit active assignment to Cierre, progress-note independence, historical checkpoint key not granting access, later pause/revocation, missing/invalid/expired config, no fallback from an invalid latest event, and unchanged non-America routes. Static checks tie the test predicates to the candidate PostgreSQL helper and verify both production function signatures are wired to it.

This is a local logic harness, not a live PostgreSQL integration test. No Supabase connection is used by the tests.


## PostgreSQL 16 compatibility rehearsal

The targeted isolated CI rehearsal completed with **24 assertions passed and 0 failed**: [run 48568994398](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48569739744). It includes mixed SECURITY DEFINER/INVOKER selectors, restricted helper ACLs, fail-closed handling for PUBLIC-callable INVOKER selectors, runtime invocation, no default America activation, technical-note independence, pause precedence, and synthetic rollback.

This remains synthetic evidence only. The live `sjm_ops` schema and effective service/migration roles still require approved read-only snapshots before any production compatibility claim or deployment.

## Separate issue intentionally untouched

Diagnostic 1736 also recorded SQLSTATE `42703` for `q.priority` in the closure-team queue query. The inspected `sjm_ops.sjm_closure_team_queue_v1` schema has `priority_order`, not `priority`. This issue is documented separately and is **not** changed by this candidate.

## Explicit exclusions

- No Supabase DDL/DML or production function replacement.
- No `control_continuity_checkpoints_v1` revision added.
- No main-branch changes, merge, deployment, cron forcing, search, schedule or permission changes.
- No America reactivation or active assignment seed.
- No changes to the separate `q.priority` issue.
