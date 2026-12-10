# REV240 — Block 4 follow-up step audit

**Run:** Chat 8 · Ronda 02:15  
**Base:** approved revision 518  
**Base commit:** `f7dea3f80d7776d27616b28c69a8872aacbf545d`  
**Isolated branch:** `rev240-chat8-followup-audit-02-15`  
**Outcome:** `BLOCKED_INTERFACE_GAP` (read-only source/schema audit; not a runtime pass)

## Scope and non-actions

This audit covers only the new follow-up/linking step. It does not rerun the Chat 10 SQLite writer, receipt persistence, or second-process recovery.

No Gmail mailbox was opened or searched. No follow-up function, trigger, cron, or notification worker was invoked. No business/application rows were inserted or updated. No deployment, external request, submission, permission change, or production code change was made.

The database inspection was limited to function definitions, table columns/constraints, view definition, trigger metadata, and function ACL metadata.

## Existing Block 4 interfaces inspected

### 1. Reply registration

`sjm_ops.c360_register_verified_gmail_reply_v1(`  
`p_case_key text,`  
`p_gmail_message_id text,`  
`p_received_at timestamptz,`  
`p_kind text,`  
`p_evidence_note text`  
`)`

Observed contract:

- Validates `case_key` against `^radar[1-6]:`.
- Accepts `kind` only as `human_reply` or `delivery_failure`.
- Accepts `evidence_note` as free text (16–500 characters).
- Does **not** accept an application URL or employer reference.
- Does not parse a message body, validate sender/subject, or classify ambiguous language.
- Writes an event and may update a case status. It is `SECURITY DEFINER`, so it was not called in this audit.

### 2. Exact follow-up proof

`sjm_ops.radar_mundial_followup_proof_v1(p_case, p_url, p_reply_id, p_reply_at)`

The existing predicate does check:

- Exact event `case_key = p_case`.
- Exact `gmail_message_id = p_reply_id`.
- Exact `received_at = p_reply_at`.
- `event_kind = 'human_reply'`.
- A conflict check rejecting the same message ID when it is associated with another case.
- Receipt identity for the exact case and URL, with the receipt earlier than the reply.

**Missing:** no `employer_reference` parameter or comparison; no reference extracted from or matched against the reply evidence; no ambiguity classifier.

### 3. Follow-up binder

`sjm_ops.radar_mundial_bind_verified_followup_v1()`

- Has no case-scoped or fixture-scoped arguments.
- Scans `c360_radar_email_events_v1` and `official_application_receipts_v1`.
- Selects the latest eligible receipt for the same case and passes its URL, reply ID and timestamp to the proof predicate.
- Inserts into `radar_mundial_followup_evidence_v1`.
- The evidence table stores event ID, case, URL, receipt time and reply time; it has no employer-reference field.
- The function would process shared database rows and write follow-up evidence. It was **not invoked** because that would not be an isolated synthetic test.

## Synthetic isolation and notification boundary

The approved Speech fixture uses:

- Fixture: `SJM-REV240-YPAI-SPEECH-001`
- Case: `radar240:synthetic:ypai-speech:shared-001`
- URL: `https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co`
- UUID: `c4c1b396-2d9b-58ca-9215-31871995bec6`
- Synthetic SQLite receipt reference: `SPEECH-SYNTH-REF-001`

The existing production follow-up schema is incompatible with using that fixture as a real event:

1. `c360_radar_email_events_v1` has a check constraint requiring `case_key ~ '^radar[1-6]:'`; the Speech fixture's `radar240:` key does not satisfy it.
2. `official_application_receipts_v1` permits only `site_confirmation` or `verified_employer_email` receipt origins. `synthetic_fixture` is not accepted.
3. `receipt_followup_delivery_v1` is a view over `official_application_receipts_v1`, joined to the matching case and restricted to those real receipt origins.
4. `receipt_alert_tick_v1` inserts into `notifications_outbox` from that delivery view. The temporary SQLite fixture was not imported into any of these tables, and the alert function was not called.
5. The follow-up binder itself reports `external_followup_sent=false`; it does not enqueue notifications.

Therefore the Chat 8 synthetic receipt cannot be represented by this existing real-receipt view or used to create a real response/receipt alert through the inspected path. No alert was emitted.

## Findings matrix

| Requirement | Result | Evidence |
|---|---|---|
| Exact case + URL + reply ID + timestamp | Present in proof predicate | Source inspection |
| Reject a reply ID assigned to another case | Present | Explicit cross-case conflict predicate |
| Match exact employer reference | **Missing** | No input, stored follow-up field, or comparison |
| Reject ambiguous reply content | **Missing** | Free-text note; no classifier/parser |
| Use the synthetic `radar240:` case in real email-event table | Rejected by schema | Case-key CHECK constraint |
| Treat `synthetic_fixture` as a real official receipt | Rejected by schema | Receipt-origin CHECK constraint |
| Synthetic result enters official receipt alert view | No path from temporary SQLite | View reads only official receipt table and real origins |
| Send or queue an alert during this audit | Not executed | No function/trigger/cron invoked |

## Local static source-contract audit

An isolated local static audit of the exact inspected function predicates and schema/view contracts completed **8/8 source assertions**:

- Exact case/URL/reply-ID/time predicates present.
- Cross-case message-ID conflict rejection present.
- Employer-reference matcher absent (gap detected).
- Ambiguous-reply classifier absent (gap detected).
- The `radar240:` synthetic case fails the real event-table case-key constraint.
- `synthetic_fixture` is excluded from the official-receipt delivery view.
- The notification path reads the official-receipt delivery view.
- The follow-up binder itself has no notification-outbox write.

These are source/contract assertions only. They do not execute the PL/pgSQL functions or claim a successful reply-to-receipt link.

## Branch-isolation verification

At the start of this round, the approved Chat 8 branch head was `f7dea3f80d7776d27616b28c69a8872aacbf545d`; it remained unchanged. The new audit was committed only to `rev240-chat8-followup-audit-02-15`.

During final verification, GitHub reported that `main` had advanced from the previously observed `cef655eba1cbf6a4bcdbc682be358fe9af580b0f` to `95948231ba61b1d25d472d9a15697754488faa3c` via `github-actions[bot]`, with one commit updating only `sjm-control360/ESTADO.md` and `sjm-control360/public_results.json`. This round made no write to `main` or to any pre-existing Chat 7/9/10 branch.

## Test limitation and disposition

No local PostgreSQL server/runtime (`psql`, `postgres`, `initdb`, or Docker) was available for an isolated execution of the actual PL/pgSQL functions. No production function was called as a substitute. Consequently, this is a read-only source/schema contract audit, **not** a runtime test of the Block 4 binder.

**Disposition: do not mark the requested follow-up link as passed.** The current implementation can establish exact case/URL/message/time association, and it has a cross-case rejection predicate, but it cannot establish the exact employer reference or reject semantically ambiguous replies. A real implementation must add those inputs and checks to the actual registration/proof/binding path, plus isolated PostgreSQL tests, before this step can be approved. No callback or mock replacement was added.
