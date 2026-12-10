# REV496 — private official receipt writer contract

Status: contract implemented in the isolated branch only. No writer endpoint, SQL writer, migration, permission change, deployment, browser run, or external submission was made.

## Inventory verified before implementation

- The existing claim bridge is active and creates a one-time reservation.
- `application_submission_claims_v1` binds `claim_id`, `case_key`, `application_url`, `claimed_at`, and `state`; case, URL and UUID are unique.
- `official_application_receipts_v1` stores case, URL, role, origin, employer reference/Gmail ID, received time and recorded time.
- The receipt table has row-level security enabled, no policies were returned, and the inspected grants expose table privileges only to `postgres`.
- The existing receipt identity/queue functions are read-only. No SQL function containing an INSERT into `official_application_receipts_v1`, no trigger writer, and no private receipt Edge Function were found.
- Therefore the executor must not attempt direct table writes or treat a portal confirmation as an official stored receipt.

## Contract

Private server endpoint name reserved for future implementation: `sjm_c360_official_receipt_writer_v1`.

The caller sends no applicant name, email, CV or other profile data. Required payload:

- `claim_id`: exact UUID returned by the one-time reservation.
- `case_key`, `application_url`, `role_label`: exact server-side YPAI role mapping.
- `receipt_origin=site_confirmation`.
- `attempt_started_at`, `received_at`: timezone-aware timestamps; receipt must be strictly later than the attempt and reservation.
- `portal_http_status`: one 2xx response for the single exact POST.
- `outgoing_post_count=1`.
- `receipt_marker=Application received` and exact role-specific confirmation text.
- `employer_reference`: an actual reference visibly present in the official confirmation; never synthesize one.
- `receipt_evidence_sha256`: digest of the exact visible receipt text. A future writer must preserve this in an append-only evidence/audit record; the current official receipt table has no digest column.

The private writer must authenticate the existing executor identity server-side, keep the service-role key private, and in one database transaction:

1. Lock and verify the existing reservation by all three values: `claim_id + case_key + application_url`; confirm it is still an eligible reserved/manual-review claim and the attempt/receipt timestamps follow `claimed_at`.
2. Validate the exact role, portal origin, one successful POST, marker, employer reference and evidence digest.
3. Insert one row into `official_application_receipts_v1` without `ON CONFLICT DO UPDATE`.
4. Change only that exact claim to `receipt_verified`.
5. Persist the attempt timestamp, one-POST count, portal HTTP status, receipt marker and evidence digest in an append-only evidence/audit record; read both records back and return every request field unchanged plus `recorded=true`, `readback_verified=true`, and `claim_state=receipt_verified`.

Any mismatch, existing receipt, missing reference, write conflict or failed readback is a closed failure. The executor never repeats the employer POST. If the writer reply is lost, do not repeat the writer POST either; use a separately authorized read-only reconciliation by the exact claim/case/URL, otherwise retain `write_uncertain` and require manual review.

## Branch behavior

`submit_ypai.py` now calls `finalize_attempt` after the existing single attempt. The finalizer separates:
- `submitted`: portal outcome only;
- `official_receipt_recorded`: true only after exact private-writer readback;
- `ready_for_followup`: true only after the same readback.

The default transport deliberately raises `private_authorized_writer_not_deployed`; it performs no network request. Missing reference, unavailable writer, or ambiguous writer response keeps official storage/follow-up false and automatic retry disabled.

## Test boundary

Run only `test_official_receipt_writer_contract.py` for this change. It uses a fake pre-existing portal observation and injected in-memory writer responses; it does not open a browser, call HTTP, touch Supabase, create a real reservation or submit an application. The previously approved simulated-send test is not rerun.
