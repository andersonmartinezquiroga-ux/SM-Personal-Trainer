-- REV240 read-only contract for the deployed official receipt follow-up.
-- PROPOSAL ONLY: do not execute against production until a dedicated least-
-- privilege read identity/RPC is approved. This file changes no roles, grants,
-- policies, schema, data, or application state.
--
-- psql invocation requires explicit values:
--   psql "$SJM_READONLY_DATABASE_URL" \
--     -v case_key='EXACT_CASE_KEY' \
--     -v application_url='EXACT_APPLICATION_URL' \
--     -v gmail_message_id='EXACT_PROVIDER_MESSAGE_ID' \
--     -f REV240_READONLY_RECEIPT_FOLLOWUP_READBACK.sql
--
-- The message ID must come from the approved case workflow. Never use a broad
-- mailbox search or an inferred/placeholder message ID for this readback.
-- The intended caller is a dedicated read-only runtime identity, not postgres.

\set ON_ERROR_STOP on

-- 1. Exactly one submission claim for the exact case + application URL.
SELECT
    claim_id::text AS claim_id,
    case_key,
    application_url,
    claimed_at,
    state
FROM sjm_ops.application_submission_claims_v1
WHERE case_key = :'case_key'
  AND application_url = :'application_url';

-- 2. Exactly one persisted official receipt for the same exact case + URL.
SELECT
    case_key,
    application_url,
    role_label,
    receipt_origin,
    employer_reference,
    received_at,
    recorded_at
FROM sjm_ops.official_application_receipts_v1
WHERE case_key = :'case_key'
  AND application_url = :'application_url';

-- 3. Exactly one persisted receipt-evidence row bound to the exact claim.
SELECT
    e.claim_id::text AS claim_id,
    e.case_key,
    e.application_url,
    e.role_label,
    e.receipt_origin,
    e.employer_reference,
    e.employer_reference_line,
    e.attempt_started_at,
    e.received_at,
    e.portal_response_url,
    e.portal_response_method,
    e.portal_page_url,
    e.portal_page_origin,
    e.portal_http_status,
    e.outgoing_post_count,
    e.receipt_marker,
    e.confirmation_text,
    e.receipt_evidence_sha256,
    e.payload_sha256,
    e.recorded_at
FROM sjm_ops.official_application_receipt_evidence_v1 AS e
JOIN sjm_ops.application_submission_claims_v1 AS c
  ON c.claim_id = e.claim_id
 AND c.case_key = e.case_key
 AND c.application_url = e.application_url
WHERE e.case_key = :'case_key'
  AND e.application_url = :'application_url';

-- 4. Read-only dedupe evidence: every event for this case plus any occurrence
--    of this exact Gmail message ID (including a cross-case collision).
--    evidence_note is intentionally excluded because it may contain free text.
SELECT
    ev.gmail_message_id,
    ev.case_key,
    COALESCE(f.application_url, c.application_url) AS application_url,
    ev.event_kind,
    ev.received_at,
    ev.recorded_at
FROM sjm_ops.c360_radar_email_events_v1 AS ev
LEFT JOIN sjm_ops.application_submission_claims_v1 AS c
  ON c.case_key = ev.case_key
LEFT JOIN sjm_ops.radar_mundial_followup_evidence_v1 AS f
  ON f.email_event_id = ev.id
WHERE ev.case_key = :'case_key'
   OR ev.gmail_message_id = :'gmail_message_id'
ORDER BY ev.id;
