-- SYNTHETIC ONLY. This fixture is for the disposable PostgreSQL CI service.
-- Never execute against Supabase or any production database.
CREATE SCHEMA sjm_ops;

CREATE TABLE sjm_ops.application_submission_claims_v1 (
    case_key text PRIMARY KEY,
    application_url text NOT NULL UNIQUE,
    claim_id uuid NOT NULL UNIQUE,
    claimed_at timestamptz NOT NULL,
    state text NOT NULL
);

CREATE TABLE sjm_ops.official_application_receipts_v1 (
    application_url text PRIMARY KEY,
    case_key text NOT NULL UNIQUE,
    role_label text NOT NULL,
    receipt_origin text NOT NULL,
    gmail_message_id text,
    employer_reference text,
    received_at timestamptz NOT NULL,
    recorded_at timestamptz NOT NULL
);

CREATE TABLE sjm_ops.official_application_receipt_evidence_v1 (
    claim_id uuid PRIMARY KEY,
    case_key text NOT NULL,
    application_url text NOT NULL,
    role_label text NOT NULL,
    receipt_origin text NOT NULL,
    employer_reference text NOT NULL,
    employer_reference_line text NOT NULL,
    attempt_started_at timestamptz NOT NULL,
    received_at timestamptz NOT NULL,
    portal_response_url text NOT NULL,
    portal_response_method text NOT NULL,
    portal_page_url text NOT NULL,
    portal_page_origin text NOT NULL,
    portal_http_status integer NOT NULL,
    outgoing_post_count integer NOT NULL,
    receipt_marker text NOT NULL,
    confirmation_text text NOT NULL,
    receipt_evidence_sha256 text NOT NULL,
    payload_sha256 text NOT NULL,
    recorded_at timestamptz NOT NULL
);

CREATE TABLE sjm_ops.c360_radar_email_events_v1 (
    id bigint PRIMARY KEY,
    gmail_message_id text NOT NULL,
    case_key text NOT NULL,
    event_kind text NOT NULL,
    received_at timestamptz NOT NULL,
    evidence_note text NOT NULL,
    recorded_at timestamptz NOT NULL,
    UNIQUE (gmail_message_id, case_key)
);

CREATE TABLE sjm_ops.radar_mundial_followup_evidence_v1 (
    email_event_id bigint PRIMARY KEY,
    case_key text NOT NULL,
    application_url text NOT NULL,
    receipt_at timestamptz NOT NULL,
    reply_at timestamptz NOT NULL,
    recorded_at timestamptz NOT NULL
);

INSERT INTO sjm_ops.application_submission_claims_v1
(case_key, application_url, claim_id, claimed_at, state)
VALUES
('SYNTHETIC-CASE-001', 'https://example.invalid/applications/001',
 '11111111-1111-4111-8111-111111111111', '2026-12-10T10:00:00Z', 'claimed'),
('SYNTHETIC-CASE-002', 'https://example.invalid/applications/002',
 '22222222-2222-4222-8222-222222222222', '2026-12-10T10:05:00Z', 'claimed');

INSERT INTO sjm_ops.official_application_receipts_v1
(application_url, case_key, role_label, receipt_origin, gmail_message_id,
 employer_reference, received_at, recorded_at)
VALUES
('https://example.invalid/applications/001', 'SYNTHETIC-CASE-001',
 'Synthetic role 001', 'portal', 'synthetic-gmail-message-001',
 'SYN-EMP-001', '2026-12-10T10:02:00Z', '2026-12-10T10:03:00Z');

INSERT INTO sjm_ops.official_application_receipt_evidence_v1
(claim_id, case_key, application_url, role_label, receipt_origin,
 employer_reference, employer_reference_line, attempt_started_at, received_at,
 portal_response_url, portal_response_method, portal_page_url, portal_page_origin,
 portal_http_status, outgoing_post_count, receipt_marker, confirmation_text,
 receipt_evidence_sha256, payload_sha256, recorded_at)
VALUES
('11111111-1111-4111-8111-111111111111', 'SYNTHETIC-CASE-001',
 'https://example.invalid/applications/001', 'Synthetic role 001', 'portal',
 'SYN-EMP-001', 'Reference: SYN-EMP-001', '2026-12-10T10:01:00Z',
 '2026-12-10T10:02:00Z', 'https://example.invalid/receipt/001', 'POST',
 'https://example.invalid/applications/001', 'https://example.invalid',
 200, 1, 'synthetic-confirmation', 'Synthetic application received.',
 repeat('a', 64), repeat('b', 64), '2026-12-10T10:03:00Z');

INSERT INTO sjm_ops.c360_radar_email_events_v1
(id, gmail_message_id, case_key, event_kind, received_at, evidence_note, recorded_at)
VALUES
(1001, 'synthetic-gmail-message-001', 'SYNTHETIC-CASE-001',
 'human_reply', '2026-12-10T10:04:00Z', 'synthetic only', '2026-12-10T10:04:01Z'),
(1002, 'synthetic-gmail-message-001', 'SYNTHETIC-CASE-002',
 'human_reply', '2026-12-10T10:04:00Z', 'synthetic cross-case collision', '2026-12-10T10:04:01Z'),
(1003, 'synthetic-other-message-003', 'SYNTHETIC-CASE-001',
 'automated_notice', '2026-12-10T10:06:00Z', 'synthetic only', '2026-12-10T10:06:01Z'),
(1004, 'synthetic-other-message-004', 'SYNTHETIC-CASE-002',
 'automated_notice', '2026-12-10T10:07:00Z', 'must not be selected', '2026-12-10T10:07:01Z');

INSERT INTO sjm_ops.radar_mundial_followup_evidence_v1
(email_event_id, case_key, application_url, receipt_at, reply_at, recorded_at)
VALUES
(1001, 'SYNTHETIC-CASE-001', 'https://example.invalid/applications/001',
 '2026-12-10T10:02:00Z', '2026-12-10T10:04:00Z', '2026-12-10T10:04:02Z');
