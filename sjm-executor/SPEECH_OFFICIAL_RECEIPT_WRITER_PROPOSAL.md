# REV240 — Speech durable official receipt writer proposal

**Status: isolated code proposal + disposable PostgreSQL tests only. Not deployed and not applied.**

## Verified production boundary (read-only inspection)

The active Supabase project was inspected using metadata/catalog queries and Edge Function source retrieval only. No applicant rows, secrets, Gmail messages, or portal pages were read.

- An active Edge Function `sjm_c360_official_receipt_writer_v1` exists. It authenticates the existing executor bearer token and calls `public.sjm_c360_official_receipt_writer_v1(text,jsonb)`.
- The existing public writer is `SECURITY DEFINER`, has an empty `search_path`, and grants EXECUTE to `service_role` only. Its SQL hardcodes the Motion and Gesture Performer case, URL, role and confirmation text.
- The existing `sjm_ops.official_application_receipt_evidence_v1` table has Motion-specific checks for role, page URL and confirmation. It is not a valid Speech evidence table and is deliberately not modified or reused by this proposal.
- The shared `sjm_ops.official_application_receipts_v1` summary table accepts exact YPAI job-opening URLs and the `site_confirmation` origin. The shared claims table supports a Speech case reservation. The inspected shared unique indexes bind claim UUID/case/URL, receipt case/URL and globally unique site-issued employer references.
- The shared claims, receipt summary and Motion evidence tables have RLS enabled and no policies. The existing site-confirmation summary trigger is append-only.
- The Speech readiness and claim cores already exist in `sjm_ops`, but their EXECUTE ACL is `postgres` only. No active Speech readiness, claim or receipt Edge Function was present. Chat 9's Speech read-only bridge remains a proposal, not an applied function.

## Design decision

Do not broaden or replace the Motion writer. Add a separate Speech-only route:

- PostgreSQL function: `public.sjm_c360_speech_official_receipt_writer_v1(text,jsonb)`
- Edge Function: `sjm_c360_speech_official_receipt_writer_v1`
- Dedicated immutable evidence table: `sjm_ops.official_application_speech_receipt_evidence_v1`
- Existing shared summary table: `sjm_ops.official_application_receipts_v1`
- Existing exact reservation table: `sjm_ops.application_submission_claims_v1`

The dedicated Speech evidence table is necessary because the existing Motion evidence table has hardcoded Motion-only constraints. The shared summary table remains the single official receipt index; the new evidence row references the exact summary row and exact reserved claim by UUID + case key + URL.

## Writer contract and safety

The Python adapter mints a sealed payload only when it sees all of the following in the same in-process browser attempt:

- Exact Speech case, role and opening URL.
- One POST to the exact YPAI application endpoint and a 2xx response bound to that same request.
- Exact visible “Application received” marker and Speech role confirmation.
- Exactly one explicit employer reference in the visible receipt.
- Attempt and receipt timestamps in the correct order.

Only the employer reference, exact identifiers, timestamps, one-POST evidence, confirmation metadata and SHA-256 digests are sent. Raw receipt body and applicant name/email/phone are not sent or stored.

The SQL writer:
- validates the existing Vault-backed executor token;
- accepts exactly the 20-field Speech payload;
- recomputes the payload digest;
- checks the exact pre-existing reserved claim and exact case/URL;
- rejects a reference belonging to another site receipt;
- inserts the summary row and dedicated evidence/audit row in one transaction;
- changes the existing claim state from `reserved` to `receipt_verified`;
- reads back every field before returning success;
- supports only exact idempotent replay and rejects changed replay;
- never creates a claim, calls the Speech claim core, clicks the portal, or submits an application.

The new evidence table has RLS enabled, no direct grants to `service_role`, `anon` or `authenticated`, and an append-only trigger. Only the SECURITY DEFINER RPC is executable by `service_role`. The Edge Function checks the existing executor bearer token through the RPC and makes one call with no redirect or retry.

