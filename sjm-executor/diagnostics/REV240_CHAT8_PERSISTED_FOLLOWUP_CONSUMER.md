# REV240 — Chat 8 · Persisted follow-up consumer

**Base commit:** 2eff302d8e771b69b591db39a4ab485abdf788e8  
**Working branch:** rev240-chat8-persisted-followup-consumer  
**Scope:** read-only consumer boundary after the Chat 10 persisted-receipt writer readback.  
**Final tested code commit:** e64a78521bf6a7b74ff1bff5f019d55c25c83e7e  
**Disposition:** CONSUMER_CONTRACT_TESTS_PASS / REAL_GMAIL_FOLLOWUP_BLOCKED / LIVE_WRITER_HANDOFF_NOT_AVAILABLE

## Existing writer contract reused

The consumer accepts the exact dictionary shape returned by Chat 10's TempFileSpeechLab.persisted_rows():

- reservations
- official_receipts
- receipt_audit

It does not call record_receipt, create a reservation, write SQL, update a claim, or create an audit record. It does not reimplement the writer.

The consumer checks the writer's exact pinned synthetic identity:

- Fixture: SJM-REV240-YPAI-SPEECH-001
- Fixture SHA-256: fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639
- Local-only UUID: c4c1b396-2d9b-58ca-9215-31871995bec6
- Case: radar240:synthetic:ypai-speech:shared-001
- URL: https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co
- Role: Conversational Speech Contributor
- Synthetic reference: SPEECH-SYNTH-REF-001

It requires reservation state receipt_verified, the exact official_receipt_recorded audit event, matching payload/evidence digests, the same fixture/UUID/case/URL across the three rows, exact reference and receipt marker, one successful POST marker in the persisted writer record, and ordered reservation/attempt/receipt/audit timestamps.

The audit row schema intentionally has no role_label; the consumer validates only the fields that the actual writer's audit table returns.

## Gmail identity boundary

The connected Gmail read_email contract supplies message ID, thread ID, from, body and timestamp. It does not supply a structured, authenticated sender identity cryptographically or otherwise verified by the connector and bound to those exact message fields.

Consequently:

- GmailConnectorIdentityAdapter always rejects with gmail_connector_has_no_message_bound_authenticated_identity.
- A free-form from header, extra caller field, raw MIME text, or verified=true boolean cannot open the production path.
- The consumer requires a typed identity result from a separately trusted adapter, bound to provider message ID, thread ID, sender, timestamp and body SHA-256.
- The only positive adapter in this test is an explicit synthetic test double. It is not a Gmail authenticator, does not use HMAC, and does not authorize production.

The production Gmail route remains closed until a real adapter supplies message-bound authenticated identity.

## Consumer behavior

The consumer:
1. Validates the exact persisted writer readback.
2. Requests message identity from the configured adapter; missing/untrusted identity fails closed.
3. Uses only newly authored body text, excluding recognized quoted/forwarded/header sections.
4. Requires exactly one explicit reference and exactly one known reply classification.
5. Requires the message reference to equal the persisted writer reference.
6. Requires the reply timestamp to be later than the persisted receipt.
7. Returns a read-only synthetic follow-up decision. It creates no rows, notifications, portal calls or external effects.

No HMAC implementation or HMAC test harness was copied or rerun. The consumer module contains no HMAC, SQLite, SQL writer or notification-outbox dependency.

## Readback fixture limitation

REV240_CHAT10_PERSISTED_READBACK_SYNTHETIC.json is explicitly a **synthetic contract fixture**, not a captured live database row set. It pins the schema and identity values from Chat 10's writer contract and restart test. Chat 10's SQLite file is created in a temporary directory for its test and removed when that test finishes; no durable production receipt store or deployed readback endpoint is available to hand to this consumer in this round.

Therefore this round proves that the consumer accepts/rejects the writer's exact readback contract. It does **not** claim to have consumed a real persisted receipt, a real application, or a real employer response. A future runtime handoff needs an authorized read-only adapter to the durable writer store.

## Exact test execution

GitHub Actions run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48555307555

- Workflow: REV240 persisted follow-up consumer (offline)
- Commit: e64a78521bf6a7b74ff1bff5f019d55c25c83e7e
- Runner: Ubuntu 24.04
- Python: 3.11.18
- python -m py_compile rev240_persisted_followup_consumer.py test_rev240_persisted_followup_consumer.py — PASS
- python -m unittest -v test_rev240_persisted_followup_consumer — PASS

Exact terminal summary:

    Ran 29 tests in 0.006s

    OK

All 29 named consumer tests passed. They cover exact positive synthetic binding; missing Gmail adapter identity; caller-supplied identity fields/booleans; wrong adapter/provider/sender; message/thread/body-digest mismatch; authentication timestamp ordering; foreign, quoted, subject-only and ambiguous references; uncertain reply type; reply-before-receipt; wrong UUID/case/URL/reference; reservation not in receipt_verified; audit digest/time mismatch; exact writer row schema; and absence of HMAC/database-writer dependencies.

## Safety boundary

- No mailbox search or read.
- No portal access or submissions.
- No production database or writer access.
- No HMAC test harness rerun.
- No receipt writer implementation or SQL writes.
- No notification or follow-up persistence.
- No deployment.
- No permission changes.
- main unchanged.
- No global continuity checkpoints added.

**Remaining blockers for real follow-up:** (1) a durable, authorized read-only handoff from the writer's persisted store; and (2) a trusted Gmail adapter that returns authenticated sender identity bound to the exact provider message. Until both exist, production follow-up stays disabled.
