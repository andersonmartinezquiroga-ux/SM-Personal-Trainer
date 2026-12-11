# REV240 — Chat 8 · Persisted follow-up consumer

**Base commit:** 2eff302d8e771b69b591db39a4ab485abdf788e8  
**Working branch:** rev240-chat8-persisted-followup-consumer  
**Pinned Chat 10 writer source:** 9fa13e08cc4bbd9d7e07f48452ec51ddd0b11e2c  
**Tested consumer workflow commit:** 07bc345d051c77d7abfa730170f37b778d624dbf  
**Disposition:** CONSUMER_TO_FILE_BACKED_WRITER_PASS / REAL_GMAIL_FOLLOWUP_BLOCKED / PRODUCTION_HANDOFF_BLOCKED

## Existing writer contract reused

The consumer accepts the exact three-row dictionary returned by the existing Chat 10 TempFileSpeechLab.persisted_rows() method:

- reservations
- official_receipts
- receipt_audit

The consumer does not create reservations, write receipts, write audit rows, change claim state, or implement another writer.

It validates the pinned synthetic identity:

- Fixture: SJM-REV240-YPAI-SPEECH-001
- Fixture SHA-256: fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639
- UUID: c4c1b396-2d9b-58ca-9215-31871995bec6
- Case: radar240:synthetic:ypai-speech:shared-001
- URL: https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co
- Role: Conversational Speech Contributor
- Synthetic employer reference: SPEECH-SYNTH-REF-001

It requires reservation state receipt_verified, exact official_receipt_recorded audit event, matching payload/evidence digests, the same fixture/UUID/case/URL across the three rows, exact employer reference and receipt marker, the one-POST writer invariant, and ordered reservation/attempt/receipt/audit timestamps.

The audit row schema intentionally has no role_label column. The consumer checks only columns the existing writer actually returns.

## Actual writer-to-consumer integration

The offline CI checks out the existing Chat 10 writer source at the current isolated branch snapshot `9fa13e08cc4bbd9d7e07f48452ec51ddd0b11e2c`. The integration test imports the existing TempFileSpeechLab class from test_speech_receipt_restart.py, not a copied writer.

The test:
1. Creates a temporary file-backed SQLite database using the existing Chat 10 test class.
2. Uses the existing reserve() and record_receipt() methods with the exact synthetic fixture identity.
3. Injects a constant synthetic evidence-verifier callback for this consumer-boundary test. It does not call HMAC sign/verify or rerun the Chat 10 HMAC harness.
4. Calls the existing persisted_rows() method after the writer commits, obtaining the three rows from the temporary SQLite file.
5. Passes that exact result directly to the Chat 8 consumer and verifies that the follow-up decision binds to the same UUID, case, URL and employer reference.

The test confirms that the temporary database file exists and contains data during the readback. It does not rerun Chat 10's two-process restart, atomicity, HMAC or writer test suite. Those are separate existing Chat 10 checks.

The integration is a real code-to-code boundary test against the pinned writer implementation, but the data remains synthetic and the temporary file is deleted after the test. It is not a production receipt or a durable production store.

## Gmail identity boundary

The connected Gmail read_email / batch_read_email contracts expose message ID, thread ID, from, recipients, subject, snippet, body, labels, timestamp, and optional attachment metadata. read_email can also return original raw MIME and raw base64url; reply_detail can return authoritative reply recipients.

The schema does not expose a structured authenticated sender identity or message-bound DKIM/SPF/DMARC verification result. Raw MIME and reply_recipients are not, by themselves, an authenticated identity assertion.

Consequently:

- GmailConnectorIdentityAdapter always rejects with gmail_connector_has_no_message_bound_authenticated_identity.
- A free-form From header, raw MIME text, extra caller field, or verified=true boolean cannot open the production route.
- The consumer requires a typed identity result from a separately trusted adapter, bound to exact provider message ID, thread ID, sender address, received timestamp and body SHA-256.
- The synthetic test adapter is only a test double. It is not a Gmail authenticator and cannot authorize production.
- Adapter authentication may occur after the message's received timestamp; the received timestamp itself must match exactly. Authentication timestamps must be timezone-aware.

No Gmail mailbox search or message read was performed. The Gmail tool contract was inspected without opening user mail.

## Consumer behavior

