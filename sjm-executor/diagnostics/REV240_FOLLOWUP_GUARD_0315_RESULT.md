# REV240 — Chat 8 follow-up guard · Ronda 03:15

**Base audit:** `2a739b26e8faa90eee7f201b1aa8bc55c72573bd`  
**Working branch:** `rev240-chat8-followup-0315`  
**Fixture:** `SJM-REV240-YPAI-SPEECH-001`  
**Disposition:** `FAIL_CLOSED_TESTS_PASS / POSITIVE_LINK_BLOCKED_NO_PRODUCER`

## Scope

Prepared a minimal, isolated fail-closed guard lab for the Block 4 follow-up step only. No production function, table, view, trigger, cron, permission, deployment, or branch outside this working branch was changed.

No Gmail mailbox was opened, searched, or read. No portal was contacted. No external submission or alert was sent or queued. No continuity checkpoint was created or updated.

## Actual Block 4 source inspected

The exact existing function definitions were copied read-only from `sjm_ops` into:

- `REV240_BLOCK4_REAL_FUNCTIONS_SNAPSHOT_20261210.sql`

Snapshot SHA: `c75210258e2dd819195b9df4e0c3389f17e6b565`

Four source-contract checks passed:

1. The real reply registrar `c360_register_verified_gmail_reply_v1` has no application-URL, employer-reference, or message-body input.
2. The real proof predicate `radar_mundial_followup_proof_v1` has no employer-reference, quoted-only, classification, or candidate-count gate.
3. The real binder `radar_mundial_bind_verified_followup_v1` has no trusted-producer event join.
4. The real registrar stores a free-text evidence note, not structured message evidence.

The inspected database function inventory contained no separate verified Gmail-reply ingestion/parser producer. The relevant event tables also had no triggers. Chat 9's Speech module is a pre-attempt authorization harness; Chat 10's pinned writer creates only the synthetic portal receipt. Neither produces a later employer reply.

## Minimal change prepared

Added `test_rev240_followup_fail_closed.py`, a local-only guard contract:

- Caller-supplied booleans, classification, reference, and message text are never treated as proof.
- The only lookup key accepted is an opaque trusted-producer event ID.
- The local trusted-producer table has no writer and is intentionally empty because the real producer is absent.
- No follow-up evidence or notification can be created without that producer boundary.
- The lab does not implement a fake producer, fake signature, or positive callback.

This is a test-only guard, not a production migration and not a claim that the existing PL/pgSQL functions have been repaired.

## Executed disposable-base tests

Command:

```bash
python3 -m unittest -v test_rev240_followup_fail_closed.py
```

Result: **10/10 passed**.

The disposable SQLite database was removed after each test. It contained the pinned synthetic Speech receipt only:

- Case: `radar240:synthetic:ypai-speech:shared-001`
- URL: `https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co`
- Reference: `SPEECH-SYNTH-REF-001`
- Receipt origin: `synthetic_fixture`
- Receipt time: `2026-12-09T22:10:30+00:00`

Tested fail-closed cases:

- Exact-looking later reply, but no trusted producer record.
- Missing reference.
- Foreign reference.
- Reference appearing only in quoted text.
- Multiple candidates.
- Uncertain classification.
- Different case.
- Different URL.
- Caller boolean alone.

Every case remained unlinked. Final counts in every test:

| Local table | Rows |
|---|---:|
| Synthetic official receipt | 1 |
| Trusted reply producer events | 0 |
| Follow-up evidence | 0 |
| Notification outbox | 0 |

The exact-looking candidate was also rejected. **No positive match test was run** because the verified structured-reply producer does not exist in the inspected implementation. Creating a positive producer record in the test would fabricate the evidence the task expressly forbids.

## Runtime limitation

This environment has no local `psql`, `postgres`, `initdb`, or Docker runtime. Therefore the copied PL/pgSQL functions were preserved and statically inspected, not executed. The 10 executed tests validate the disposable SQLite fail-closed guard only; they are not represented as PostgreSQL function integration tests.

A true positive test requires the missing trusted producer to independently obtain and attest a later message, separate authored text from quoted history, identify exactly one employer reference, classify the reply unequivocally, and issue a structured producer event. Until then the only safe result is no link and no alert.

## Isolation verification

- Working branch only: `rev240-chat8-followup-0315`.
- Base audit commit retained as ancestor.
- No write to `main`, the approved Chat 8 base branch, Chat 9, or Chat 10.
- No production SQL execution or table update.
- No notification function invoked.
- No deployment or permission change.
- No continuity checkpoint write.

**Final status:** guard and negative tests committed; positive follow-up linking remains blocked on the missing trusted reply producer. Do not mark Block 4 follow-up complete.
