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

Request (server-to-server RPC only; no raw name/email and no client-supplied case URL):

- RPC: `public.sjm_c360_speech_readiness_bridge_v1`
- Parameters:
```json
{
  "p_secret": "<Vault-backed server-only token>",
  "p_identity_digest": "<64 lowercase hexadecimal characters from the authenticated owner-review workflow>"
}
```

The SQL proposal accepts exactly these two parameters. The production case key and official URL are constants inside the existing database core; the caller must not be allowed to substitute another case. The identity digest is passed through from the trusted owner-review workflow. The client must not invent a digest algorithm or derive it from raw name/email.

The server wrapper must pin the case key and URL itself, validate the digest shape, call only `sjm_ops.radar_ypai_speech_readiness_core_v1(identity_digest)`, and return the exact envelope consumed by `speech_readiness_contract.py`:

```json
{
  "contract": "SJM-REV240-SPEECH-READINESS/1",
  "source_function": "sjm_ops.radar_ypai_speech_readiness_core_v1",
  "authorized": true,
  "read_only": true,
  "reservation_performed": false,
  "external_submission": false,
  "claim_allowed": false,
  "submit_allowed": false,
  "readiness": {
    "case_key": "radar3:employment:ypai-conversational-speech-contributor-co-20261125",
    "official_url": "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co",
    "safe_to_submit": false,
    "reserved": false,
    "external_submission": false
  }
}
```

The sample is an illustrative blocked envelope (`safe_to_submit=false`), not a live readiness result. The bridge must also return the explicit false `claim_allowed` and `submit_allowed` fields shown above, plus every boolean field required by the validator. A positive validator result means only `preflight_passed_no_reservation`; it never permits a claim or submit. The separate claim core is not called.


## Server-to-server wrapper proposal (not applied)

The inspected Motion implementation uses a STABLE SECURITY DEFINER private function to validate the existing Vault-backed server secret, then an exposed SECURITY INVOKER RPC wrapper. The Speech proposal mirrors that pattern without granting service_role direct access to the existing Speech core.

- Private helper: sjm_ops.c360_speech_readiness_for_executor_v1(text,text).
- Public RPC: public.sjm_c360_speech_readiness_bridge_v1(text,text).
- The helper checks the existing Vault secret by SHA-256 comparison and requires a lowercase 64-character identity digest.
- It calls only sjm_ops.radar_ypai_speech_readiness_core_v1(p_identity_digest).
- The response includes authorized=true only after server-secret validation; the Python consumer now fails closed if authorized is absent or not the literal boolean true.
- The public RPC and private helper are proposed for service_role only. No access is granted to anon or authenticated.
- The proposal contains no claim call, DML, receipt-writer call, browser call, or submission.

The exact SQL is stored at docs/proposals/REV240-SPEECH-READINESS-BRIDGE.sql.proposal. It is not under a migration directory, is not applied, and is not deployable through the current branch's workflow. The two service_role grants are proposed ACL changes and require separate authorization/security review. The current production ACL remains unchanged.

The static tests inspect this proposal's security properties only. They do not execute it against PostgreSQL or prove Vault/function behavior.

## Isolated server-side RPC adapter

sjm-executor/speech_readiness_client.py is a small adapter around an injected one-shot server RPC callable. make_supabase_rpc_call_once(server_supabase_client) adapts an already initialized server-only supabase-py client and allowlists exactly the Speech RPC and its two parameters. It:
- invokes only sjm_c360_speech_readiness_bridge_v1;
- sends only p_secret and p_identity_digest;
- validates the exact production Speech envelope;
- fails closed and never retries an ambiguous call;
- returns no claim or submission permission.

It does not create a Supabase client, hold API keys, open a socket, add a public HTTP route, or run in a browser/mobile app. The injected callable must be supplied only by a secured backend component using a server-only Supabase client. No live call is enabled by this isolated module.

The digest must be supplied by the authenticated owner-review path. The module intentionally does not compute it from name/email because the exact production digest-generation contract has not been independently verified. This adapter does not satisfy the pending owner-review or metadata-completeness requirements and does not authorize a claim or application.

## Explicit blockers before production wiring

