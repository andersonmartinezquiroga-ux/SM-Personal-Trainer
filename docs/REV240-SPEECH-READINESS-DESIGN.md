# REV240 — Speech read-only readiness bridge design

**Status:** design and offline contract tests only. Not wired to Supabase or the executor.

## Exact identities

Production Speech case:
- `case_key`: `radar3:employment:ypai-conversational-speech-contributor-co-20261125`
- `official_url`: `https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co`

The shared offline fixture is a different identity:
- `fixture_id`: `SJM-REV240-YPAI-SPEECH-001`
- `case_key`: `radar240:synthetic:ypai-speech:shared-001`
- It must never be accepted as a production case.

Motion is also a different case and URL and must remain on its existing guard.

## Read-only database inspection findings

Inspected current function definitions, function volatility/security mode, ACLs, and relevant table constraints using read-only catalog queries only.

1. `sjm_ops.radar_ypai_speech_readiness_core_v1(text)` exists. It is `STABLE`, `SECURITY INVOKER`, and reads the exact production Speech case, hold/pause state, duplicates/receipts/claims, eligibility and zero-cost evidence, current form inspection, case-specific approvals, identity digest, and recent owner-reviewed form evidence. It returns `reserved=false` and `external_submission=false`.
2. `sjm_ops.radar_ypai_speech_claim_core_v1(text)` is a separate `VOLATILE` function. It calls the readiness core and can insert into `application_submission_claims_v1`. It is expressly excluded from a readiness bridge.
3. No `public.sjm_c360_speech_readiness_bridge_v1` was found. Existing public Motion readiness wrappers are restricted to `service_role`.
4. The Speech readiness core currently has EXECUTE for `postgres` only. `service_role`, `authenticated`, and `anon` do not have EXECUTE. No grant or wrapper was created.
5. The generic submission gate is not a Speech substitute: its URL allowlist does not include the Speech URL. Do not widen that allowlist.
6. **Speech consent scope is explicit in its own core:** `radar_ypai_speech_readiness_core_v1` requires fresh `submit_application` plus `accept_application_privacy`; its owner-review record must also say `application_privacy_only=true`. This is not an unresolved mismatch. The generic `safe_application_submission_gate_v1` is not a Speech gate: its exact URL allowlist excludes the Speech URL and returns `case_or_url_not_verified` before evaluating its own consent branch. Its `accept_contributor_terms` rule applies only to that gate's separately allowlisted roles. Do not reuse or widen that generic gate for Speech.
7. The owner-review path is bound to the exact Speech case/URL and applicant identity digest. It requires a fresh authenticated-session form review; the special public-form-without-login constraint is Motion-only.
8. The current `sjm-executor/submit_ypai.py` runner does not allowlist the Speech slug. Its `validate_role_request` and `role_url` reject unknown roles, and its final submit-endpoint guard is Motion-only. Keep Speech out of this Motion submission runner until a separately reviewed Speech-specific executor path exists.

## Proposed bridge contract

Request (server-to-server only; no raw name/email):
```json
{
  "contract": "SJM-REV240-SPEECH-READINESS/1",
  "case_key": "radar3:employment:ypai-conversational-speech-contributor-co-20261125",
  "official_url": "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co",
  "identity_digest": "<64 lowercase hexadecimal characters>"
}
```

The server wrapper must pin the case key and URL itself, validate the digest shape, call only `sjm_ops.radar_ypai_speech_readiness_core_v1(identity_digest)`, and return the exact envelope consumed by `speech_readiness_contract.py`:

```json
{
  "contract": "SJM-REV240-SPEECH-READINESS/1",
  "source_function": "sjm_ops.radar_ypai_speech_readiness_core_v1",
  "read_only": true,
  "reservation_performed": false,
  "external_submission": false,
  "readiness": {
    "case_key": "radar3:employment:ypai-conversational-speech-contributor-co-20261125",
    "official_url": "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co",
    "safe_to_submit": false,
    "reserved": false,
    "external_submission": false
  }
}
```

The sample `readiness` object is abbreviated; the bridge must return every boolean field required by the validator. A positive validator result means only `preflight_passed_no_reservation`. It never permits a claim or submit. The separate claim core is not called.

## Explicit blockers before production wiring

- A callable, narrowly scoped server-to-server wrapper does not currently exist.
- The private core's current ACL does not permit `service_role` execution. Resolving this requires a deliberate database/API permission review; this change does not make it.
- Preserve the Speech-specific consent scope already encoded in the core: `submit_application` plus `accept_application_privacy`; do not substitute `accept_contributor_terms` from the unrelated generic gate.
- A Speech-specific executor path has not been implemented; the existing Motion runner intentionally rejects the Speech slug.
- Preserve the exact production case/URL binding, zero-cost check, current form/identity review, hold/pause, duplicate checks, and fail-closed behavior.
- Do not use the synthetic fixture identity for a live case.
- Do not call the claim core from the preflight path.

## Verification scope

`test_speech_readiness_contract.py` uses only synthetic JSON responses. It verifies identity pinning, Motion/Speech/fixture cross-wire rejection, required boolean semantics, read-only envelope assertions, and fail-closed behavior. `test_submit_ypai.py` additionally verifies that the existing Motion runner rejects the Speech slug at role, URL, and submit-endpoint guards. CI does **not** execute the Supabase core or prove the database returns a positive result.

No Supabase changes, grants, allowlist changes, receipt-writer changes, browser/portal requests, submissions, or deployments are part of this design.