The response explicitly leaves `production_followup_allowed=false`. A stored receipt is not proof of authenticated employer email identity.

## Files in this branch

- `sjm-executor/sql/speech_official_receipt_writer_v1.sql.proposal` — SQL proposal only.
- `sjm-executor/speech_official_receipt_store.py` — sealed capture contract and one-shot transport.
- `sjm-executor/test_speech_official_receipt_store.py` — offline adapter tests.
- `sjm-executor/test_speech_official_receipt_writer_postgres.py` — ephemeral PostgreSQL acceptance suite.
- `supabase/functions/sjm_c360_speech_official_receipt_writer_v1/index.ts` — private Edge Function source proposal.
- `supabase/config.toml` — function-scoped JWT bypass only; no global bypass.
- `.github/workflows/rev240-speech-official-receipt-postgres.yml` — CI for disposable PostgreSQL 16 and offline tests.

## Deliberate blockers before any production activation

1. The Speech claim core has no deployed server bridge. This writer requires an exact already-reserved Speech claim and cannot create one.
2. A separate, reviewed Speech readiness bridge and claim bridge are still required before any application attempt. The claim bridge must call only the exact Speech claim core and preserve its owner-review, exact-form, zero-cost, pause, duplicate and two-consent checks.
3. The last Chat 9 read-only readiness snapshot reported no owner review, final-form preflight or fresh consent approvals. That snapshot was not refreshed by this writer task.
4. The Gmail connector does not supply message-bound authenticated sender identity. Chat 8 must continue to fail closed for production follow-up until a separately trusted identity adapter exists.
5. The SQL proposal has not been compared against a fresh production schema/ACL snapshot for this Speech-specific table and function, and has not been security-reviewed for application.

## Scope boundary

This branch is isolated from `main` and from the active Supabase project. CI uses a disposable PostgreSQL 16 service with synthetic data. No production migration, Edge Function deployment, Render deployment, permission change, claim reservation, portal request, Gmail read, application submission or PR merge was performed.

The existing Motion writer and Motion-only evidence table are unchanged. Do not apply this proposal until a separate operator performs a fresh metadata-only compatibility review and receives explicit authorization for the database and Edge Function changes.


## CI acceptance evidence — 2026-12-10

Latest isolated workflow:
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48675730864
- Writer branch commit: `3cf0f0dd6f7ea994883aa09c7389acff89dabbb3`
- Chat 8 readback validator pinned at: `e557c76df4a9bf29ea24a2903daaf0453834e7d9`
- PostgreSQL: disposable PostgreSQL 16
- 14 offline adapter/bridge tests passed.
- 15 PostgreSQL transaction, duplicate, rollback, readback and ACL tests passed.
- The writer-to-Chat-8 step passed 17 tests: the 15 PostgreSQL regressions were rerun in that command together with 2 real PostgreSQL writer-response → Chat 8 validator boundary tests.
- Python compilation passed.

The cross-boundary tests call the actual proposal RPC in ephemeral PostgreSQL, take its persisted readback response, and pass that exact response into Chat 8's production Speech readback validator. The validator accepts the exact record but keeps `production_followup_allowed=false` because Gmail sender identity is not authenticated by the current connector.

The two earlier CI failures were test-only defects: a UUID object was compared with its text representation, and an all-numeric UUID fixture could not test uppercase canonicalization. Both assertions/fixtures were corrected; the latest run is green.

## Remaining implementation boundary

The sealed capture/store module and Edge Function source are not yet wired into the current production executor route. The current Motion executor remains unchanged. The SQL file is still a proposal and the Edge Function source is still undeployed. No live reservation, application attempt or receipt write is possible through this branch alone.


## Reservation-only Speech claim bridge proposal

