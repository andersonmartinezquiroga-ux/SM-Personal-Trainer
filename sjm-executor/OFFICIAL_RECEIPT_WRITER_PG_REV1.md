# Official YPAI receipt writer — isolated integration

## Base and scope

- Isolated branch: \`radar-official-receipt-pg-cc6220bf\`
- Base: deployed Render commit \`cc6220bfce7d92b5fca2b43ecc5076041add56b0\`
- Render service: \`sjm-playwright-executor\`; branch remains \`sjm-executor-render\`; auto-deploy remains off.
- This branch does not change Render, \`main\`, the active Supabase database, schedules, permissions, or application submissions.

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
