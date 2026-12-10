# Official YPAI receipt writer — isolated integration

## Base and scope

- Primary isolated integration branch: radar-official-receipt-pg-current-base
- Base / merge-base: current sjm-executor-render branch head f9f056320c836c94dc425957d516e47bfae538a5
- Historical trial branch: radar-official-receipt-pg-cc6220bf, based on the older deployed SHA; not the integration target.
- Render service: sjm-playwright-executor; branch remains sjm-executor-render; auto-deploy remains off.
- The current-base branch preserves the later final-readiness, one-time durable-claim, and claim-ID-before-click commits.
- This branch does not change Render, main, the active Supabase database, schedules, permissions, or application submissions.

## Exact contract

Only the existing Motion role is in scope:

- case: \`radar:commercial:ingresos-ypai-motion-performer-co-20261124\`
- application URL: \`https://freelancer.ypai.ai/jobs/openings/motion-performer-co\`
- reserved claim: canonical UUID returned by the existing one-time claim bridge
- submit endpoint: \`https://freelancer.ypai.ai/api/jobs/apply\`
- receipt marker: \`Application received\`
- exact confirmation: \`Thank you for applying for Motion and Gesture Performer.\`

The adapter mints the payload only from the in-process Playwright response and the visible page after the one allowed POST. It requires HTTPS on the exact portal host and job path, exact POST endpoint/method, one 2xx POST, the exact role-specific confirmation, and exactly one visible employer-reference line. Missing/ambiguous reference, changed page identity, or any mismatch fails closed. Raw page text (which may contain personal data) is hashed in memory only and is never sent to the writer.

The API request schema does not accept receipt fields. The internal adapter payload is removed before the HTTP response. The private writer uses the existing \`SUBMISSION_TOKEN\` and the existing Vault secret \`sjm_ypai_submit_token_20261017\`; no new secret is introduced in this branch.

## Storage path

The proposed path is:

1. Render executor's in-process adapter builds a sealed, minimal receipt payload.
2. Executor calls the private Edge Function \`sjm_c360_official_receipt_writer_v1\` once.
3. Edge Function authenticates the existing executor token and calls the private Postgres RPC using the Supabase service-role key kept only in Edge Function secrets.
4. RPC locks the existing claim by \`claim_id + case_key + application_url\`, inserts the official receipt and append-only evidence row, transitions only that claim to \`receipt_verified\`, reads all rows back, and returns the exact fields.
5. Executor enables follow-up only after exact readback. A timeout or lost response is \`write_uncertain\`; neither the employer POST nor writer call is automatically retried.

The SQL migration and Edge Function source in this branch are proposals only. They have not been applied or deployed. Read-only inspection of the active project found this exact Motion case already has a verified employer-email receipt, is marked application_sent/awaiting_response, and currently has no submission-claim row. The writer therefore cannot create a second portal receipt for that already-receipted case; it requires an exact existing reserved claim and fails closed without one.

## Why the Chat 10 SQLite result is not PostgreSQL proof

The Chat 10 writer (commit \`6283cbd\`) and joint run \`48486522266\` prove the synthetic Speech fixture's SQLite transaction/restart behavior. They do not prove PostgreSQL compatibility. This branch ports the same transaction rules to a real PostgreSQL RPC and tests it against an ephemeral PostgreSQL 16 service in GitHub Actions.

No SQLite test is described as PostgreSQL evidence.

## To put this in service

After reviewing this branch and its successful PostgreSQL CI run, a separately authorized operator must:

1. Apply \`sjm-executor/sql/official_receipt_writer_v1.sql\` to the intended Supabase project. This is a database schema/function/execute-grant change and is deliberately NOT performed here.
2. Deploy \`supabase/functions/sjm_c360_official_receipt_writer_v1/index.ts\` with JWT verification disabled because it authenticates the existing non-JWT executor token itself:
   \`supabase functions deploy sjm_c360_official_receipt_writer_v1 --no-verify-jwt\`.
3. Confirm the existing Edge Function secrets \`SUPABASE_URL\`, \`SUPABASE_SERVICE_ROLE_KEY\`, and Vault secret \`sjm_ypai_submit_token_20261017\` are present. Do not copy or expose their values.
4. Only after separate approval, deploy the selected branch commit to Render with auto-deploy still off and verify the running SHA. This task does not do that.

Until the SQL migration and private Edge Function are live, the executor reports \`writer_unavailable\` and never marks the receipt as stored or ready for follow-up.


## Chat 10 acceptance extension — 2026-12-10

The isolated PostgreSQL suite was extended against the actual function defined in this migration (not a second writer):

- A fresh connection, opened after the writer call has closed its connection, re-reads the receipt, evidence/audit row, and claim state and compares exact identity, reference, timestamps, evidence digest and payload digest.
- A second synthetic expediente owns a different reserved claim UUID; attempting to bind that UUID to the Motion case is rejected as exact_reserved_claim_not_found.
- A second synthetic expediente owns a site-confirmation reference; attempting to reuse that reference for Motion is rejected as employer_reference_bound_to_another_case.
- Existing tests continue to cover two concurrent writer calls, one receipt/evidence row, idempotent replay, rollback after an injected evidence/audit failure, exact readback, changed-reference conflict, pre-existing employer-email receipt preservation, and the service-role-only execute boundary.

The reference-ownership assertion exposed a missing guard in the first test run: the writer accepted a site reference already stored for another case. The isolated migration now adds the partial unique index official_application_receipts_v1_site_reference_uq for non-null site-confirmation references and an explicit cross-case check with the stable rejection reason above. This is part of the proposed migration only; it has not been applied to the active database.

Verification:
- Commit: 464316338e5436c22fb58ea7a1813b3dda152ab3
- PostgreSQL workflow: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48562653961
- Result: 11 PostgreSQL writer tests passed; 15 offline adapter/API tests passed; executor modules compiled.
- The earlier run on test commit 6de14106a5f5711cc523e7e9fd49424adc8088f3 failed exactly the new cross-expediente reference assertion, before the migration guard was added. The successful run is against the later commit above.

No active Supabase project, Render service, production schema, secret, schedule, permission, main, or application submission was changed. The branch and SQL remain isolated proposals pending separate review and explicit authorization.


## Second hardening pass — exact replay and access boundary

After the first successful Motion-writer run, a second review found that the idempotent replay branch compared only a subset of the evidence columns. The SQL now requires the receipt role plus every stored evidence field to match the replay payload, including attempt/received timestamps, response URL/method/status, page identity, marker, confirmation text, both digests, and reference line. A replay with a changed timestamp or changed HTTP status while reusing the prior digest is rejected as existing_receipt_conflict.

The PostgreSQL acceptance suite now additionally verifies:
- replay rejection after changing the attempt timestamp while retaining the original digest;
- replay rejection after changing the HTTP status while retaining the original digest;
- append-only evidence rejects UPDATE and DELETE;
- neither anon nor authenticated can execute the writer or read/write the evidence table;
- service_role can execute the function but has no direct SELECT/INSERT/UPDATE/DELETE privileges on the evidence table.

Latest isolated verification:
- Commit: b6227d361f30861a2aa7416abb779dc43329e34a
- Workflow: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48568286630
- Result: 15 offline adapter/API tests passed; 14 PostgreSQL tests passed; executor compilation passed.

## Safe activation and rollback boundaries — prepared, not executed

The following is a release checklist only. It is not permission to run it.

1. Keep the Motion route disabled (C360_MOTION_LIVE_ROUTE_ENABLED unset or not equal to 1). The new writer does not authorize a submission.
2. Before any production schema change, run the preflight against the intended Supabase project with a metadata-only role and, separately, an authorized read-only role that can inspect duplicate preconditions. Resolve every missing/mismatched/UNKNOWN item. The secret check must remain presence-only; never print the secret.
3. Compare the exact production schema, constraints, indexes, RLS, function owner, owner privileges, and service_role EXECUTE grants with the preflight output. Do not apply the migration if any result is unknown or incompatible.
4. Confirm the exact case has no existing receipt and has a fresh, case-specific reservation and authorization. The Motion case documented above already has a verified employer-email receipt and no reservation; it must NOT be resubmitted or given a fabricated claim. A new eligible case would need its own reviewed case/URL/claim contract before this single-case writer could be reused.
5. Only after a separate explicit approval may an operator apply the SQL, deploy the function with the function-scoped JWT setting, deploy the reviewed executor commit, and verify the live SHA. Keep auto-deploy off and do not enable the route until all gates are independently proven.

Rollback / incident containment:
- First disable the Motion live route. Do not click again and do not automatically retry a portal POST or a writer call whose outcome is uncertain.
- Reconcile any uncertain attempt by the exact case key + application URL + reservation UUID using read-only evidence. Never infer success from a 2xx response alone.
- If code must be reverted, return Render to the last independently verified deployed SHA, not merely the branch head. Keep the receipt schema, evidence rows, and unique indexes until their ownership and data dependencies have been audited.
- Never delete a persisted site receipt or its append-only evidence as part of rollback. If any evidence row exists, retain the database writer/audit objects; disable the route instead.
- Remove the Edge Function only after the route is disabled and no request can be in flight. Do not drop database objects or indexes automatically; some indexes may have pre-existed the migration and the migration does not currently record their prior ownership.

No activation, rollback, production read, schema change, deployment, permission change, or application submission was performed in this task.


## Production compatibility remains unverified

The deployed Render base commit cc6220bfce7d92b5fca2b43ecc5076041add56b0 does not contain the operational sjm_ops schema definitions in this repository; its backend/schema.sql is only the unrelated application schema for students/workouts. Therefore this branch's synthetic PostgreSQL fixture proves the proposed writer's behavior against the explicitly declared minimum schema, but it does NOT establish compatibility with the live Supabase tables, constraints, indexes, ownership, or roles.

The active Motion expediente was previously found to have an existing verified employer-email receipt and no reserved submission-claim row. The writer must continue to reject that case with exact_reserved_claim_not_found; do not create a second portal receipt or fabricate a claim to make the writer pass.

Exact next evidence required before production approval: a read-only, non-secret schema/privilege snapshot of sjm_ops.cases, sjm_ops.application_submission_claims_v1, sjm_ops.official_application_receipts_v1, relevant indexes/foreign keys/RLS/owners, plus a boolean confirmation that the expected Vault secret exists. The snapshot must not include secret values or applicant PII. Compare that snapshot to the proposed migration and report every difference before any separately authorized apply/deploy. No such production query or change was performed in this task.


## Third hardening pass — immutable site receipt summary

The second review found that the append-only evidence table was protected, but the summary receipt row in official_application_receipts_v1 could still be updated or deleted after a site confirmation. The proposed migration now adds a conditional BEFORE UPDATE OR DELETE trigger: site_confirmation rows are immutable; verified_employer_email rows keep their pre-existing lifecycle. The writer's first-write readback and replay path also require exact summary case, URL, role, reference, received timestamp, and a NULL Gmail message id.

Acceptance results:
- A deliberate test-only trigger that corrupts the summary role causes the writer's transaction to roll back.
- UPDATE and DELETE of a site_confirmation summary row are rejected.
- Identical replay still reads the immutable summary and succeeds.
- A synthetic verified_employer_email summary remains updateable, proving the new trigger does not change that receipt origin's existing lifecycle.
- PostgreSQL 16: 17 tests passed.
- Offline adapter/API: 15 tests passed.
- Python compile: passed.
- CI: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48575276363
- Test commit: 245ee7d07aed901083fb7526f3853e9a0a73e327

A read-only compatibility preflight was added at sjm-executor/sql/official_receipt_writer_compatibility_preflight.sql. It reports required objects, column/type matches, indexes, constraints, RLS policies, schema/table/function ACLs and only a boolean presence check for the expected Vault token. It begins a READ ONLY transaction and never selects secret contents or applicant rows. It has not been run against production.

No live Supabase, portal, submissions, deployment, permissions, main branch or active schema were touched. The preflight is a prepared inspection artifact only.


## Read-only compatibility preflight — CI verified

The new preflight SQL was executed against the disposable PostgreSQL fixture, not production. It starts a READ ONLY transaction, inventories the required objects and column types, indexes, constraints, RLS policies, schema/table/function ACLs, and emits only a boolean Vault-secret-presence notice. A test confirms the preflight leaves the fixture's row counts unchanged.

- Preflight: sjm-executor/sql/official_receipt_writer_compatibility_preflight.sql
- Test: sjm-executor/test_official_receipt_preflight.py
- Workflow includes a dedicated preflight step after the PostgreSQL writer tests.
- Latest run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48576018233
- Commit tested: 3b71157ce089413e2b022f2dae33ce94e5f94c19
- Result: 15 offline adapter/API tests, 17 PostgreSQL 16 writer tests, preflight test, and compile step all passed.

This only validates the preflight's syntax and behavior against the disposable CI schema. It does not establish production schema compatibility or prove that the Vault secret exists in the active project.


## Deepened compatibility bank — 2026-12-10

The read-only preflight now has a stronger acceptance test and runs as two distinct principals on disposable PostgreSQL:

1. sjm_preflight_reader receives only schema USAGE and table SELECT. Its session default is transaction_read_only=on. It cannot execute the writer, create objects, or insert/update/delete evidence. Because RLS hides rows from this role, the duplicate-index check explicitly reports UNKNOWN rather than a misleading zero.
2. The disposable CI superuser runs the same script in a read-only transaction. Only this RLS-bypassing pass computes aggregate duplicate-group counts; the fixture reports zero for all three unique-index preconditions. No row values are returned.

The acceptance test now asserts:
- All 38 required columns have the expected PostgreSQL types.
- All five required indexes exist, are unique and valid; the site-reference index is partial.
- All three evidence constraints exist and are validated.
- RLS remains enabled on claims, receipt summaries and evidence.
- Both append-only triggers exist and are enabled.
- The RPC remains SECURITY DEFINER with an empty search_path.
- The RPC owner has the schema/table/Vault capabilities needed by the writer and bypasses RLS.
- Required roles exist; service_role has RPC EXECUTE while anon, authenticated and the preflight reader do not.
- The read-only preflight leaves all fixture row counts unchanged and emits only a boolean for Vault-secret presence.

The test also normalizes PostgreSQL timestamptz readback to datetime instants, avoiding a false failure caused by PostgreSQL trimming trailing fractional zeroes.

Latest passing CI:
- Commit: 9be2f4ce1b5f1574eb8aa50b17fbfd629c768021
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48594159445
- 15 offline adapter/API tests passed.
- 17 PostgreSQL 16 tests passed.
- 1 restricted/read-only compatibility preflight test passed.
- Python compilation passed.

Important boundary: this is a stronger acceptance bank against the disposable CI schema, not a production Supabase schema inspection. The real schema, real duplicate counts, production RPC owner and actual Vault-secret presence remain unverified. No production connection, migration, deployment, portal, submission, permission change or main-branch write was performed.


## Migration replay and exact index-shape acceptance — 2026-12-10

A further regression test now reruns the exact proposed migration over a disposable database that already contains a synthetic legacy verified_employer_email receipt. It proves the migration is repeatable, does not overwrite the legacy Gmail receipt or reference, and still permits the pre-existing email-receipt update lifecycle after reapplication.

The compatibility bank now verifies not only index names, but each unique index's key columns and the partial site-reference predicate. This catches a same-named but incorrectly defined index instead of accepting it as compatible.

Latest passing CI:
- Commit: bb34a1047e8debd0f2f28b337a881491f7e93a8e
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48594570412
- 15 offline adapter/API tests passed.
- 18 PostgreSQL 16 tests passed, including migration reapply with pre-existing legacy email receipt.
- 1 restricted/read-only compatibility preflight test passed.
- Python compilation passed.

Production remains unverified. The preflight and migration rehearsal used disposable CI PostgreSQL only; they do not prove the active Supabase schema or actual production data is compatible. No live DB, portal, submission, deployment, permission change or main-branch write was performed.


## Fail-closed migration compatibility guard — 2026-12-10

The migration now validates its postconditions before creating the writer RPC. It rejects a same-named but wrong-key or non-partial site-reference index, wrong composite claim/receipt indexes, a malformed evidence primary/unique index, missing or mistyped evidence columns, unvalidated/missing evidence constraints, or disabled evidence RLS. This prevents CREATE INDEX IF NOT EXISTS / CREATE TABLE IF NOT EXISTS from silently accepting a partially created or incompatible object.

A new PostgreSQL regression deliberately replaces the site-reference index with a same-named unique index on the wrong column and no partial predicate. The migration rejects it with receipt_writer_incompatible_site_reference_index. The test then repairs only the synthetic fixture, reruns the migration, and confirms the correct partial index is restored.

Latest passing CI:
- Commit: 5d78a71d09e0c8f6c65c9538cc38ecd6365ef177
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48595211159
- 15 offline adapter/API tests passed.
- 19 PostgreSQL 16 tests passed, including legacy email migration replay and wrong-index fail-closed rejection.
- 1 restricted/read-only preflight test passed.
- Python compilation passed.

The guard and tests are still isolated. Production schema and data remain uninspected; no active Supabase, portal, submission, deployment, permission change or main-branch write occurred.


## Port to the current executor branch — 2026-12-10

The first isolated writer branch was correctly rooted at deployed commit cc6220bf, but a Git history comparison found three newer commits already on sjm-executor-render: fresh final authorization, durable one-time claim, and recording the claim before the only click. To avoid losing those protections, a second isolated branch was created from the current sjm-executor-render head f9f056320c836c94dc425957d516e47bfae538a5:

radar-official-receipt-pg-current-base

The writer, SQL, Edge Function, API integration, preflight and tests were ported onto this branch. submit_ypai.py was merged manually so it retains the newer authorize_and_click_motion_once(name, email, record_claim, click_once) sequence and adds verified receipt capture only after exactly one POST request, one response, a 2xx status, and the visible exact-role receipt. The claim ID is recorded before click; attempt_started_at is captured immediately before the click. Receipt evidence stays internal to the executor and is handed to the writer only by the API; it is not returned to the client. No retry is introduced.

The CI workflow on this branch also runs the existing fresh-authorization/one-time-claim tests from test_submit_ypai.py.

Latest passing current-base CI:
- Commit: 0e8de67d57d97f4aed6b9226ebaefac82818fb32
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48596251175
- 29 offline adapter/API/submit-guard tests passed.
- 19 PostgreSQL 16 tests passed.
- 1 restricted/read-only compatibility preflight test passed.
- Python compilation passed.
- GitHub compare confirms the branch is 0 commits behind sjm-executor-render; merge base is f9f056320c836c94dc425957d516e47bfae538a5.

This is still a proposed isolated branch. No PR, merge, production Supabase inspection, migration, deployment, portal action, application submission, permission change or main-branch write was performed.


## Summary-table and CHECK-constraint compatibility — 2026-12-10
The preflight and migration guard now verify two additional writer-critical contracts on the pre-existing summary/claim tables:

- gmail_message_id must allow NULL, because site_confirmation receipts have no Gmail message ID.
- recorded_at must have a database default, because the atomic writer intentionally omits it and relies on that default.
- Any existing CHECK constraint on application_submission_claims_v1.state must allow reserved and receipt_verified.
- Any existing CHECK constraint on official_application_receipts_v1.receipt_origin must allow site_confirmation.

The migration fails closed with explicit errors when these assumptions are not met. The PostgreSQL regression test deliberately makes gmail_message_id NOT NULL, removes the recorded_at default, restricts claim state, and excludes site_confirmation in turn; each incompatible schema is rejected, and the repaired disposable schema passes again.

Latest CI:
- Commit: c83ab1755226467bf65b77cc3b7948356c363e11
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48611549854
- 29 offline adapter/API/submit-guard tests passed.
- 20 PostgreSQL 16 tests passed.
- 1 read-only compatibility preflight test passed.
- Python compilation passed.

This remains disposable PostgreSQL verification only. No live Supabase schema/data, production Vault secret, RPC owner, or real executor environment was inspected or changed.


## Supabase gateway-auth configuration — 2026-12-10
Added supabase/config.toml with verify_jwt=false scoped ONLY to sjm_c360_official_receipt_writer_v1. This is necessary because the private Edge Function authenticates the existing SUBMISSION_TOKEN itself and passes it to the SECURITY DEFINER RPC; the Supabase gateway must not reject that custom bearer as a missing Supabase JWT. No other function has JWT verification disabled. Added static tests for this exact config, POST-only handling, bounded bearer length, no redirects, private RPC routing, and absence of token logging.

Latest CI:
- Commit: 39bb03f0496ad0a7d4bcd8b25ad03246ee96e384
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48611972979
- 31 offline adapter/API/submit-guard/Edge-bridge configuration tests passed.
- 20 PostgreSQL 16 tests passed.
- 1 read-only compatibility preflight test passed.
- Python compilation passed.

The function config and bridge are committed only to the isolated branch; no Supabase deployment or production configuration change was performed.


## Metadata-only preflight principal — 2026-12-10
Hardened the compatibility preflight test principal. sjm_preflight_reader now receives schema USAGE only and NO SELECT on cases, claims, receipt summaries, evidence, or vault.decrypted_secrets. It can inspect catalog metadata, but cannot read applicant rows, references, evidence or the writer token. Under this role the preflight correctly reports Vault presence as UNKNOWN and duplicate counts as UNKNOWN; the separate disposable CI superuser pass, still in a READ ONLY transaction, confirms aggregate duplicate counts and emits only the boolean secret-presence notice. The test explicitly asserts the reader lacks SELECT on all five tables.

Latest CI:
- Commit: 80c54ada6b6e2f095b6e5d999a48ffa54c191ee0
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48612449710
- 31 offline adapter/API/submit-guard/bridge-config tests passed.
- 20 PostgreSQL 16 tests passed.
- 1 metadata-only, read-only compatibility preflight test passed.
- Python compilation passed.

No production credentials or applicant data were read. The CI secret is synthetic and confined to the disposable PostgreSQL service.


## Default-off route acceptance — 2026-12-10
Added an API regression proving that even with an explicitly approved case and a valid executor token, the Motion live route returns 403 while C360_MOTION_LIVE_ROUTE_ENABLED is absent. The browser adapter is not called and no submission can begin. This keeps the new writer work from silently enabling a real portal submission.

Latest CI:
- Commit: 0cf861f8d8793a1406da3db5c5fc426623a3ffe4
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48612903806
- 32 offline adapter/API/submit-guard/bridge-config tests passed.
- 20 PostgreSQL 16 tests passed.
- 1 metadata-only read-only compatibility preflight test passed.
- Python compilation passed.

The branch remains isolated; no PR, merge, live DB, deployment, or application submission.


## Evidence timestamps and reservation ordering — 2026-12-10
Closed another schema-contract gap. The writer omits recorded_at on BOTH the receipt summary and append-only evidence insert, so both columns must be NOT NULL and have database defaults. The claim's claimed_at must be NOT NULL; otherwise the attempt-after-reservation comparison could evaluate UNKNOWN. The migration now fails closed on all three conditions, and the read-only preflight reports them. PostgreSQL regressions remove each default/nullability guarantee in the disposable fixture and prove the migration rejects the incompatible schema before it can be used.

Latest CI:
- Commit: 6ef5bd9bb3dc8d0226a5dd7da4a877be0a709a1f
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48613871206
- 32 offline adapter/API/submit-guard/bridge-config tests passed.
- 20 PostgreSQL 16 tests passed.
- 1 metadata-only read-only compatibility preflight test passed.
- Python compilation passed.

Production schema remains uninspected and unchanged.


## Payload digest verification and resilient preflight — 2026-12-10
The database writer now recomputes payload_sha256 over the 19 canonical pre-digest fields using sorted keys, compact UTF-8 JSON and SHA-256, matching the adapter's canonical serializer. A stale digest after changing a portal field is rejected before any receipt, evidence or claim-state write. Separate tests prove valid-digest changes reach the replay conflict check and cannot overwrite an existing receipt. Offline adapter tests independently assert receipt_evidence_sha256 against the normalized visible receipt text and payload_sha256 against the canonical payload. The visible text itself remains transient and is not persisted.

The read-only compatibility preflight now handles missing required tables without aborting: it uses to_regclass, emits explicit UNKNOWN/MISSING results, and skips duplicate queries when required relations or privileges are absent. A regression renames the claim table in disposable PostgreSQL, runs the preflight, verifies the missing-relation notice, and restores the fixture.

Latest CI:
- Commit: adb116d794ce9a017b48c7b2080e6b1542bcb398
- Run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48623552617
- 33 offline adapter/API/submit-guard/bridge-config tests passed.
- 21 PostgreSQL 16 tests passed.
- 1 metadata-only read-only preflight test passed, including missing-relation handling.
- Python compilation passed.

The SHA-256 digest proves payload consistency, not independent portal authenticity. Portal authenticity still depends on the sealed in-process Playwright adapter, exact response/DOM checks, and the existing executor token. No production schema, credentials, deployment, or application submission was touched.
