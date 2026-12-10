# America relay — compatibility preflight and rollback rehearsal

**Date:** 2026-12-10  
**Candidate:** `5e19293b68381b787d56aa690542f40f71db7233`  
**Current isolated branch base:** `92cf63e719842d1600ace3a63c6ec09e635229d9`  
**Disposition:** **BLOCKED for real-service compatibility / NOT APPROVED FOR DEPLOYMENT**

## Scope and non-actions

This delivery does not repeat the previous 22 PostgreSQL checks. It runs a separate, targeted PostgreSQL 16 rehearsal for the candidate's role/ACL behavior, a technical checkpoint note, a later pause, and synthetic rollback.

No connection was made to Supabase or the live service. No live DDL/DML, roles, grants, schedules, `q.priority`, `main`, or global checkpoints were changed. The only database and roles created by the rehearsal are temporary CI fixtures and are dropped at the end.

## Why live compatibility cannot yet be certified

The repository's current `main` tree does not contain a schema-only export or migration set for the live `sjm_ops` service. The tracked `backend/schema.sql` defines the unrelated training tables `students`, `workouts`, `exercises`, `assignments`, and `progress_entries`; it does not define `sjm_ops`, the two radar selectors, their owners, or their ACLs.

The tracked Control 360 worker is a public, read-only HTTP page checker. Its scheduled GitHub workflow writes repository evidence; this is not evidence of the Supabase database role or its effective grants.

Consequently, there is no grounded way in this repository to verify the real service's:
- exact relation columns, constraints, indexes, and existing object collisions;
- current owners and `SECURITY DEFINER/INVOKER` mode of both selector functions;
- explicit function ACLs, schema ACLs, table ACLs, and `ALTER DEFAULT PRIVILEGES`;
- runtime role's actual `USAGE`, `SELECT`, and `EXECUTE` rights.

This is an explicit evidence gap, not an assumption that the production schema matches the synthetic fixture.

## Candidate diff and compatibility risks

The candidate adds:
1. `sjm_ops.c360_route_assignment_events_v1` and its index;
2. an append-only trigger guard;
3. `c360_america_relay_assignment_event_v1()`;
4. replacement bodies for `radar_mundial_operational_batch_v2(text)` and `radar_mundial_relevo_lote_v1(text)`.

It intentionally inserts no active assignment and does not use the general checkpoint JSON as route configuration. The old Cierre checkpoint-presence gate and the relay `revision` output are intended to remain.

The SQL does not contain explicit `GRANT` or `REVOKE` statements. That alone does **not** prove access is unchanged:
- PostgreSQL normally grants `PUBLIC EXECUTE` on newly created functions unless the creator's default privileges differ or it is explicitly revoked. The new helper (and trigger function) therefore require an ACL audit.
- New-table privileges depend on the schema owner's default privileges.
- The two `CREATE OR REPLACE FUNCTION` statements omit an explicit `SECURITY DEFINER` or `SECURITY INVOKER` clause. Their real pre-migration security mode must be captured and compared; the migration must not silently change the execution model.
- The new helper and assignment table must be executable/readable by the existing function owner/runtime path without broadening access. The actual owner relationship is currently unknown.

The targeted PostgreSQL rehearsal records these facts against disposable synthetic roles. It is diagnostic only; it cannot substitute for the missing live role snapshot.

## Behavioral contract to preserve

The isolated rehearsal covers this order:
1. migration applied to a disposable database, with no assignment event: both America selectors return zero rows;
2. an explicit synthetic active assignment is inserted only inside the disposable fixture;
3. a new technical checkpoint note is added without any assignment key: both selectors still return the six synthetic America orders and `revision` remains checkpoint metadata;
4. a later synthetic `paused` event is appended: both selectors return zero rows and do not fall back to the earlier active event.

The earlier 22-check PostgreSQL evidence remains the existing evidence and is not rerun by this workflow.

## Order required before any real application

**Do not apply the candidate yet.** The workshop should require, from the service owner through an approved read-only export process, a sanitized schema/ACL snapshot containing:

1. `pg_dump --schema-only --schema=sjm_ops` (or equivalent complete DDL export);
2. `pg_get_functiondef` for both selectors and any called helper;
3. function owner, `prosecdef`, `proconfig`, `proacl`, schema/table ACLs, and relevant `pg_default_acl`;
4. the runtime role name and only its non-secret role attributes/grants (no passwords, tokens, or connection strings);
5. the current table definitions and indexes referenced by both functions.

Then, in an isolated clone of that exact schema and role model:

1. compare every relation/column/type and function signature against the candidate;
2. verify that the migration executor owns or can replace both functions and create the new objects;
3. decide the narrow helper execution model from the verified existing owner relationship; explicitly prevent unintended `PUBLIC EXECUTE` and preserve the selectors' original security mode;
4. capture a complete pre-migration rollback package (function definitions, owners, ACLs, and schema-only DDL);
5. apply the candidate only in that clone, with no active assignment event;
6. verify zero America rows by default, add a synthetic active event, add a technical note, then append a pause and verify zero rows;
7. test rollback from the saved baseline and compare definitions, owners, ACLs, and object inventory byte-for-byte / catalog-for-catalog.

Only after those checks pass can the workshop prepare a reversible deployment decision. A production active assignment is a separate authorization and must never be seeded by this migration.

## Rollback rehearsal and limitation