The consumer:
1. Validates the exact persisted writer readback.
2. Requests identity from the configured adapter; missing or untrusted identity fails closed.
3. Uses only newly authored body text, excluding recognized quoted/forwarded/header sections.
4. Requires exactly one explicit employer reference and exactly one known reply classification.
5. Requires the message reference to equal the persisted writer reference.
6. Requires the reply timestamp to be later than the persisted receipt.
7. Returns a read-only synthetic follow-up decision with production_followup_allowed=false.

It creates no receipt rows, audit rows, follow-up rows, notifications, portal calls or external effects. The consumer module contains no HMAC, SQLite, SQL writer or notification-outbox dependency.

## Exact CI execution

GitHub Actions run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48624349226

- Workflow: REV240 persisted follow-up consumer (offline)
- Tested consumer workflow commit: 07bc345d051c77d7abfa730170f37b778d624dbf
- Pinned writer source: 9fa13e08cc4bbd9d7e07f48452ec51ddd0b11e2c
- Runner: Ubuntu 24.04
- Python: 3.11.18
- py_compile: PASS
- unittest consumer boundary: PASS

Exact terminal summary:

    Ran 32 tests in 0.162s

    OK

The 32 tests cover the synthetic readback contract, actual file-backed Chat 10 persisted_rows() integration, exact UUID/case/URL/reference, audit and payload digest agreement, missing Gmail adapter identity, caller-supplied identity fields/booleans, wrong adapter/provider/sender, message/thread/received-time/body-digest binding, timezone-aware adapter timestamp, post-receipt authentication timing, foreign/quoted/subject-only/ambiguous references, uncertain reply classification, reply-before-receipt, invalid writer state, audit time/digest mismatch, exact writer schema, and no HMAC/database-writer dependency in the consumer.

## Production blockers and safety boundary

The following remain unresolved and intentionally closed:

1. **Durable writer handoff:** Chat 10's file-backed writer is currently a temporary test lab; its file is removed after tests. No authorized durable production receipt store or read-only runtime adapter was supplied.
2. **Authenticated Gmail identity:** the connected Gmail message contract does not provide a structured sender-authentication result bound to the exact message. Until a trusted adapter supplies that evidence, production follow-up remains disabled.

No mailbox search/read, portal access, submissions, production database access, production writer access, HMAC harness rerun, notification creation, deployment, permission change, main change, or global continuity checkpoint was performed.


## Current four-module offline integration refresh

The stale component pins and the branch trigger were corrected on 2026-12-10. The current Chat 8 branch now runs the integration against these exact snapshots:

- Chat 7 validator: `6d9f94480d2b3710a5080cf7dee6a09000e4e014`
- Chat 8 fixture and authorization handoff: `e383a5a26a9ffa3085cfc81f9c2b54e4ffd7f114`
- Chat 9 Speech preattempt harness: `3ffabc014c9fb729b8dbaf64ccda9fd16fe2d26c`
- Chat 10 receipt writer/restart lab: `9fa13e08cc4bbd9d7e07f48452ec51ddd0b11e2c`

Four-module integration run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48624316362

- `py_compile`: PASS
- `python -m unittest -v rev240_speech_offline_integration`: PASS
- Exact terminal summary: `Ran 2 tests in 0.093s; OK`
- The two tests cover the Chat 7 validator → Chat 8 owner handoff → Chat 9 synthetic preattempt gate → Chat 10 receipt writer/restart path, plus the negative missing-authorization path.
- The positive receipt is synthetic and temporary; the independent recovery process reads the same temporary SQLite file and rejects a duplicate reservation.
- No owner authorization, consent action, YPAI request, external submission, deployment, or permission change occurred.

The refreshed Chat 8 consumer run above also completed against the latest Chat 10 isolated branch snapshot: 32/32 tests passed, including the actual file-backed `persisted_rows()` → consumer boundary test. This is still a temporary test writer, not the workshop's production receipt function.

## Remaining production blockers

- The current Gmail connector contract does not expose authenticated sender identity bound to the exact message ID, thread ID, received timestamp and body digest. `GmailConnectorIdentityAdapter` therefore remains fail-closed.
- The Chat 10 file-backed SQLite writer and the PostgreSQL acceptance-bank tests are isolated test artifacts; neither is the durable production receipt writer.
- Chat 9's Speech read-only readiness bridge remains proposal-only. No ACL, function, deployment or production route was created.


## Related Chat 9 and Chat 10 isolated verification

