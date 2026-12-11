# REV240 — deployed receipt -> read-only follow-up

**Working branch:** \`rev240-chat8-persisted-followup-consumer\`  
**Deployed writer baseline:** \`5e752099b2dae2824f70202a113a7d61076b1922\`  
**New fixture:** \`SJM-REV240-DEPLOYED-FOLLOWUP-001\`  
**Status:** synthetic integration implemented; production read path blocked; no live applications or messages read.

## What was added

- \`rev240_deployed_receipt_followup.py\`: read-only consumer for the deployed writer's claim, receipt, and evidence rows; it also verifies one exact Gmail reply through an injected authenticated reader.
- \`fixtures/REV240_DEPLOYED_RECEIPT_FOLLOWUP_SYNTHETIC.json\`: new fixture with no PII, no network access, a synthetic employer reference, \`example.invalid\` sender/mailbox, and synthetic Gmail message/thread IDs.
- \`test_rev240_deployed_receipt_followup.py\`: offline tests importing the actual \`official_receipt_store.py\` from commit \`5e75209\`; the writer transport is a fake in-memory callback.
- \`.github/workflows/rev240-persisted-followup-consumer.yml\`: checks out the exact deployed writer commit and runs the new test suite in isolation.

The consumer requires exactly one row in each readback collection: \`claims\`, \`receipts\`, and \`evidence\`. It binds claim UUID, case key, application URL, role, receipt origin, employer reference and line, portal response, one-POST evidence, receipt timestamps, writer summary and payload digests. It rejects missing or multiple rows.

The Gmail adapter re-fetches one exact provider message ID through injected OAuth-authorized callbacks, binds it to the connected mailbox profile, checks the raw MIME/base64url equality, verifies a single aligned DKIM signature, and requires Google's DKIM/SPF/DMARC results to pass. It never searches the mailbox. The reply classifier rejects multiple references, multiple reply types, quoted-only references, foreign references and automated mail.

Before producing a candidate, it requires a read-only existing-event list and blocks a repeated Gmail message ID, duplicate rows for the same ID, or a cross-case collision. The output is only a candidate; it does not record the event.

## Test command

Run from \`sjm-executor/diagnostics\` after checking out the deployed writer at the exact commit:

\`\`\`bash
python3 -m pip install -r requirements-gmail-verifier.txt
REV240_DEPLOYED_WRITER_SOURCE=/absolute/path/to/checkout-at-5e75209 \\
  python3 -m unittest -v test_rev240_deployed_receipt_followup
\`\`\`

The existing Chat 10 consumer tests continue to run in the same workflow. CI checks out the deployed writer with \`persist-credentials: false\`; neither test suite uses a live database, mailbox, portal, Render service, or deployment.

## Disposable PostgreSQL readback validation (11 Dec 2026)

The exact four-SELECT readback file was checked against the actual Supabase metadata column-by-column. A second CI job now starts a disposable PostgreSQL 16 service and loads \`REV240_READONLY_RECEIPT_FOLLOWUP_FIXTURE.sql\`, which contains only fictional \`example.invalid\` URLs, synthetic case keys, synthetic UUIDs, and synthetic message IDs.

\`test_rev240_readonly_receipt_followup_sql.py\` executes the real readback SQL file with psql against that disposable database. It verifies:
1. Exact case + URL returns one claim, one receipt and one evidence row.
2. A message ID collision across two synthetic cases is surfaced as a cross-case collision, while an unrelated event in the second case is not returned.
3. A mismatched application URL returns no claim, receipt or receipt-evidence payload.

The CI run completed successfully: 32 Chat 10 consumer tests + 24 deployed-writer/Gmail-boundary tests + 3 PostgreSQL readback tests = **59 passing tests**. This validates SQL syntax, actual selected column names, joins, exact matching and the synthetic dedupe behavior. It does not read production rows or authorize production access.

Exact successful run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48677919160

## Authorized route investigation

No account-holder password, OAuth secret, refresh token, service-role key, or Render environment value was read.

A host-managed Supabase connector is available for read-only inspection without exposing the account password. A schema-only \`SELECT ... WHERE false\` against \`sjm_ops.official_application_receipt_evidence_v1\` returned an empty result. A metadata-only privilege check found:

- The connector session runs as database role \`postgres\`.
- \`anon\`, \`authenticated\`, and \`service_role\` do **not** have SELECT on \`sjm_ops.official_application_receipt_evidence_v1\`.
- The connector's \`postgres\` role does have SELECT on the receipt, evidence and claim tables.
- No real receipt or application row was selected.

The existing writer function is \`public.sjm_c360_official_receipt_writer_v1(p_secret text, p_payload jsonb)\`; it is \`SECURITY DEFINER\` and executable by \`service_role\`. The metadata inventory did not show an executable read-only receipt/follow-up RPC for \`service_role\`.

The Gmail adapter is compatible with an already-authorized host connector because it only needs callbacks for exact-message \`read_email\` and \`get_profile\`. The adapter stores no credentials. No real Gmail message was fetched for this task.

## Exact production blocker

The deployed Python function \`persist_official_receipt()\` calls the writer once and verifies its returned readback, but then discards the full readback and returns only the summary fields:

- \`official_receipt_recorded\`
- \`receipt_writeback_verified\`
- \`ready_for_followup\`
- \`receipt_storage_state\`
- \`receipt_claim_id\`
- \`automatic_retry_allowed\`

The database tables are protected by RLS, and the Render executor's \`service_role\` cannot SELECT the evidence table. The only confirmed connector SELECT path is the broad \`postgres\` role; it is not a least-privilege application runtime identity. The connected Gmail OAuth integration is verified at the ChatGPT host: its profile operation returned a valid Gmail identity and its exact-message operation supports original MIME. This connector is not callable by the Render process, and its token is not available to Render.

Therefore the read-only consumer and exact test command are ready, but **production follow-up remains blocked** until an authorized least-privilege read path is approved and implemented. The safe next design is a narrowly scoped read-only RPC or endpoint that returns only the three receipt rows and existing message-ID dedupe evidence for the exact case/URL, plus a trusted Gmail adapter that verifies the exact message. That requires a database/function permission or deployment change and is intentionally not done here.

Supabase's new Database Token Access for Trusted Partners is private alpha. Its read-only role can read every table in every schema and bypasses RLS, so it is not adopted as the least-privilege solution for this task:
https://supabase.com/changelog/database-token-access-trusted-partners


## Newly verified host-managed Gmail connector route (10 Dec 2026)

The connected Gmail plugin exposes:
- \`get_profile({})\`, returning the OAuth-authenticated Gmail profile, including \`email\`.
- \`read_email({message_id, include_raw_mime: true})\`, returning the exact provider message ID, thread ID, sender, recipients, subject, timestamp, original MIME, and base64url MIME.

A profile-only call was made through the connected OAuth integration. It returned a valid authenticated Gmail profile on the \`gmail.com\` domain. The actual address is intentionally not copied into this repository or report. **No Gmail message was read, searched, or modified.**

A new \`GmailConnectorSnapshotAdapter\` now accepts the two connector response envelopes and passes the profile and exact-message snapshot into the existing identity verifier. It has no credential fields, no search method, and rejects an ID mismatch or missing raw MIME. Four new tests cover this bridge using only synthetic connector-shaped responses.

Important runtime boundary: this proves an authorized Gmail route exists in the ChatGPT connector, not that the Render executor can invoke the ChatGPT connector. No OAuth token is exposed to Render, and none is copied. A future orchestration layer can call the two exact connector operations, then pass their returned payloads to the adapter; the message ID must first come from the approved receipt/case flow.

## Refined database readback contract

Metadata-only inspection confirms RLS is enabled on all five relevant tables:
- \`sjm_ops.application_submission_claims_v1\`
- \`sjm_ops.official_application_receipts_v1\`
- \`sjm_ops.official_application_receipt_evidence_v1\`
- \`sjm_ops.c360_radar_email_events_v1\`
- \`sjm_ops.radar_mundial_followup_evidence_v1\`

The email-event table contains \`id\`, \`gmail_message_id\`, \`case_key\`, \`event_kind\`, \`received_at\`, \`evidence_note\`, and \`recorded_at\`. The follow-up evidence table links \`email_event_id\` to \`case_key\`, \`application_url\`, \`receipt_at\`, \`reply_at\`, and \`recorded_at\`.

The functions \`sjm_ops.radar_mundial_bind_verified_followup_v1()\`, \`sjm_ops.radar_mundial_followup_proof_v1(...)\`, and both \`sjm_ops.c360_public_followup_tick_v1(...)\` overloads are not executable by \`service_role\`. They are not a usable Render readback route.

The narrowly scoped future readback must return:
1. One claim row matching both exact \`case_key\` and \`application_url\`.
2. One receipt row matching both exact keys.
3. One evidence row matching both exact keys and the claim UUID.
4. Existing email-event rows for that case plus any row matching the exact Gmail message ID, with the corresponding application URL resolved through the claim record.

No row query was run against these tables. No RPC, RLS policy, grant, or permission was created or changed.

## Safety boundary

- No real application, receipt row, or Gmail message was read.
- No email sent; no portal call; no notification; no database write.
- No Supabase migration, RPC, RLS, grant, or permission change.
- No Render/Vercel deployment or environment change.
- No schedule or automation change.
- \`main\` was not changed.
- No automatic retry is enabled.

## Separate Supabase security advisory

The Supabase schema inspection reported RLS disabled on four tables: \`sjm_ops.mando18\`, \`sjm_ops.mando18_avances\`, \`sjm_ops.mando18_decisiones\`, and \`sjm_ops.mando18_modo\`. No remediation was applied. Supabase warns that enabling RLS without appropriate policies will block access, so the owner must review policies before deciding whether to run:

\`\`\`sql
ALTER TABLE "sjm_ops"."mando18" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "sjm_ops"."mando18_avances" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "sjm_ops"."mando18_decisiones" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "sjm_ops"."mando18_modo" ENABLE ROW LEVEL SECURITY;
\`\`\`
