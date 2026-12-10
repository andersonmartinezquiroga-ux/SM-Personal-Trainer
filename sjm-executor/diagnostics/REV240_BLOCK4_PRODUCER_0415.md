# REV240 — Chat 8 · Ronda 04:15

**Base commit:** 2d0dbd7cc33562f61c532d9950ebbbcdc9e47be3  
**Working branch:** rev240-chat8-followup-0315  
**Scope:** Block 4 structured reply-evidence producer for the isolated Speech bank only.  
**Disposition:** SYNTHETIC_PRODUCER_TESTS_PASS / REAL_PROVIDER_IDENTITY_BOUNDARY_UNAVAILABLE

## Connector contract inspected without reading a mailbox

The connected Gmail read_email action exposes a message object with these relevant fields:

- id: Gmail message ID.
- thread_id: Gmail thread ID (optional in the connector schema).
- from: sender header string.
- to, cc, bcc: recipient arrays.
- subject, snippet: free-text header/preview fields.
- body: message body text.
- labels: provider label IDs.
- email_ts: message timestamp (optional in the connector schema).
- Optional raw_mime and raw_mime_base64url when the read action is requested with include_raw_mime=true.

The producer consumes only id, thread_id, from, body, and email_ts. It requires the optional thread_id and email_ts to be present and rejects if absent. It ignores subject, snippet, recipients, labels, raw MIME, and arbitrary additional/user-supplied fields for reference extraction and reply classification.

**Important connector boundary:** this response schema does not provide a structured, verified sender-authentication result (for example a trusted DKIM/SPF/DMARC decision or authenticated provider identity object). from is a message header, not proof of sender identity. Optional raw MIME is raw message material, not a connector-verified authentication assertion. No mailbox was searched or read during this task.

The inspected sjm_ops.c360_radar_email_events_v1 stores only message ID, case key, event kind, received time, evidence note and recorded time; it has no provider-authentication, body, quote-boundary, or structured reference fields. No existing verified-reply adapter/producer was found in the inspected Block 4 interfaces.

## Producer boundary implemented for the synthetic bank

Files added:

1. rev240_followup_evidence_producer.py
2. test_rev240_followup_evidence_producer.py
3. fixtures/REV240_FOLLOWUP_TEST_MESSAGES_SYNTHETIC.json

The fixture is explicitly marked synthetic_test_only, network_access=false, and not_real_gmail_messages=true. Its messages use the exact Gmail connector field shape, but they are independent local test data, not connector results.

The synthetic adapter emits a structured HMAC attestation binding:

- provider and adapter contract/version;
- trusted synthetic provider identity ID and exact sender address;
- provider message ID and thread ID;
- provider timestamp;
- exact body SHA-256;
- adapter verification timestamp.

The producer verifies the attestation signature and all message-bound fields, requires the adapter identity and sender to match the exact synthetic Speech trust record, and requires identity verification to predate the message. A boolean from the caller is not accepted. The key and synthetic adapter exist only in the test suite; this is not Gmail authentication and is not a production credential or adapter.

## Extraction and matching rules

- Reference and reply type are extracted only from newly authored body text.
- Parsing stops at the first recognizable quoted/forwarded section or free header-like block. Quoted text cannot supply a reference or reply type.
- The reference must be one exact, explicitly labelled body line (Application ID, Application Reference, Application Number, Submission ID, Submission Reference, or Submission Number). Zero or multiple candidates reject.
- Reply type must match exactly one allow-listed content pattern. Unknown, automated, or ambiguous content rejects.
- Subject, snippet, sender header, raw MIME, arbitrary input fields and caller booleans cannot supply a reference or type.
- Case, application URL, UUID, fixture identity and employer reference are taken from the one pinned synthetic receipt row, not from message/user fields.
- Exactly one receipt must match the pinned fixture, UUID, case, URL, trusted synthetic provider identity and extracted reference.
- The reply timestamp must be after the exact receipt timestamp and not in the future.
- Provider + provider message ID is unique. Replays are rejected without changing row counts.
- Evidence insertion is atomic in the in-memory SQLite bank. No notification/outbox insertion exists in the producer path.
- Every returned positive result explicitly says synthetic_only=true, real_message=false, and real_portal_evidence=false.

## Executed tests

Command: python3 -m unittest -v test_rev240_followup_evidence_producer.py

Result: **19/19 passed**.

The positive synthetic case produced exactly one evidence row bound to:

- Fixture: SJM-REV240-YPAI-SPEECH-001
- UUID: c4c1b396-2d9b-58ca-9215-31871995bec6
- Case: radar240:synthetic:ypai-speech:shared-001
- URL: https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co
- Reference: SPEECH-SYNTH-REF-001
- Type: application_acknowledgement

Negative tests cover foreign reference, quoted-only reference, unverified origin, changed body after attestation, replay, subject/user-field injection, free body headers, raw-MIME-only authentication text, multiple references, uncertain type, type supplied only by subject, reply timestamp before receipt, adapter verification after message, wrong adapter ID, caller booleans, multiple exact receipt candidates, and missing optional provider timestamp.

Final positive-bank counts:

| Table | Rows |
|---|---:|
| Synthetic receipt | 1 |
| Structured reply events | 1 |
| Follow-up evidence | 1 |
| Notification outbox | 0 |

Each negative case starts with one synthetic receipt and leaves reply events, follow-up evidence and outbox at zero. The replay test leaves the successful positive row counts unchanged. No real alert was sent or queued.

## What is not approved

The test adapter's HMAC signature is a synthetic trust fixture only. The live Gmail connector does not expose the required authenticated sender metadata as a structured field, and no real adapter currently supplies the required attestation. Therefore this producer cannot establish a real employer identity or real follow-up event. Real input without a separately authenticated adapter attestation must fail closed. The synthetic positive result is not evidence of an actual email, application, employer response, approval, or portal event.

No production function was called. No mailbox, credentials, portal, production table, trigger, notification worker, deployment, permission, main, or continuity checkpoint was accessed or changed. No change was made to the existing production PL/pgSQL functions or to the prior branch history.

**Next dependency:** a separately reviewed real Gmail adapter that can cryptographically attest provider-authenticated sender identity and bind it to the exact message ID, timestamp and body hash. Until that exists, real-world linking and alerts remain disabled.
