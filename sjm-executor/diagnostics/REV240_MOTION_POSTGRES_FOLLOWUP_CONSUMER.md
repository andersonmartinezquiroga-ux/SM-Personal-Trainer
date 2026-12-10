# REV240 — Chat 8 Motion PostgreSQL follow-up consumer

**Working branch:** \`rev240-chat8-persisted-followup-consumer\`  
**Motion writer source pinned:** \`464316338e5436c22fb58ea7a1813b3dda152ab3\`  
**Consumer implementation:** \`sjm-executor/diagnostics/rev240_motion_postgres_followup_consumer.py\`  
**Integration test:** \`sjm-executor/diagnostics/test_rev240_motion_postgres_followup_consumer.py\`  
**CI run:** https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48569357695  
**Disposition:** MOTION_PG_WRITER_TO_CONSUMER_PASS / REAL_GMAIL_AUTH_BLOCKED / PRODUCTION_HANDOFF_BLOCKED

## Contract separation

This Motion consumer is separate from the Speech/SQLite consumer in \`rev240_persisted_followup_consumer.py\`.

- Speech uses the synthetic Speech fixture, a file-backed SQLite test lab, and a three-row readback.
- Motion uses the exact Motion case, URL, role, claim UUID, site-confirmation reference, and the flattened JSONB response returned by the PostgreSQL RPC.

The consumer explicitly rejects the Speech three-row shape. It does not translate or reuse the Speech UUID, case, URL, reference, receipt, or sender identity.

## Exact Motion writer contract

The consumer is pinned to the Chat 10 writer source commit \`464316338e5436c22fb58ea7a1813b3dda152ab3\`:

- Contract: \`sjm_official_receipt_writer_v1\`
- Case: \`radar:commercial:ingresos-ypai-motion-performer-co-20261124\`
- URL: \`https://freelancer.ypai.ai/jobs/openings/motion-performer-co\`
- Role: \`Motion and Gesture Performer\`
- Synthetic CI claim UUID: \`00000000-0000-4000-8000-000000000123\`
- Synthetic CI employer reference: \`YPAI-CI-SYNTH-1234\`
- Receipt origin: \`site_confirmation\`
- Portal confirmation: \`Application received\` plus the exact Motion role confirmation.

The consumer requires the exact JSONB response schema from the RPC, including \`recorded=true\`, \`readback_verified=true\`, \`claim_state=receipt_verified\`, the exact UUID/case/URL/role/reference, the one-POST constraint, the exact endpoint and confirmation, well-formed evidence/payload digests, and valid ordered timestamps.

The PostgreSQL RPC verifies the persisted receipt/evidence rows and payload digest inside its transaction before returning \`readback_verified=true\`. The consumer does not implement a second writer, HMAC verifier, database connection, SQL query, or independent digest-writer path. It validates the response schema and relies on the pinned writer's explicit readback contract.

## Consumer boundary

The consumer:
1. Validates the exact flattened Motion PostgreSQL writer response.
2. Requires a typed adapter identity bound to the exact provider message ID, thread ID, sender, received timestamp, and body SHA-256.
3. Requires the trusted synthetic adapter/provider identity and sender for this fixture.
4. Uses only newly authored message text, excluding recognized quoted/forwarded sections and free-form headers.
5. Requires exactly one reply reference and exactly one recognized reply type.
6. Requires the reply reference to equal the exact persisted Motion writer reference.
7. Requires the reply timestamp to be later than the persisted receipt.
8. Returns a read-only synthetic follow-up decision with \`production_followup_allowed=false\`.

It creates no receipt, audit, follow-up, outbox, notification, portal request, or external effect.

## PostgreSQL integration test

The workflow checks out the exact Chat 10 Motion writer commit above and starts a disposable PostgreSQL 16 service in GitHub Actions.

The single writer-to-consumer integration probe:
1. Applies the pinned writer migration to the ephemeral PostgreSQL service using the existing Chat 10 test class.
2. Resets only the synthetic Motion case in that ephemeral database.
3. Calls the existing \`make_payload()\` and \`call_writer()\` test helpers once with their synthetic token and fixture.
4. Passes the actual JSONB result returned by the PostgreSQL RPC directly to the Chat 8 Motion consumer.
5. Supplies a separate synthetic reply and synthetic typed identity adapter.
6. Asserts exact claim/case/URL/reference binding and zero consumer side effects.

This is a real code-to-code integration test against the pinned PostgreSQL function, not a copied JSON readback fixture. It is not a production database test, a real Gmail message, a real employer reply, or a real application submission. It does not rerun the full Chat 10 PostgreSQL suite or any HMAC harness.

### Exact CI result

- Workflow: REV240 Motion PostgreSQL writer -> Chat 8 follow-up consumer
- PostgreSQL: 16.16 ephemeral CI service
- Python: 3.11
- PostgreSQL driver: \`psycopg[binary]==3.3.10\`
- Python compile: PASS
- Unit and integration tests: PASS

    Ran 27 tests in 0.292s

    OK

Final run: https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48569777926

## Production blockers — deliberately fail closed

The active Motion case already has a separate \`verified_employer_email\` receipt. Its exact Gmail evidence and read-only adapter are documented in \`REV240_MOTION_EXISTING_EMAIL_RECEIPT.md\`. The site-confirmation writer below is not the correct path for that existing receipt.

1. **Gmail identity:** the connected Gmail message contract exposes message metadata and content but no structured sender-authentication result bound to the exact message. The production adapter therefore rejects with \`gmail_connector_has_no_message_bound_authenticated_identity\`. Raw MIME (including an untrusted Authentication-Results-looking header), the From header, reply recipients, subject text, or a caller-supplied \`verified=true\` field are not accepted as authentication.
2. **Existing Motion case state:** the isolated writer branch's documentation reports that the active Motion case already has a verified employer-email receipt and no submission-claim row. The site-confirmation writer requires an exact reserved claim and refuses to create a second receipt. No attempt was made to bypass that boundary.
3. **Writer deployment:** the Motion SQL migration and private Edge Function are still isolated proposals according to the writer branch documentation. They have not been applied/deployed by this work.

The synthetic adapter and CI identity are test doubles only. Production follow-up remains disabled.

## Safety boundary

No real Gmail mailbox search/read, live Supabase query, portal access, submission, external message, deployment, production schema mutation, secret change, permission change, schedule change, main-branch change, or global continuity checkpoint was performed.