The new PostgreSQL script snapshots the two baseline function definitions and their synthetic owner/ACL/security metadata, applies the candidate, restores those function definitions, removes the helper/guard/table, and verifies the synthetic catalog is back to baseline.

This is a real rollback rehearsal in PostgreSQL, but it is **not** a full live-service rollback proof: the live definitions and ACLs are not available. For the real deployment, preserve a sanitized schema-only backup and exact function/ACL snapshot before applying anything. If any real assignment events have been recorded, export/preserve that append-only audit history before any rollback decision; do not delete it as a side effect.

## Evidence

The workflow artifact `america-compatibility-preflight` contains the JSON execution record. A successful CI run means the diagnostic rehearsal completed; it does **not** mean the live-service deployment is approved.


## First ACL/security probe observations

The first isolated PostgreSQL run established, with synthetic baseline functions and roles:

- Existing selector ACL entries were preserved by `CREATE OR REPLACE FUNCTION`.
- The new assignment table had no `PUBLIC` table privileges under standard PostgreSQL defaults.
- The new helper did have `PUBLIC EXECUTE` under standard PostgreSQL defaults.
- Both synthetic baseline selectors started as `SECURITY DEFINER` and became `SECURITY INVOKER` after the candidate replacement.

The first run stopped at the security-mode assertion before the technical-note, pause, and rollback stages. The harness was then adjusted to retain these as explicit blockers and continue the remaining isolated checks. The final CI artifact, not this first attempt, is the source for whether those later stages completed.


## Final targeted PostgreSQL 16 rehearsal result

Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48554983818

- **14 targeted assertions recorded; 11 passed and 3 failed as security/compatibility blockers.**
- Migration alone: both selectors returned zero America rows.
- Explicit synthetic assignment + new technical checkpoint note: both selectors returned six rows; relay `revision` was 520.
- Later synthetic pause: both selectors returned zero rows.
- Synthetic rollback: restored both original selector definitions, owners, ACLs and `SECURITY DEFINER` flags; removed the helper, trigger function and assignment table.
- Temporary PostgreSQL database and both synthetic roles were dropped.

The three failed assertions are intentional stop signals, not a CI infrastructure failure:
1. helper function has default `PUBLIC EXECUTE`;
2. both selector functions changed from `SECURITY DEFINER` to `SECURITY INVOKER` in the synthetic compatibility baseline;
3. the synthetic runtime role then failed with SQLSTATE `42501` (`permission denied for table mando18_avances`).

**Decision:** the behavioral ordering and synthetic rollback are demonstrated, but the candidate fails the no-access-widening / role-compatibility gate. Do not deploy or add an active assignment. The live schema/role snapshot remains required to decide the precise safe correction.


## Next step — exact read-only service snapshot (prepared, not executed)

A read-only catalog snapshot script is now provided at:

`sjm-control360/sql/diagnostics/20261210_sjm_ops_readonly_compatibility_snapshot.sql`

It opens a `READ ONLY` transaction and returns one JSON document containing:
- `sjm_ops` schema owner and expanded schema ACL;
- relations, columns, constraints, indexes, triggers and RLS policies;
- all function/procedure definitions in `sjm_ops`, owners, `prosecdef`, configuration and expanded ACLs;
- schema-specific and global default privileges for the schema owner, session user and current user;
- effective session/current role context and current-user role memberships;
- effective schema and relation privileges;
- catalog dependencies recorded for the two selector functions.

**How the service owner should run it:** use an approved read-only connection that assumes the same effective role as the deployed service. A SQL-editor session running as an administrator is not a substitute for the runtime role's effective permissions. The script does not read passwords, API keys, tokens or `pg_authid`; it does include function source text, so inspect locally and redact any embedded literal secrets before sharing the output.

Example from the repository root:

```bash
psql -X -v ON_ERROR_STOP=1 -f sjm-control360/sql/diagnostics/20261210_sjm_ops_readonly_compatibility_snapshot.sql > sjm_ops_readonly_snapshot.json
```

The script has not been run against Supabase or the live service. Its SQL is additionally exercised against a disposable synthetic PostgreSQL schema in the isolated CI rehearsal. The resulting snapshot is the required input for the next compatibility comparison; until it exists, the candidate remains blocked.

## Corrected assertion count

The latest targeted run contains **17 assertions: 14 passed and 3 intentionally failed security/role gates**. Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48563126135. The read-only snapshot query and its READ ONLY transaction check passed against the disposable synthetic PostgreSQL 16 fixture. The 22 earlier PostgreSQL checks were not repeated.


The read-only snapshot query was type-checked against PostgreSQL 16 during its first CI attempt; the run caught a catalog function argument type mismatch in the sequence/table ACL default selector. The candidate SQL now casts that object-kind selector explicitly to PostgreSQL's internal `"char"` type, and the isolated rehearsal is being rerun against this corrected revision.


The snapshot SQL was validated in PostgreSQL 16 CI. The first attempts caught and corrected a SQL literal-quoting issue in the internal `"char"` cast used for the ACL default selector. The next isolated run verifies the corrected query and the existing behavior/rollback assertions together.


## Latest isolated run

Run `48563126135` completed successfully as a CI diagnostic job. It validated the snapshot query in a read-only PostgreSQL 16 transaction and retained the three expected security/role blockers. The JSON artifact is `america-compatibility-preflight` (artifact ID `16413850745`). The report status remains `diagnostic_completed_real_service_compatibility_blocked`; CI success is not deployment approval.
