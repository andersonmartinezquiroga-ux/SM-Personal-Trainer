# KAIRÓS — per-owner alert read state

**Date:** 2026-12-10  
**Status:** isolated candidate and PostgreSQL 17 rehearsal; not deployed.  
**Branch:** control360/america-relay-assignment-isolated-20261210

## Defect confirmed

The live RPC public.sjm_kairos_ui_alert_v1(text) writes alert_state='owner_seen' to the shared row in sjm_ops.c360_news_reviewed_message_v1. It also calculates visto as true when that shared state is owner_seen, even though sjm_ops.kairos_ui_seen_v1 already stores a per-owner receipt keyed by (titular, evento).

Consequently, if a second authorized owner is introduced, one owner's acknowledgement can make the shared alert appear read to the other owner.

## Candidate correction

Candidate: sjm-control360/sql/candidates/20261210_kairos_per_owner_alert_state.sql  
Rollback: sjm-control360/sql/rollback/20261210_kairos_per_owner_alert_state_rollback.sql

The candidate changes only the existing RPC:

- Shared message classification and workflow state remain shared and unchanged.
- A read receipt is written only to kairos_ui_seen_v1 for the current auth.uid().
- The returned visto flag is computed only from the pair (auth.uid(), gmail_id).
- Legacy rows with alert_state='owner_seen' remain eligible for compatibility, but that global value is no longer treated as a read receipt for any owner.
- An expired event may be reopened only by a user who already has that event in their own receipt table. Another owner cannot borrow that receipt to bypass expiry.
- The existing private-table RLS, owner, function ACL, SECURITY DEFINER mode, and locked search path are preserved.
- No new table, grant, policy, trigger, role, checkpoint, or production data mutation is introduced.

The migration has fail-closed preflight and postflight guards. It requires the exact reviewed live function signature/body, postgres ownership, authenticated-only RPC execution, private owner-only table ACLs, RLS with no policies, and the (titular, evento) primary key.

The rollback restores the captured original RPC and preserves every row in the per-owner receipt table. Because it intentionally reintroduces the previous global owner_seen behavior, it refuses to run unless the authorized KAIRÓS allowlist contains exactly one owner. If a second owner is enabled, disable that access through a separate approved process before considering rollback.

## Isolated acceptance tests

Test: sjm-control360/tests/kairos_per_owner_alert_state_postgres.py  
Workflow: .github/workflows/kairos-per-owner-alert-state.yml  
Database engine: disposable PostgreSQL 17.

Required assertions:

1. Two authorized owners initially see the same active shared alert as unread.
2. Owner A acknowledging it changes only A's visto flag.
3. Owner B can independently acknowledge the same alert.
4. Repeated acknowledgement is idempotent.
5. A legacy global owner_seen row is not inherited as another owner's receipt.
6. The same owner may reopen their own previously acknowledged expired event; another owner cannot.
7. Two owners acknowledging the same event concurrently both retain their own receipt.
8. Unallowlisted and stale-session callers are rejected.
9. Shared workflow state remains unchanged.
10. Direct table grants remain closed and RLS remains enabled.
11. Function owner, ACL, SECURITY DEFINER mode and locked search path remain unchanged.
12. Rollback refuses to run with multiple allowlisted owners; with one owner it restores the captured function and preserves receipt rows.

## Live read-only baseline captured before candidate work

- 20 reviewed-message rows in total.
- 2 priority rows, 1 active priority row.
- 1 legacy owner_seen row; it is not expired.
- 1 per-owner receipt row, 1 distinct owner and 1 distinct event.
- No orphan receipt rows.
- No legacy owner_seen row lacking a per-owner receipt.

This baseline is aggregate-only; no message IDs, email contents, addresses, or account identifiers are copied into this report.

## Latest isolated CI evidence

GitHub Actions run: [48631809441](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48631809441)  
Result: **22/22 assertions passed, 0 failed**, on disposable PostgreSQL 17.  
Artifact: kairos-per-owner-alert-state (ID 16448876841).  
Candidate SHA-256: 734b58c328e1fbb6236b95d5e5b85df1db73dac6fa42d8dcbd83bb7aa292b1bf  
Rollback SHA-256: 543382a74fe5d600411cc40522aec729ec9ef993f2b8f10145c62fc5a66f4718

The CI run exercised both the migration and the exact rollback file. It confirmed that the rollback is blocked while two owners are allowlisted, then succeeds after the synthetic fixture is returned to one authorized owner. All receipt rows remain intact. The disposable database was dropped and the report records production_changed=false.

## Final live read-only recheck — 2026-12-10 19:44 UTC

- PostgreSQL 17.11; transaction read-only; current/session role postgres.
- The live RPC remains the original function: SECURITY DEFINER, postgres owner, locked empty search_path, and the original authenticated-only ACL.
- The live function still contains the old shared alert_state update. This confirms the candidate was not applied to production.
- One allowlist row, one enabled device owner, one existing per-owner receipt row, and one global owner_seen message remain.
- No live rows, function definitions, permissions, RLS policies, or schedules were changed.

## Multi-user boundary

The separate [KAIRÓS / CONTROL 360 capability model](KAIROS_CONTROL360_CAPABILITY_MODEL_2026-12-10.md) passed 43/43 synthetic PostgreSQL 17 assertions. This is a design prototype only; it does not replace the need to update each production RPC and verify its exact capability before adding another owner. The live allowlist and enabled device owner counts remain one each.

## Deployment boundary

No SQL was applied to the live Supabase project. No JWT was impersonated against production, no RPC was invoked with a live owner session, no alert was acknowledged, and no production data or permissions were changed.

A successful isolated PostgreSQL test is not production approval. Before deployment, review the candidate diff and CI artifact, capture a fresh read-only live baseline, and obtain separate explicit authorization for the one-function migration. The tested rollback restores the captured original function definition only after the allowlist is reduced to one owner; it preserves the existing per-owner receipt table and its history.
