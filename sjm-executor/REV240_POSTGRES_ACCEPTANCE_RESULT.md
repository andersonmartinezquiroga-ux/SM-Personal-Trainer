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


## Follow-on hardening completed — 2026-12-10

The actual Motion writer branch received a further replay/access review, with Chat 10 adding tests to that existing suite (not duplicating the writer):
- Full stored-field comparison on idempotent replay.
- Rejection of replay with changed attempt timestamp or HTTP status even when the prior payload digest is reused.
- Append-only evidence UPDATE/DELETE rejection.
- anon/authenticated denied function execution and evidence-table read/write; service_role can execute the function but has no direct evidence-table privileges.

Verified on writer branch commit b6227d361f30861a2aa7416abb779dc43329e34a:
- 15 offline adapter/API tests passed.
- 14 PostgreSQL 16 tests passed.
- Python compile step passed.
- CI: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48568286630

The writer's production compatibility is still not established. The deployed Render source tree does not contain the operational sjm_ops schema, and no live Supabase inspection was performed. Before any deployment, a read-only schema/privilege snapshot of the three relevant sjm_ops tables, constraints/indexes/RLS/owners, and a boolean Vault-secret presence check are required. Do not expose secrets or applicant PII. The already-receipted Motion case has no reserved claim and must remain rejected by the writer; do not create a duplicate submission.


## Follow-on writer hardening — 2026-12-10

Continued review of the actual Motion writer on the separate workshop branch found that the summary receipt row, unlike the evidence row, was not immutable. The proposed migration now blocks UPDATE/DELETE for site_confirmation summary rows while preserving the existing verified_employer_email lifecycle. Exact summary identity is checked on first-write readback and on replay.

Latest passing CI:
- Writer test commit: 245ee7d07aed901083fb7526f3853e9a0a73e327
- 17 PostgreSQL 16 tests passed.
- 15 offline adapter/API tests passed.
- Python compile passed.
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48575276363

A separate read-only compatibility preflight is prepared on branch radar-official-receipt-pg-cc6220bf:
sjm-executor/sql/official_receipt_writer_compatibility_preflight.sql
It reports schema objects, columns/types, indexes, constraints, RLS, grants and Vault-secret presence as a boolean only. It has not been run against production.

The branch is still an isolated proposal. No live Supabase, portal, real submission, deployment, permission, main branch or active schema was touched. No new global checkpoint was created.


## Read-only compatibility preflight completed in disposable CI — 2026-12-10

Prepared and CI-validated a read-only SQL preflight on the workshop branch. It reports relation owners/RLS, required columns and types, indexes, constraints, policies, ACLs and a boolean-only expected Vault secret presence notice. It does not read applicant rows or print secret values. The preflight test confirmed the fixture row counts remain unchanged.

Latest CI:
- Commit: 3b71157ce089413e2b022f2dae33ce94e5f94c19
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48576018233
- Result: 15 offline adapter/API tests, 17 PostgreSQL 16 tests, read-only preflight test and compilation all passed.

This was executed only against disposable CI PostgreSQL. No production Supabase inspection was performed, so production compatibility and actual Vault-secret presence remain unknown. The next production compatibility step still requires separate authorization for a read-only metadata snapshot.


## RLS-aware read-only compatibility bank — 2026-12-10

Further strengthened the compatibility preflight on the isolated writer branch. It now reports required roles and the SECURITY DEFINER owner's effective schema/table/Vault capabilities; includes append-only trigger metadata; and performs aggregate-only duplicate-index checks. A role subject to RLS reports duplicate preconditions as UNKNOWN rather than falsely reporting zero. The same SQL was then executed as the disposable CI superuser in a READ ONLY transaction, where the synthetic fixture returned zero duplicate groups.

Acceptance asserts 38 column/type pairs, five unique valid indexes, three validated evidence constraints, RLS on all three receipt/claim tables, two enabled append-only triggers, empty search_path, SECURITY DEFINER, RPC owner capabilities, service_role-only RPC execution, no DML or CREATE for the restricted reader, and unchanged row counts.

The test also corrected a PostgreSQL timestamptz string-formatting false negative by comparing parsed instants rather than equivalent timestamp strings.

Passing CI:
- Commit: 9be2f4ce1b5f1574eb8aa50b17fbfd629c768021
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48594159445
- 15 offline adapter/API tests, 17 PostgreSQL 16 tests, one read-only preflight test, and Python compile all passed.

