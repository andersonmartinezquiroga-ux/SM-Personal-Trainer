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

The database tables are protected by RLS, and the Render executor's \`service_role\` cannot SELECT the evidence table. The only confirmed connector SELECT path is the broad \`postgres\` role; it is not a least-privilege application runtime identity. The current Gmail connector is also a ChatGPT-side OAuth connection and its token is not available to the Render process.

Therefore the read-only consumer and exact test command are ready, but **production follow-up remains blocked** until an authorized least-privilege read path is approved and implemented. The safe next design is a narrowly scoped read-only RPC or endpoint that returns only the three receipt rows and existing message-ID dedupe evidence for the exact case/URL, plus a trusted Gmail adapter that verifies the exact message. That requires a database/function permission or deployment change and is intentionally not done here.

Supabase's new Database Token Access for Trusted Partners is private alpha. Its read-only role can read every table in every schema and bypasses RLS, so it is not adopted as the least-privilege solution for this task:
https://supabase.com/changelog/database-token-access-trusted-partners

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
