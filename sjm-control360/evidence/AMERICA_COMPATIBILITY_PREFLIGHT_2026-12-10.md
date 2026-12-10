# America relay assignment — compatibility preflight evidence
**Date:** 2026-12-10  
**Branch:** `control360/america-relay-assignment-isolated-20261210`  
**Validated branch commit:** `3211d0884ede2d39aa9527446be20a9405ec4328`  
**Candidate migration SHA-256:** `965a9d3721966fa0536f281aba39a32929952ed39119f7aa3b1cbfe2fae20943`

## Isolated PostgreSQL 16 result

- CI run: [48570078857](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48570078857)
- Result: **24 assertions passed; 0 failed.**
- Disposable PostgreSQL database and all synthetic NOLOGIN roles were dropped after the run.
- The live service and Supabase production were not contacted.

## Verified in the synthetic fixture

1. The original selector ACLs and owners remain unchanged.
2. Both selector security modes are preserved, including a mixed SECURITY DEFINER / SECURITY INVOKER baseline.
3. The assignment helper is SECURITY DEFINER, has no PUBLIC EXECUTE, and is callable only by the selector owner and explicit INVOKER grantees that need it.
4. The INVOKER caller does not receive direct SELECT on the new assignment table.
5. A PUBLIC-callable INVOKER selector causes the migration to abort before creating candidate objects; the prior function owner, ACL and security mode remain unchanged.
6. The existing runtime role can still invoke the SECURITY DEFINER selector without direct table SELECT.
7. The explicit INVOKER grantee can still invoke its selector through the private helper.
8. Migration alone does not reactivate America; a technical note does not cut an explicit assignment; a later pause overrides the active event without fallback.
9. Synthetic rollback restores the exact selector definitions, owners, ACLs and SECURITY modes, and removes all candidate assignment objects.

## Snapshot privacy and role coverage

The read-only snapshot now limits function source output to the two selectors and `c360_radar_claim_gate_v1`, and includes the schema/function owner roles plus their memberships. If the migration executor differs from the runtime role, capture a second snapshot under that executor in a separate read-only session.

## Remaining production blockers

- No sanitized schema-only export of the live `sjm_ops` service schema is present.
- No read-only snapshot of the live selector owners, SECURITY modes, ACLs, default privileges and effective runtime role is present.
- The live service was intentionally not contacted; real-service compatibility and full live rollback remain unverified.

**Decision:** keep the candidate isolated and do not deploy or activate America until the live read-only snapshot is reviewed. No change was made to `main`, `q.priority`, production roles, schedules, Supabase production or global checkpoints.