Production remains deliberately uninspected. The preflight has not been run against active Supabase, so actual production columns, duplicate counts, role ownership, RLS and Vault-secret presence are still unknown. No production DB, portal, submission, deployment, permissions or main branch was touched.


## Migration replay and exact index shape — 2026-12-10

Added a PostgreSQL regression that reruns the proposed migration when a synthetic legacy verified_employer_email receipt already exists. The migration reapply preserved the original Gmail message ID, reference and timestamp, and the email receipt remained updateable. The compatibility test also verifies each unique index's key columns and the site-reference partial predicate, not just index names.

Passing run:
- Commit: bb34a1047e8debd0f2f28b337a881491f7e93a8e
- CI: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48594570412
- 15 offline adapter/API tests, 18 PostgreSQL 16 tests, one restricted/read-only preflight test, and Python compile all passed.

This remains a rehearsal on disposable PostgreSQL. Production Supabase schema and data have not been inspected. No production DB, portal, submission, deployment, permissions or main branch was touched.


## Fail-closed migration guard — 2026-12-10

The migration itself now validates the exact postconditions before defining the writer RPC. It refuses to proceed if an IF NOT EXISTS operation encounters a same-named but incorrectly keyed index, if the site-reference index is not partial with the expected predicate, if the evidence table has missing/wrong-type/not-null columns, if required evidence constraints are absent/unvalidated, or if evidence RLS is not enabled.

A regression test replaces the site-reference index with a same-named but wrong unique index and confirms the migration stops with receipt_writer_incompatible_site_reference_index. It then repairs the synthetic fixture and reruns the migration successfully. Legacy verified-employer-email reapply test also remains green.

Latest CI:
- Commit: 5d78a71d09e0c8f6c65c9538cc38ecd6365ef177
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48595211159
- 15 offline adapter/API tests, 19 PostgreSQL 16 tests, one read-only preflight test and Python compile all passed.

Still only a disposable PostgreSQL rehearsal. Production Supabase schema/data have not been inspected; no production DB, portal, submission, deployment, permissions or main branch was touched.


## Rebased integration with current executor guard — 2026-12-10

Git comparison showed the first writer branch was based on deployed commit cc6220bf, while sjm-executor-render had three later commits adding fresh final authorization, durable claim reservation and claim-ID recording before the only click. Those protections were preserved by creating a new isolated branch from current sjm-executor-render head f9f056320c836c94dc425957d516e47bfae538a5:

radar-official-receipt-pg-current-base

Ported the receipt writer and API/Edge Function integration there. Merged submit_ypai.py so the newer guard still runs readiness -> durable claim -> record claim -> one click, and verified receipt capture occurs only with one POST, one response, a 2xx status and exact visible confirmation. The receipt payload remains internal and is consumed by api_v2; no retry or client-supplied evidence is allowed. CI also runs test_submit_ypai.py so the current claim guard remains covered.

Latest current-base CI:
- Commit: 0e8de67d57d97f4aed6b9226ebaefac82818fb32
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48596251175
- 29 offline adapter/API/submit-guard tests passed.
- 19 PostgreSQL 16 tests passed.
- 1 restricted/read-only preflight test passed.
- Python compile passed.
- GitHub compare confirms the branch is 0 commits behind sjm-executor-render; merge base is f9f056320c836c94dc425957d516e47bfae538a5.

Still isolated. No PR, merge, live Supabase inspection, production migration, deployment, portal action, application submission, permissions or main branch changes.


## Summary-table and CHECK-constraint compatibility — 2026-12-10
The read-only preflight and migration guard now verify the legacy summary-table assumptions required by site receipts:
- gmail_message_id is nullable.
- recorded_at has a database default.
- Existing claim-state CHECK constraints allow reserved and receipt_verified.
- Existing receipt_origin CHECK constraints allow site_confirmation.

New PostgreSQL regression cases deliberately break each assumption and prove the migration rejects it; after restoring the disposable fixture, the migration applies cleanly.

Passing current-base CI:
- Commit: c83ab1755226467bf65b77cc3b7948356c363e11
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48611549854
- 29 offline adapter/API/submit-guard tests, 20 PostgreSQL 16 tests, one read-only preflight test, and Python compilation all passed.