A second, separate proposal now covers the upstream reservation boundary:
- SQL: `sjm-executor/sql/speech_claim_bridge_v1.sql.proposal`
- Edge Function: `supabase/functions/sjm_c360_speech_claim_bridge_v1/index.ts`
- RPC: `public.sjm_c360_speech_claim_bridge_v1(text,text)`

The bridge calls only the existing `sjm_ops.radar_ypai_speech_claim_core_v1(text)`. Read-only inspection confirmed that core is VOLATILE, SECURITY INVOKER, postgres-only, takes only the opaque identity digest, takes an advisory transaction lock, calls the exact Speech readiness core, and inserts only the exact Speech reservation if the readiness core returns `safe_to_submit=true`. Its success reason explicitly remains `reservation_only_live_form_review_required`; it sets `external_submission=false`.

The proposed wrapper validates the existing Vault-backed executor token and digest format, pins the exact Speech case/URL, returns only a minimal reservation result, and keeps `submit_allowed=false`. The core call and success-shape checks are inside a PostgreSQL subtransaction: an impossible case/URL/UUID or core exception rolls back any inserted reservation before returning a closed error. The service-role bridge has no direct table privileges and does not grant access to the underlying claim core. The Edge Function accepts only an opaque identity digest and performs one RPC call with no retry.

The bridge is **not** a submission endpoint. It does not call the receipt writer, open a browser, click a button, contact YPAI or authorize the final form submission. A successful reservation still requires a separate live-form review.

## Current aggregate case snapshot

A fresh aggregate-only query against the active Supabase project returned:
- exact Speech case row: 1;
- exact Speech claim/reservation rows: 0;
- exact Speech receipt summary rows: 0;
- dedicated Speech evidence table present: false.

Only counts and table presence were queried; no applicant rows, identity digest, consent content or secrets were read. No claim was created. The last Chat 9 readiness snapshot still showed no fresh owner-review, final-form preflight or consent approvals; it was not refreshed in this task.

The claim bridge and receipt writer SQL/Edge Function sources remain branch-only proposals. No production function, grant, table, Edge Function, claim, receipt, portal action or deployment was created.


## Full reservation → receipt → Chat 8 chain — CI PASS

Latest workflow: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48677612222

- Tested branch commit: `57c273581f50525be604db5af389cc6beef583a9`
- Chat 8 readback validator pinned at `e557c76df4a9bf29ea24a2903daaf0453834e7d9`
- Offline sealed-adapter/bridge tests: 15 passed.
- Durable writer PostgreSQL 16 tests: 15 passed.
- Reservation-only claim bridge PostgreSQL 16 tests: 6 passed.
- Full synthetic reservation → durable receipt writer → Chat 8 chain: 2 passed.
- Writer → Chat 8 readback regression: 17 passed (15 writer regressions rerun + 2 boundary tests).
- Python compilation passed.
- Deno type-check passed for both Speech Edge Function bridges.

The full-chain test uses the existing claim-core contract as a synthetic PostgreSQL fixture, creates one exact reservation, writes one synthetic receipt, validates the writer's persisted readback through Chat 8, and verifies the final claim state is `receipt_verified`. The readiness-failure path creates no reservation, receipt or evidence. No browser, YPAI portal, Gmail, production database, applicant data or real identity is used.

The 17-test boundary step also confirms that a changed employer reference is rejected by Chat 8. Both Chat 8 validators keep `production_followup_allowed=false`.

All source remains isolated. The test does not apply either SQL proposal, deploy either Edge Function, call the production claim core, or create a live claim.


## Final read-only production check — 2026-12-11

A second aggregate-only query after the isolated CI work returned:
- exact Speech case rows: 1;
- exact Speech claim rows: 0;
- exact Speech receipt rows: 0;
- dedicated Speech evidence table present: false;
- active public Speech claim/writer bridge routines: 0.

This confirms that the passing CI chain is only a branch/ephemeral-PostgreSQL result. No production claim, receipt, evidence table or Speech bridge was created.
