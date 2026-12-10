# REV240 — Existing Motion employer-email receipt

**Working branch:** \`rev240-chat8-persisted-followup-consumer\`  
**Code/test snapshot at handoff:** \`980ecadc9091f169465a369dc5fbc02f27106ebb\`  
**Adapter:** \`sjm-executor/diagnostics/rev240_motion_existing_email_receipt.py\` (includes \`GoogleGmailApiServiceReader\` for an already OAuth-authorized Gmail API service)  
**Tests:** \`sjm-executor/diagnostics/test_rev240_motion_existing_email_receipt.py\`  
**CI run:** https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48632361631  
**Disposition:** EXISTING_EMAIL_RECEIPT_BOUND / LOCAL_OAUTH_VERIFIER_PREPARED / LIVE_DKIM_PENDING_USER_OAUTH_CONSENT / NO_EMPLOYER_REPLY_FOUND / NO_PRODUCTION_WRITES

## Corrected finding: Gmail can return raw MIME

The earlier statement that the Gmail connector could not provide message-bound raw evidence was too broad. The connected Gmail \`read_email\` action supports \`include_raw_mime=true\`, returning both the RFC822 MIME source and Gmail's raw base64url payload. The two raw representations are bound to the requested Gmail message ID. A read-only check of the actual receipt confirmed byte-for-byte equality between the raw MIME string and the Gmail base64url payload, and the To recipient matched the authenticated connected Gmail profile.

The call must not combine \`include_raw_mime=true\` with \`reply_detail=true\`; Gmail rejects that combination. The successful read used raw MIME only.

The adapter does not trust a From header, a caller-supplied \`verified=true\`, or an Authentication-Results header by itself. RFC 8601 warns that Authentication-Results can be forged unless the receiving mail system's trust boundary is established. The adapter therefore requires:
- an injected authenticated Gmail API reader that fetches the exact message ID again with raw MIME enabled, plus a Gmail profile read that confirms the message was addressed to the connected mailbox;
- matching Gmail message ID, thread ID, and internal received timestamp;
- exact raw MIME/base64url byte equality;
- exact YPAI sender, role-specific subject and body confirmation;
- one unambiguous UUID reference in the receipt body;
- a single \`Authentication-Results: mx.google.com\` corroborating DKIM and DMARC pass;
- an independent cryptographic DKIM verification of the first signature, requiring \`d=ypai.ai\`, \`s=resend\`, and a signed From header.

The raw body and MIME are used only in memory. The returned result contains SHA-256 digests and the extracted reference, never the body, MIME, one-time sign-in link, or sign-in code.

## Actual active case — read-only findings

A read-only query of the active \`sjm-control\` database found:

- Case: \`radar:commercial:ingresos-ypai-motion-performer-co-20261124\`
- Pipeline state: \`awaiting_response\`
- Application URL: \`https://freelancer.ypai.ai/jobs/openings/motion-performer-co\`
- Existing receipt origin: \`verified_employer_email\`
- Existing Gmail message ID: \`1a219cfb4543ffeb\`
- Existing receipt received timestamp: \`2026-11-26 21:42:51 UTC\`
- Receipt row recorded: \`2026-12-02 21:07:00 UTC\`
- No matching row exists in \`application_submission_claims_v1\`.
- No matching event row exists in \`c360_radar_email_events_v1\`.

The existing receipt row's \`employer_reference\` is a descriptive note rather than the exact reference string. The exact UUID is present in the original email body and is extracted by the adapter in memory; it is not copied into this report.

The actual Gmail raw headers show:
- \`From: noreply@ypai.ai\`
- \`Authentication-Results: mx.google.com\`
- Gmail-reported DKIM pass for \`ypai.ai\` using selector \`resend\`
- Gmail-reported SPF pass for the \`send.ypai.ai\` return path
- Gmail-reported DMARC pass aligned to \`ypai.ai\`

This report records Google's displayed authentication results; the actual message's DKIM signature has not yet been independently re-verified by the new adapter in the live app. The CI tests independently verify generated DKIM signatures using a synthetic RSA key and a test DNS resolver. Live verification requires the authenticated Gmail reader and live DNS lookup to be wired into the executor.

The receipt email also contains a one-time sign-in link and code. Neither was opened, used, copied into the repository, or stored by this work.

## Reply search

A read-only Gmail search for messages from \`ypai.ai\` after the receipt date returned only the original application-received email. A second search for the exact reference across Gmail returned exactly two messages: the original receipt and the user's sent clarification to YPAI. The separate support follow-up thread asking about paid hours, retakes, home recording, equipment and consent contains one sent message and no reply.

Therefore the current state remains **application received; awaiting employer response**. Receipt is not selection or a paid-work offer.

## Why this is separate from the PostgreSQL site writer

The Chat 10 PostgreSQL writer is for a new \`site_confirmation\` receipt tied to an existing reserved submission claim. The active Motion case already has a \`verified_employer_email\` receipt and no reserved claim row. Do not create a claim or submit again merely to make the site writer accept this case.

The new email-receipt adapter is read-only and consumes the existing receipt origin. It does not write a second receipt, create an audit row, change the pipeline, or enable production follow-up.

## CI evidence

The latest workflow checks out the exact Chat 10 PostgreSQL writer commit \`464316338e5436c22fb58ea7a1813b3dda152ab3\`, starts an ephemeral PostgreSQL 16 service, and runs both independent banks:

- Site-writer PostgreSQL → Chat 8 consumer: **27 tests passed**.
- Existing employer-email receipt adapter and local OAuth verifier: **23 tests passed** (including Gmail profile binding, multipart quoted-printable MIME parsing, Google Gmail API service seam, DKIM identity-header coverage, SPF pass/alignment, and sanitized local verifier output).
- Total: **50 tests passed**.

Final run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48632361631

The email adapter tests cover valid cryptographic DKIM verification, tampering, wrong keys, forged/duplicate Authentication-Results, wrong sender/subject/date/selector, message/thread/timestamp binding, missing raw MIME, base64url mismatch, ambiguous reference, mismatched receipt row, and prevention of body/OTP leakage.


## Local OAuth verifier prepared — no Render or production connection

The missing bridge is now prepared as a local-only desktop utility:

- Script: \`sjm-executor/diagnostics/verify_motion_gmail_receipt_local.py\`
- Dependencies: \`sjm-executor/diagnostics/requirements-gmail-verifier.txt\`
- Test: \`test_local_oauth_verifier_returns_sanitized_dkim_proof_only\`
- Scope: \`https://www.googleapis.com/auth/gmail.readonly\` only.
- API call: one exact \`users.messages.get(userId="me", id=..., format="raw")\`, plus \`users.getProfile(userId="me")\`.
- Verification: exact message/thread/timestamp binding, recipient-to-connected-mailbox binding, aligned sender/subject/body/reference, Google-reported DKIM/SPF/DMARC results, and independent \`dkimpy\` RSA-SHA256 verification against DNS.
- Output: status, sender, message/thread IDs, timestamps and SHA-256 digests only. No body, raw MIME, one-time sign-in URL/code, OAuth token or refresh token is printed.

The utility refuses OAuth client files and token files stored inside the repository. Its default refresh-token location is \`~/.config/sjm-control360/gmail-readonly-token.json\`, created with owner-only file permissions. \`.gitignore\` also excludes common OAuth client/token filenames.

### One-time user setup on the local computer

1. In Google Cloud Console, create/select a project and enable the Gmail API.
2. Configure the Google Auth platform / OAuth consent screen.
3. Create an OAuth 2.0 client with application type **Desktop app** and download its JSON file to a location outside this repository.
4. Install the local-only dependencies:

   \`\`\`bash
   python3 -m pip install -r sjm-executor/diagnostics/requirements-gmail-verifier.txt
   \`\`\`

5. Run the verifier, using the actual path to the downloaded client JSON:

   \`\`\`bash
   python3 sjm-executor/diagnostics/verify_motion_gmail_receipt_local.py \\
     --credentials "$HOME/Downloads/credentials.json"
   \`\`\`

6. A browser opens Google's consent screen. The user must sign in to the intended Gmail account and approve **read-only Gmail access**. No ChatGPT connector token is exported or reused.

This step requires the account owner's explicit Google OAuth consent. It has not been performed from this chat. The utility is not connected to Render, does not expose an HTTP endpoint, and is not included in the deployed Docker image. The production requirements file is unchanged.

The local verifier helper is tested with a synthetic RSA-signed multipart email and a fake Gmail API service. CI does not perform OAuth, contact a real mailbox, or use a live YPAI message. A live result must be obtained by running the command locally; until then, live cryptographic DKIM remains **pending**.

Google's official Gmail Python quickstart uses a Desktop OAuth client and the same read-only scope for local testing; Gmail's \`users.messages.get\` reference documents the \`raw\` format and \`gmail.readonly\` scope:
- https://developers.google.com/workspace/gmail/api/quickstart/python
- https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/get
- https://pypi.org/project/dkimpy/


## Production boundary / next requirement

The adapter is not deployed or connected to a production Gmail OAuth reader. The new \`GoogleGmailApiServiceReader\` wraps an already OAuth-authorized Google API service and calls \`users.getProfile(userId='me')\` plus \`users.messages.get(userId='me', id=exact_id, format='raw')\`. It does not create or refresh OAuth credentials, store tokens, or grant Gmail scopes. The service must be injected from an existing authenticated OAuth session; it must not use a cached search result or an untrusted caller-supplied identity.

Before production follow-up:
1. Have the account owner complete the one-time local Desktop OAuth consent and run the verifier.
2. If the actual message passes independent DKIM verification against live DNS, decide separately whether to design a production OAuth integration; do not move the local refresh token into Render.
3. Read any later YPAI reply by its exact Gmail message ID and verify its own DKIM identity, timestamp, connected-mailbox recipient, and newly authored content.
4. Match any reply to the extracted original employer reference.
5. Keep the case in \`awaiting_response\` until a genuine employer reply changes the state.

No Gmail message was sent, no one-time link was opened, no portal was accessed, no application was resubmitted, no production database was written, no deployment was made, and no permissions or schedules were changed.