No production Supabase inspection or change occurred. These checks remain on an isolated branch and disposable PostgreSQL.


## Supabase gateway-auth configuration — 2026-12-10
Added a function-scoped supabase/config.toml entry that disables gateway JWT verification only for sjm_c360_official_receipt_writer_v1. The function itself requires the existing SJM SUBMISSION_TOKEN, forwards it to the private SECURITY DEFINER RPC, and rejects non-POST, malformed bearer, oversized body, and redirect outcomes. Static CI checks confirm the setting is scoped to this function and no other function loses gateway JWT verification.

Passing CI on the current-base isolated branch:
- Commit: 39bb03f0496ad0a7d4bcd8b25ad03246ee96e384
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48611972979
- 31 offline adapter/API/submit-guard/bridge-config tests, 20 PostgreSQL 16 tests, one read-only compatibility preflight test, and Python compile all passed.

No Supabase deployment or production configuration change occurred.


## Metadata-only preflight principal — 2026-12-10
Hardened the compatibility preflight role: sjm_preflight_reader receives schema USAGE only, no SELECT on cases, claims, receipt summaries, evidence or Vault. It can inspect catalog metadata but cannot read applicant records, receipt references or the executor token. As expected, its Vault presence and duplicate checks are UNKNOWN. A separate disposable CI superuser pass runs the same script in a READ ONLY transaction and verifies aggregate duplicate counts and secret presence as a boolean only. Tests assert the reader has no SELECT on all five tables.

Passing CI:
- Commit: 80c54ada6b6e2f095b6e5d999a48ffa54c191ee0
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48612449710
- 31 offline tests, 20 PostgreSQL 16 tests, one metadata-only read-only preflight test, and Python compilation passed.

No production credentials or applicant data were read; only synthetic CI fixtures were used.


## Default-off route acceptance — 2026-12-10
Added a regression proving the Motion live route remains disabled by default. Even with a valid executor token and exact approved case, absence of C360_MOTION_LIVE_ROUTE_ENABLED returns 403 before calling the browser adapter.

Passing current-base CI:
- Commit: 0cf861f8d8793a1406da3db5c5fc426623a3ffe4
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48612903806
- 32 offline tests, 20 PostgreSQL 16 tests, one metadata-only read-only preflight test, and Python compilation all passed.

No PR, merge, production DB, deployment, or portal submission occurred.


## Evidence timestamps and reservation ordering — 2026-12-10
Added fail-closed checks for three timestamp invariants: summary.received_at registration default and NOT NULL; evidence.recorded_at default and NOT NULL; claims.claimed_at NOT NULL. The writer omits the two recorded_at values and relies on DB defaults. A NULL claimed_at would undermine the reservation-before-attempt comparison. New disposable PostgreSQL regressions remove these constraints/defaults and prove migration rejection.

Passing current-base CI:
- Commit: 6ef5bd9bb3dc8d0226a5dd7da4a877be0a709a1f
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48613871206
- 32 offline tests, 20 PostgreSQL 16 tests, one metadata-only read-only preflight test, and Python compilation all passed.

No production DB inspection, schema change, deployment, or submission occurred.


## Payload digest verification and resilient preflight — 2026-12-10
The PostgreSQL writer recomputes payload_sha256 from the 19 canonical fields using sorted keys, compact UTF-8 JSON and SHA-256. Altered payload with a stale digest is rejected before writes. A separate replay regression recomputes a valid digest after altering an existing receipt field and proves the stored receipt cannot be overwritten. Offline tests assert the visible-text evidence hash and canonical payload hash. Raw receipt text remains transient.

The compatibility preflight now uses to_regclass and returns explicit UNKNOWN/MISSING results for absent relations; it skips aggregate duplicate checks when required relations or SELECT privileges are missing. A disposable PostgreSQL test renames the claim table, runs the preflight successfully, checks the missing-relation notice, then restores the fixture.

Passing CI:
- Commit: adb116d794ce9a017b48c7b2080e6b1542bcb398
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48623552617
- 33 offline tests, 21 PostgreSQL 16 tests, one metadata-only read-only preflight test, and Python compilation passed.

Digest verification is a consistency check, not independent proof of portal authenticity; the in-process adapter and executor token remain the trust boundary. No production schema, credential, deployment, or application submission changed.
