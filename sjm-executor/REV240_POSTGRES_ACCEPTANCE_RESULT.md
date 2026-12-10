# REV240 — PostgreSQL acceptance-bank result (Chat 10)

## Status

**PASS — bank contract only.** This run does not call, implement, or certify the workshop's official receipt writer.

The repository contains the Python receipt-writer contract (sjm-executor/official_receipt_writer_contract.py), but no callable PostgreSQL function or deployed database writer was present on the isolated branch when this acceptance bank was prepared. The contract's transport remains unavailable unless a caller injects one. The tests below therefore exercise only the minimal equivalent PostgreSQL bank schema with direct, test-only SQL probes.

## Reproduction

    PG_ACCEPTANCE_DSN='postgresql://postgres:postgres@127.0.0.1:5432/sjm_acceptance' \
      python sjm-executor/test_postgres_receipt_acceptance.py

The GitHub Actions workflow starts a disposable PostgreSQL 16 service, installs pinned psycopg[binary]==3.2.6, runs the command, and removes the service when the job ends. It uses no Supabase project, production database, portal, secrets, owner data, external requests, or real submissions.

## First execution

- Workflow: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48554519660
- Run: 48554519660 (run number 1)
- Commit: 7d4be8b87175444a0ac96f6d2532e32df69b2d37
- Base contract commit: 6283cbd49407c80f1402def99062d43a395067a1
- PostgreSQL: 16.16
- Python: 3.12.16
- Result: Ran 6 tests in 0.616s — OK
- Job conclusion: success

## Assertions exercised

1. Pinned Speech fixture SHA-256 and offline/no-submit markers.
2. Two concurrent SQL attempts for the same reservation: one transaction commits; the competing duplicate is rejected by PostgreSQL uniqueness. Final count remains one reservation, one receipt, one audit.
3. Injected audit-trigger failure after receipt insertion rolls the whole transaction back; receipt and audit counts remain zero and reservation remains reserved.
4. A physically new PostgreSQL connection reads the exact committed case, URL, UUID, reference, receipt digest, audit and receipt_verified state.
5. A UUID from the second synthetic expediente cannot be paired with the Speech case.
6. A reference owned by the second synthetic expediente cannot be paired with the Speech reservation.

The second expediente and its reference are synthetic fixtures. fixture_reference_owners is a test-only ownership map used to express and verify cross-expediente rejection; it is not claimed to be a production table or a migration proposal.

## Scope boundary

This is a reproducible acceptance test of the bank schema and PostgreSQL transaction constraints. It is NOT a test of sjm_c360_official_receipt_writer_v1, a real receipt, a real consent/authorization, or a production integration. The test probes are inline acceptance-test SQL, not a reusable writer module. No main branch, production schema, permission, deployment, portal, or global continuity checkpoint was changed.


## Correction and integration status — 2026-12-10

Important scope clarification: the base Python contract at 6283cbd defines the Motion and Gesture Performer case, URL and role. The initial six-test bank above used the separate synthetic fixture SJM-REV240-YPAI-SPEECH-001. Those six tests proved generic PostgreSQL bank constraints only; they did not invoke the official writer and must not be described as direct validation of the Motion contract.

The workshop's actual isolated Motion writer was subsequently found on branch radar-official-receipt-pg-cc6220bf. It contains the sealed Playwright adapter, the existing PostgreSQL RPC migration, and the private Edge Function bridge. Chat 10 extended that existing writer's PostgreSQL test suite rather than creating another writer.

- Writer branch verification commit: 464316338e5436c22fb58ea7a1813b3dda152ab3
- PostgreSQL workflow: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48562653961
- Result: 11 PostgreSQL tests passed, including concurrent attempts, rollback on injected audit/evidence failure, exact readback from a new connection, cross-expediente UUID rejection, and cross-expediente site-reference rejection.
- The first extended run exposed that the writer accepted a site reference already stored for another case. The isolated migration was amended with a partial unique index on non-null site-confirmation references and an explicit cross-case rejection. The next run passed.
- The successful test still uses synthetic fixtures and an ephemeral PostgreSQL 16 database. It does not prove that the migration or Edge Function is deployed, nor that production has been changed.

The original six-test Speech bank remains a separate schema-only contract harness. For the Motion writer acceptance decision, use the successful PostgreSQL workflow above and the workshop branch's updated migration/test files. No deployment, production database mutation, main change, portal action, or submission was performed.