- A callable, narrowly scoped server-to-server wrapper does not currently exist; only an un-applied SQL proposal exists.
- The private core's current ACL does not permit `service_role` execution. The proposal avoids granting direct core access but would introduce two narrowly scoped `service_role` grants; those ACL changes require explicit security approval and have not been made. A read-only catalog check confirms `service_role` already has `USAGE` on `sjm_ops`; no additional schema-level grant is needed.
- Preserve the Speech-specific consent scope already encoded in the core: `submit_application` plus `accept_application_privacy`; do not substitute `accept_contributor_terms` from the unrelated generic gate.
- A Speech-specific executor path has not been implemented; the existing Motion runner intentionally rejects the Speech slug.
- Preserve the exact production case/URL binding, zero-cost check, current form/identity review, hold/pause, duplicate checks, and fail-closed behavior.
- Do not use the synthetic fixture identity for a live case.
- Do not call the claim core from the preflight path.


## Ephemeral PostgreSQL verification

The isolated CI now starts a fresh PostgreSQL 17 service, creates synthetic roles and a mock Speech readiness core, then executes the proposal SQL only inside that disposable database. It verifies the Vault-secret check, valid/invalid identity handling, service_role-only bridge access, no direct service_role access to the private core, SECURITY DEFINER/INVOKER modes, and that the Python validator accepts only the read-only envelope. No production Supabase connection or credentials are used. The mock core does not prove the live Speech core's data readiness; it verifies the wrapper/ACL contract against PostgreSQL.


## Read-only live gate snapshot

Read-only count queries against the exact production Speech case found:
- current verified free-participation/no-upfront-fee proof: 1;
- current conflicting or incomplete fee proofs: 0;
- owner-review rows: 0;
- fresh complete owner reviews: 0;
- fresh verified final-form preflights: 0;
- fresh unconsumed case-specific consent approvals: 0.

The real read-only readiness core was also called with an all-zero synthetic digest (not an applicant digest). It returned: case valid=true, hold/pause=false, duplicate/claim=false, zero-cost=true, fresh-form=true, but eligibility=false and fresh-permissions=false; identity match, existing profile, role deduplication and privacy-only owner review were all false. Overall safe_to_submit=false. This call did not reserve anything.

The active evidence row confirms Colombia and remote support, and a free path with no mandatory upfront fee. It leaves spanish_language_supported, existing_account_confirmed and existing_account_incomplete null; profile_published_verified and owner_login_verified are false. The six recorded Station 5 eligibility events all failed; the latest diagnostic was SPANISH_LANGUAGE_NOT_VERIFIED. The eligibility helper requires a passing Station 5 event after the evidence timestamp, so the current eligibility flag correctly remains false.

The official [Conversational Speech Contributor listing](https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co) asks for native or near-native command of the speaker's language and says invitations depend on when YPAI needs that language; it does not explicitly confirm Spanish project availability. Do not convert the phrase "your own language" into a Spanish-availability proof.

This is why the client adapter remains unconnected and why the live readiness result must not be described as approved. No applicant identity digest or raw personal fields were retrieved in these checks. The owner-review, authenticated final-form review, language eligibility and two required consent records remain genuine blockers.

## Verification scope

`test_speech_readiness_contract.py` uses only synthetic JSON responses. It verifies identity pinning, Motion/Speech/fixture cross-wire rejection, required boolean semantics, explicit executor authentication, and explicit false claim/submit permission flags. `test_speech_readiness_client.py` tests the one-shot adapter and supabase-py adapter with fake clients and no network, including exact RPC allowlisting, one-call behavior, and fail-closed errors. `test_submit_ypai.py` verifies that the existing Motion runner rejects the Speech slug at role, URL, and submit-endpoint guards. `test_speech_bridge_proposal.py` statically checks the un-applied SQL proposal for secret validation, role scoping, read-only behavior, and absence of claim/DML calls. CI executes the proposal SQL against a disposable PostgreSQL 17 database with a synthetic Vault table and mock readiness core. It does **not** execute the production Supabase core, access production Vault, or prove live-case readiness.

No Supabase changes, grants, allowlist changes, receipt-writer changes, browser/portal requests, submissions, or deployments are part of this design.
