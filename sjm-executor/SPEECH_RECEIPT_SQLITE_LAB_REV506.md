# REV506 — YPAI Speech transactional receipt lab

## Scope and exact shared fixture

Local/in-memory test bench only. No production route, API endpoint, deployment, Supabase access, permission change, browser session, external POST, or filesystem database is created.

The only business fixture used is the byte-identical synthetic contract created by Chat 8 on branch `rev240-chat8-shared-speech-fixture`, pinned in this branch at `sjm-executor/fixtures/rev240_ypai_speech_shared.json`:

- Fixture ID: `SJM-REV240-YPAI-SPEECH-001`
- Fixture SHA-256: `fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639`
- Case: `radar240:synthetic:ypai-speech:shared-001`
- Role: `Conversational Speech Contributor`
- URL: `https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co`
- Fixture mode: `synthetic_offline_only`; network access false; submit allowed false.
- The shared JSON has no claim UUID. The lab therefore derives a separate deterministic local-only reservation UUIDv5 from `urn:sjm:rev240:ypai-speech:shared-001`: `c4c1b396-2d9b-58ca-9215-31871995bec6`. This is not an employer claim ID and is not a real reservation.

The employer reference values `SPEECH-SYNTH-REF-001` and `SPEECH-SYNTH-REF-002` are invented test strings, not YPAI-issued references and not evidence of a real application. No name, email, phone, CV, owner identity, Video case, or Motion case is read or used.

## Transactional writer

`speech_receipt_sqlite_lab.py` is a test-only SQLite writer. It accepts only the exact fixture ID/digest, case, URL, role and local reservation UUID above, and opens SQLite `:memory:` only. It has no network, Supabase, filesystem, HTTP or production integration.

Within `BEGIN IMMEDIATE`, it:
1. Selects and locks the reservation by the exact `claim_id + case_key + application_url` tuple, after checking the shared fixture ID and digest.
2. Verifies the injected synthetic evidence signature and exact reservation fields.
3. Rejects non-2xx, any POST count other than one, false/tampered text, an attempt before reservation, a receipt not strictly after the attempt, an absent marker, or a missing/contradictory reference.
4. Inserts the receipt and append-only audit row, then transitions only that reservation to `receipt_verified`.
5. Reads the reservation, receipt and audit back by the exact identity, compares fixture ID/digest and every receipt field, verifies the audit timestamp is not earlier than the receipt, and commits only after exact readback. Any exception rolls back all writes.

An identical signed replay returns the existing receipt and audit without creating duplicates. A changed reference or evidence payload conflicts with the existing receipt. SQL triggers reject UPDATE/DELETE on receipt and audit rows. The failure-injection subclass raises after the receipt insert and before the audit insert to prove the whole transaction rolls back.

The HMAC secret exists only in the local synthetic test file. It is not an application credential and must never be reused by a server. A real server writer still requires separate server authorization and a reviewed production implementation; this branch does not provide it.

## New isolated test evidence

Run only:

```bash
python -m unittest -v test_speech_receipt_sqlite_lab.py
python -m py_compile speech_receipt_sqlite_lab.py test_speech_receipt_sqlite_lab.py
```

Twelve new local tests passed:
- pinned shared fixture file matches the published SHA-256 and offline-only flags;
- atomic receipt + audit + state transition and exact readback;
- identical retry idempotency without duplicate audit;
- injected write error leaves receipt/audit/state unchanged;
- contradictory reference rejected;
- forged/tampered evidence rejected;
- receipt timestamp before attempt rejected;
- wrong fixture digest cannot reserve this fixture;
- wrong UUID cannot reserve this fixture;
- wrong URL cannot select its reservation;
- changed reference after a successful write conflicts without overwriting;
- receipt and audit rows reject UPDATE/DELETE after commit.

The earlier approved simulated-send test was not rerun. These tests do not send an application and do not establish that YPAI received anything.
