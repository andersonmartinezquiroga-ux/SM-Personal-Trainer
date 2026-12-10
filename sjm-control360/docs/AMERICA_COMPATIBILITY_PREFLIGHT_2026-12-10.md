# America relay — compatibility preflight and rollback rehearsal

**Date:** 2026-12-10  
**Branch:** `control360/america-relay-assignment-isolated-20261210`  
**Candidate migration SHA-256:** `965a9d3721966fa0536f281aba39a32929952ed39119f7aa3b1cbfe2fae20943`  
**Disposition:** **BLOCKED for real-service compatibility / NOT APPROVED FOR DEPLOYMENT**

## Scope and non-actions

This is a separate, targeted PostgreSQL 16 rehearsal. It does not repeat the previous 22 PostgreSQL checks. It exercises selector ownership/ACL/security compatibility, a technical checkpoint note, a later pause, fail-closed behavior for a PUBLIC-callable INVOKER selector, and synthetic rollback.

No connection was made to Supabase or the live service. No live DDL/DML, roles, grants, schedules, `q.priority`, `main`, or global checkpoints were changed. The disposable PostgreSQL database and synthetic NOLOGIN roles are dropped at the end of each run.

## Why live compatibility cannot yet be certified

The repository does not contain a sanitized schema-only export of the live `sjm_ops` service schema or an approved read-only snapshot of the deployed service role. Consequently, real-service compatibility cannot be inferred from the synthetic fixture.

The live evidence still required is:
- exact relation columns, types, constraints, indexes and existing object collisions;
- current owners and `SECURITY DEFINER/INVOKER` mode of both selector functions;
- explicit function ACLs, schema ACLs, relevant table ACLs and `ALTER DEFAULT PRIVILEGES`;
- effective runtime role, its memberships, and its actual `USAGE`, `SELECT` and `EXECUTE` rights;
- the role that will execute the migration, if different from the runtime role.

This is an evidence gap, not an assumption that production matches the synthetic fixture.

## Candidate design and corrected security behavior

The candidate adds:
1. `sjm_ops.c360_route_assignment_events_v1` and its index;
2. an append-only trigger guard;
3. `c360_america_relay_assignment_event_v1()`;
4. replacement bodies for `radar_mundial_operational_batch_v2(text)` and `radar_mundial_relevo_lote_v1(text)`.

The candidate now captures each selector's original owner and `prosecdef` mode before replacement. Because `CREATE OR REPLACE FUNCTION` can reset an omitted SECURITY clause to INVOKER, the migration explicitly restores each captured mode after replacement. Existing selector owners and ACLs are preserved.

The assignment helper is `SECURITY DEFINER`, owned by the migration executor, and uses an empty search path with schema-qualified objects. The migration revokes default `PUBLIC EXECUTE` from the new helper and trigger guard. It grants helper execution only to:
- owners of the existing selectors (needed when a selector is `SECURITY DEFINER`);
- explicit existing EXECUTE grantees of selectors that are `SECURITY INVOKER`.

The new assignment table receives no direct `PUBLIC` data privileges and no direct SELECT grant is added for callers. If an INVOKER selector is executable by `PUBLIC`, the migration aborts before creating candidate objects: granting the private helper to PUBLIC would widen access. This is intentionally fail-closed.

The candidate does not seed an active assignment, copy the historical checkpoint JSON key, or use general progress checkpoints as route configuration. Existing non-America checkpoint behavior and the relay `revision` output are preserved in the synthetic rehearsal.

## Behavioral contract verified in PostgreSQL 16

The isolated run covers:
1. migration applied with no assignment event: both America selectors return zero rows;
2. explicit synthetic active assignment inserted only inside the disposable fixture;
3. a new technical checkpoint note without any assignment key: both selectors still return six synthetic America orders and relay `revision` remains checkpoint metadata;
4. a later synthetic `paused` event: both selectors return zero rows without falling back to the earlier active event;
5. rollback restores the exact original selector definitions, owners, ACLs and SECURITY modes and removes all candidate assignment objects.

The synthetic baseline includes one `SECURITY DEFINER` selector and one `SECURITY INVOKER` selector with separate explicit caller roles. It verifies that the INVOKER caller can use the private helper without receiving direct SELECT on the new assignment table. It also temporarily makes the INVOKER selector PUBLIC-callable and confirms the migration aborts without changing metadata or creating objects.

## Latest targeted run

- CI run: [48568994398](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48569739744)
- Result: **24 assertions passed; 0 failed.**
- The expected fail-closed SQL exception in the PUBLIC/INVOKER simulation is captured as a passing assertion; it is not a CI failure.
- Disposable database and all synthetic roles were dropped.
- The 22 earlier PostgreSQL checks were not repeated.

A separate legacy workflow run [48568542508](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48568542508) stopped at its pinned-blob guard because its script still expects the earlier candidate hash `757eb450840a10818f52b23c0441d3a8335edd3e`. It failed before running its PostgreSQL integration assertions; it did not repeat the earlier 22 checks. The current targeted preflight above is the valid evidence for this candidate revision.

## Read-only service snapshot — prepared, not executed

Script:
`sjm-control360/sql/diagnostics/20261210_sjm_ops_readonly_compatibility_snapshot.sql`

It opens an explicit `READ ONLY` transaction and captures:
- `sjm_ops` schema owner and expanded schema ACL;
- relation definitions, columns, constraints, indexes, triggers and RLS policies;
- definitions, owners, `prosecdef`, configuration and ACLs for the two selectors and `c360_radar_claim_gate_v1` only;
- relevant default privileges for the schema owner, current/session role and those function owners;
- role attributes and memberships for the schema owner, selector/helper owners and current/session role;
- effective schema/relation privileges and catalog dependencies.

It does not read table rows, passwords, API keys, tokens or `pg_authid`. Only the relevant function definitions are included; still inspect the output locally before sharing it.

Run it through an approved read-only connection using the actual effective service runtime role. If the migration executor is a different role, run a second copy in a separate read-only session as that role. A SQL-editor session running as an administrator is not a substitute for the runtime role's effective permissions.

Example from the repository root:

```bash
psql -X -qAt -v ON_ERROR_STOP=1 -f sjm-control360/sql/diagnostics/20261210_sjm_ops_readonly_compatibility_snapshot.sql > sjm_ops_readonly_snapshot.json
```

The script has been exercised against a disposable synthetic PostgreSQL 16 schema. It has not been run against Supabase or the live service.

## Decision and next requirement

**Do not apply or deploy the candidate yet.** The only remaining blockers are the missing live schema/role evidence and the absence of a live-service compatibility/rollback rehearsal.

The next input is the sanitized read-only snapshot from the service owner. Compare it against the candidate in an isolated clone of that exact schema and role model, then prepare the reversible deployment decision. Production activation remains a separate authorization and must never be seeded by this migration.

The separate `q.priority` issue remains untouched.