- Chat 9 read-only Speech readiness contract/client: branch head `3ffabc014c9fb729b8dbaf64ccda9fd16fe2d26c`; CI run https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48624022328; **64 tests passed** on a disposable PostgreSQL 17 service. Coverage includes the one-shot server-side RPC adapter, exact function/parameter allowlist, no-retry failure behavior, no personal identity fields in RPC parameters, proposal checks, and a mocked PostgreSQL bridge contract. It did not call production Supabase or apply the SQL proposal.
- Chat 10 Speech PostgreSQL acceptance bank: CI run https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48554519660; **6 tests passed** on disposable PostgreSQL 16. These are direct SQL acceptance probes for a minimal test schema (concurrency, rollback, new-connection readback, cross-case UUID/reference rejection). They do not call or certify a production receipt writer.

These are separate contract checks, not additional production integrations. The Speech RPC proposal, PostgreSQL bank, SQLite writer lab, and follow-up consumer remain isolated and non-deployed.


## Production Speech writer readback boundary — added 2026-12-10

A separate read-only validator was added for the production Speech writer response:
- `sjm-executor/diagnostics/speech_production_receipt_readback.py`
- `sjm-executor/diagnostics/test_speech_production_receipt_readback.py`

This does not replace the original synthetic three-row consumer. It validates the exact response contract from the proposed Speech PostgreSQL writer: canonical reservation UUID, exact production Speech case/URL/role, site-confirmation origin, one POST, exact response/page identity, visible receipt marker/confirmation, employer reference and line, digests, and ordered attempt/receipt/recorded timestamps.

A valid writer readback returns `production_receipt_persisted=true`, but **always** returns `production_followup_allowed=false` with blocker `authenticated_gmail_identity_adapter_missing`. It does not read Gmail, infer sender identity, write storage, notify, or contact the portal. Extra fields (including applicant PII) are rejected.

This is a boundary adapter only. Its CI uses a synthetic writer-response fixture, not a live database or receipt. The durable writer itself is proposed and separately tested on branch `radar-speech-official-receipt-pg-proposal`; neither branch is deployed.


## Actual PostgreSQL Speech writer → Chat 8 validator integration

The Speech writer proposal branch now checks out this Chat 8 validator at commit `e557c76df4a9bf29ea24a2903daaf0453834e7d9` and runs a cross-branch integration test against disposable PostgreSQL 16.

- Writer branch workflow: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48675730864
- Writer branch tested commit: `3cf0f0dd6f7ea994883aa09c7389acff89dabbb3`
- Chat 8 validator pinned commit: `e557c76df4a9bf29ea24a2903daaf0453834e7d9`
- The actual PostgreSQL writer RPC creates the synthetic receipt, returns its durable readback, and that exact response is passed to `validate_production_speech_receipt_readback()`.
- The boundary confirms the exact UUID/case/URL/reference/digests and rejects a tampered reference.
- The validator reports a persisted receipt but keeps production follow-up closed pending authenticated Gmail identity.
- The cross-boundary command passed 17 tests (15 PostgreSQL regressions rerun + 2 writer-to-Chat-8 tests).

Separate Chat 8 validator CI: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48675499085 — 14/14 tests passed.

This proves the proposed code-to-code contract on synthetic data and an ephemeral database only. It does not mean the writer is deployed, the production case has a reservation/receipt, or Gmail follow-up is enabled.


## Full Speech reservation-to-receipt chain — 2026-12-11

A new isolated CI run now verifies the upstream Speech reservation bridge, the durable PostgreSQL receipt writer proposal, and this Chat 8 production readback validator in one synthetic chain.

- Workflow: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48677612222
- Writer branch commit: `57c273581f50525be604db5af389cc6beef583a9`
- Chat 8 validator pinned at: `e557c76df4a9bf29ea24a2903daaf0453834e7d9`
- Full chain: 2/2 tests passed. The exact claim reservation created by the mock Speech core is passed to the writer; the writer's committed readback is passed directly to this validator.
- The final state is `receipt_verified`, with one claim, one summary receipt and one append-only Speech evidence row in disposable PostgreSQL 16.
- A readiness-failure fixture creates no reservation, receipt or evidence.
- The readback remains `production_followup_allowed=false`; no authenticated Gmail identity is inferred.

The workflow also reruns the 15 writer PostgreSQL tests and the 2 writer-to-Chat-8 boundary tests. It type-checks both Speech Edge Function proposals with Deno. This is synthetic CI evidence only: no production claim, receipt, portal action, Gmail read, deployment or permission change occurred.
