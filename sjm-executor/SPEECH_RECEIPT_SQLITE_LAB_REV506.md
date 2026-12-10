# REV506 — YPAI Speech transactional receipt lab

## Scope and fixture

Local/in-memory test bench only. No production route, API endpoint, deployment, Supabase access, permission change, browser session, external POST, or filesystem database is created.

The sole technical fixture is the synthetic YPAI Speech case shared by the Chat 8 adapter branch and the isolated Speech candidate test branch:

- Role: `Conversational Speech Contributor`
- Role slug: `conversational-speech-contributor-co`
- Case: `radar3:employment:ypai-conversational-speech-contributor-co-20261125`
- URL: `https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co`
- Synthetic reservation UUID: `abfd1dce-8e76-4389-8e78-9c42d8582a6f`

The employer reference values `SPEECH-SYNTH-REF-001` and `SPEECH-SYNTH-REF-002` are invented test strings, not YPAI-issued references and not evidence of a real application. The fixture contains no name, email, phone, CV, owner identity, Video case or Motion case.

## Transactional writer

`speech_receipt_sqlite_lab.py` is a test-only SQLite writer. It accepts only the exact case/URL/UUID/role above and opens SQLite `:memory:` only. It has no network, Supabase, filesystem, HTTP or production integration.

Within `BEGIN IMMEDIATE`, it:
1. Selects the reservation by the exact `claim_id + case_key + application_url` tuple.
2. Verifies the injected test evidence signature and exact reservation fields.
3. Rejects non-2xx, any POST count other than one, false/tampered text, an attempt before reservation, a receipt not strictly after the attempt, an absent marker, or a missing/contradictory reference.
4. Inserts the receipt and append-only audit row, then transitions only that reservation to `receipt_verified`.
5. Reads the reservation, receipt and audit back by the exact identity, compares their fields, verifies the audit timestamp is not earlier than the receipt, and commits only after exact readback. Any exception rolls back all writes.

An identical signed replay returns the existing receipt and audit without creating duplicates. A changed reference or evidence payload conflicts with the existing receipt. The failure-injection subclass raises after the receipt insert and before the audit insert to prove the whole transaction rolls back.

The HMAC secret exists only in the local synthetic test file. It is not an application credential and must never be reused by a server. A real server writer still requires separate server authorization and a reviewed production implementation; this branch does not provide it.

## New isolated test evidence

Run only:

```bash
python -m unittest -v test_speech_receipt_sqlite_lab.py
python -m py_compile speech_receipt_sqlite_lab.py test_speech_receipt_sqlite_lab.py
```

Ten new local tests passed:
- atomic receipt + audit + state transition and exact readback;
- identical retry idempotency without duplicate audit;
- injected write error leaves receipt/audit/state unchanged;
- contradictory reference rejected;
- forged/tampered evidence rejected;
- receipt timestamp before attempt rejected;
- wrong UUID cannot reserve this fixture;
- wrong URL cannot select its reservation;
- changed reference after a successful write conflicts without overwriting.
- receipt and audit rows reject UPDATE/DELETE after commit.

The earlier approved simulated-send test was not rerun. These tests do not send an application and do not establish that YPAI received anything.
