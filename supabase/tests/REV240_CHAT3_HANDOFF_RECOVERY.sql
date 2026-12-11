\set ON_ERROR_STOP on

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN CREATE ROLE anon NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN CREATE ROLE service_role NOLOGIN; END IF;
END
$roles$;

BEGIN;
CREATE SCHEMA sjm_ops;

CREATE TABLE sjm_ops.factory360_items_v1 (
  item_key text PRIMARY KEY,
  origin_case_key text NOT NULL,
  is_synthetic boolean NOT NULL,
  current_station smallint NOT NULL,
  run_state text NOT NULL,
  last_error text,
  changed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE sjm_ops.cases (
  case_key text PRIMARY KEY,
  project_key text NOT NULL,
  lane text NOT NULL,
  source_url text NOT NULL,
  status text NOT NULL
);

CREATE TABLE sjm_ops.public_job_site_allowlist (
  url text PRIMARY KEY,
  enabled boolean NOT NULL
);

CREATE TABLE sjm_ops.factory360_source_proofs_v1 (
  proof_key text PRIMARY KEY,
  item_key text NOT NULL REFERENCES sjm_ops.factory360_items_v1(item_key),
  source_url text NOT NULL,
  proof_kind text NOT NULL,
  evidence_scope text NOT NULL,
  source_ref text NOT NULL,
  observed_at timestamptz NOT NULL,
  valid_through timestamptz NOT NULL,
  evidence_note text NOT NULL
);

CREATE TABLE sjm_ops.browser_jobs (
  id bigint PRIMARY KEY,
  target_url text NOT NULL,
  operation text NOT NULL,
  state text NOT NULL,
  completed_at timestamptz NOT NULL,
  response_summary jsonb NOT NULL
);

CREATE TABLE sjm_ops.official_application_receipts_v1 (
  case_key text NOT NULL,
  application_url text NOT NULL
);

CREATE TABLE sjm_ops.application_submission_claims_v1 (
  case_key text NOT NULL,
  application_url text NOT NULL
);

CREATE TABLE sjm_ops.factory360_events_v1 (
  event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  item_key text NOT NULL REFERENCES sjm_ops.factory360_items_v1(item_key),
  station_no smallint NOT NULL CHECK (station_no BETWEEN 1 AND 14),
  outcome text NOT NULL CHECK (outcome IN ('pass', 'fail', 'reconciled')),
  before_state text NOT NULL,
  after_state text NOT NULL,
  next_station smallint NOT NULL CHECK (next_station BETWEEN 1 AND 14),
  diagnostic text,
  happened_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

\i supabase/migrations/20261211030000_radar_mundial_rev240_handoff_recovery.sql

CREATE OR REPLACE FUNCTION sjm_ops.factory360_source_proof_gate_v1(p_item_key text)
RETURNS jsonb
LANGUAGE plpgsql
SET search_path TO 'pg_catalog', 'sjm_ops'
AS $gate$
DECLARE
  v_item sjm_ops.factory360_items_v1%rowtype;
  v_case sjm_ops.cases%rowtype;
  v_proof sjm_ops.factory360_source_proofs_v1%rowtype;
BEGIN
  SELECT * INTO v_item
  FROM sjm_ops.factory360_items_v1
  WHERE item_key = p_item_key
  FOR UPDATE;

  IF NOT FOUND OR v_item.is_synthetic
     OR v_item.current_station <> 4 OR v_item.run_state <> 'blocked' THEN
    RAISE EXCEPTION 'factory_source_proof_requires_blocked_real_station4';
  END IF;

  SELECT * INTO v_case
  FROM sjm_ops.cases
  WHERE case_key = v_item.origin_case_key;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'factory_missing_source_case';
  END IF;

  SELECT * INTO v_proof
  FROM sjm_ops.factory360_source_proofs_v1
  WHERE item_key = p_item_key
    AND source_url = v_case.source_url
    AND valid_through > clock_timestamp()
    AND observed_at <= clock_timestamp()
    AND observed_at >= clock_timestamp() - interval '48 hours'
  ORDER BY observed_at DESC
  LIMIT 1;

  IF NOT FOUND THEN
    RETURN jsonb_build_object(
      'item_key', p_item_key, 'blocked', true,
      'reason', 'NO_RECENT_VALID_OFFICIAL_EVIDENCE',
      'station', 4, 'no_submission', true
    );
  END IF;

  IF v_case.status IN ('paused', 'rejected') THEN
    RETURN jsonb_build_object(
      'item_key', p_item_key, 'blocked', true,
      'reason', 'CASE_PAUSED_OR_REJECTED',
      'station', 4, 'no_submission', true
    );
  END IF;

  IF v_proof.proof_kind = 'official_job_listing'
     AND (
       v_proof.evidence_scope <> 'public_job_listing_only'
       OR v_proof.source_ref NOT LIKE 'official:https://%'
       OR position(v_case.source_url IN v_proof.source_ref) = 0
       OR length(btrim(v_proof.evidence_note)) < 70
     ) THEN
    RETURN jsonb_build_object(
      'item_key', p_item_key, 'blocked', true,
      'reason', 'JOB_LISTING_PROOF_SCOPE_OR_SOURCE_INVALID',
      'station', 4, 'no_submission', true
    );
  END IF;

  IF v_proof.proof_kind = 'official_platform_reminder'
     AND (
       v_case.source_url NOT LIKE 'https://www.teacheron.com/%'
       OR v_proof.evidence_scope <> 'existing_incomplete_profile_completion_only'
       OR v_proof.source_ref NOT LIKE 'gmail:%'
     ) THEN
    RAISE EXCEPTION 'factory_proof_type_source_mismatch';
  END IF;

  UPDATE sjm_ops.factory360_items_v1
  SET current_station = 5,
      last_error = 'WAIT_REAL_ELIGIBILITY',
      changed_at = clock_timestamp()
  WHERE item_key = p_item_key;

  INSERT INTO sjm_ops.factory360_events_v1 (
    item_key, station_no, outcome, before_state, after_state,
    next_station, diagnostic
  )
  VALUES (
    p_item_key, 4, 'pass', 'blocked', 'blocked', 5,
    'official_source_proof=' || v_proof.proof_key ||
    ';scope=' || v_proof.evidence_scope ||
    ';registration_only_no_submission'
  );

  RETURN jsonb_build_object(
    'item_key', p_item_key, 'station_4', 'pass',
    'next_station', 5, 'application_submitted', false,
    'eligibility_verified', false, 'no_submission', true
  );
END
$gate$;

CREATE SEQUENCE sjm_ops.qa_stage4_deadlock_once_seq START 1;

CREATE OR REPLACE FUNCTION sjm_ops.qa_inject_handoff_exception_v1()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO 'pg_catalog', 'sjm_ops'
AS $fault$
BEGIN
  IF NEW.station_no = 4 AND NEW.outcome = 'pass' THEN
    IF NEW.item_key = 'qa-retryable'
       AND nextval('sjm_ops.qa_stage4_deadlock_once_seq') = 1 THEN
      RAISE EXCEPTION 'isolated deadlock during station-4 handoff'
        USING ERRCODE = '40P01';
    END IF;
    IF NEW.item_key = 'qa-permanent' THEN
      RAISE EXCEPTION 'isolated permanent handoff contract failure'
        USING ERRCODE = 'P0001';
    END IF;
  END IF;
  RETURN NEW;
END
$fault$;

CREATE TRIGGER qa_inject_handoff_exception
BEFORE INSERT ON sjm_ops.factory360_events_v1
FOR EACH ROW EXECUTE FUNCTION sjm_ops.qa_inject_handoff_exception_v1();

INSERT INTO sjm_ops.factory360_items_v1
  (item_key, origin_case_key, is_synthetic, current_station, run_state)
VALUES
  ('qa-retryable', 'radar1:qa-retryable', false, 4, 'blocked'),
  ('qa-permanent', 'radar1:qa-permanent', false, 4, 'blocked');

INSERT INTO sjm_ops.cases(case_key, project_key, lane, source_url, status)
VALUES
  ('radar1:qa-retryable', 'commercial', 'radar', 'https://jobs.example.test/qa-retryable', 'eligibility_review'),
  ('radar1:qa-permanent', 'commercial', 'radar', 'https://jobs.example.test/qa-permanent', 'eligibility_review');

INSERT INTO sjm_ops.public_job_site_allowlist(url, enabled)
VALUES
  ('https://jobs.example.test/qa-retryable', true),
  ('https://jobs.example.test/qa-permanent', true);

INSERT INTO sjm_ops.browser_jobs(id, target_url, operation, state, completed_at, response_summary)
VALUES
  (101, 'https://jobs.example.test/qa-retryable', 'inspect', 'done', clock_timestamp() - interval '1 minute',
   '{"passed":true,"submitted":false,"http_status":"200","semantic_status":"inspection_candidate_only","listing_visible":true,"application_form_visible":true,"challenge_detected":false,"final_url":"https://jobs.example.test/qa-retryable"}'),
  (102, 'https://jobs.example.test/qa-permanent', 'inspect', 'done', clock_timestamp() - interval '1 minute',
   '{"passed":true,"submitted":false,"http_status":"200","semantic_status":"inspection_candidate_only","listing_visible":true,"application_form_visible":true,"challenge_detected":false,"final_url":"https://jobs.example.test/qa-permanent"}');

INSERT INTO sjm_ops.factory360_source_proofs_v1
  (proof_key, item_key, source_url, proof_kind, evidence_scope, source_ref, observed_at, valid_through, evidence_note)
SELECT
  'F360-PUBLIC-INSPECT-' || md5('qa-retryable:101'),
  'qa-retryable',
  'https://jobs.example.test/qa-retryable',
  'official_job_listing',
  'public_job_listing_only',
  'official:https://jobs.example.test/qa-retryable#sjm-browser-inspection-101',
  b.completed_at,
  clock_timestamp() + interval '2 days',
  repeat('verified public listing evidence ', 4)
FROM sjm_ops.browser_jobs b WHERE b.id = 101;

INSERT INTO sjm_ops.factory360_source_proofs_v1
  (proof_key, item_key, source_url, proof_kind, evidence_scope, source_ref, observed_at, valid_through, evidence_note)
SELECT
  'F360-PUBLIC-INSPECT-' || md5('qa-permanent:102'),
  'qa-permanent',
  'https://jobs.example.test/qa-permanent',
  'official_job_listing',
  'public_job_listing_only',
  'official:https://jobs.example.test/qa-permanent#sjm-browser-inspection-102',
  b.completed_at,
  clock_timestamp() + interval '2 days',
  repeat('verified public listing evidence ', 4)
FROM sjm_ops.browser_jobs b WHERE b.id = 102;

INSERT INTO sjm_ops.factory360_events_v1
  (item_key, station_no, outcome, before_state, after_state, next_station, diagnostic)
VALUES
  ('qa-retryable', 3, 'pass', 'blocked', 'blocked', 4, 'confirmed-stage-3'),
  ('qa-permanent', 3, 'pass', 'blocked', 'blocked', 4, 'confirmed-stage-3');

DO $first$
DECLARE r jsonb;
BEGIN
  r := sjm_ops.factory360_public_proof_handoff_v1();
  IF (r->>'scoped_candidates_checked')::integer <> 2
     OR (r->>'retryable_errors')::integer <> 2
     OR (r->>'auto_retry_scheduled')::integer <> 1
     OR (r->>'needs_review_errors')::integer <> 1
     OR jsonb_array_length(r->'handoff_failures') <> 2 THEN
    RAISE EXCEPTION 'first-cycle failure accounting mismatch: %', r;
  END IF;

  IF COALESCE((r->>'external_submission')::boolean, true) IS DISTINCT FROM false
     OR COALESCE((r->>'eligibility_verified')::boolean, true) IS DISTINCT FROM false THEN
    RAISE EXCEPTION 'handoff result exceeded its read-only review scope: %', r;
  END IF;

  IF NOT EXISTS (
    SELECT 1
    FROM jsonb_array_elements(r->'handoff_failures') f
    WHERE f->>'item_key' = 'qa-retryable'
      AND (f->>'last_confirmed_station')::integer = 3
      AND (f->>'resume_from_station')::integer = 4
      AND f->>'error_sqlstate' = '40P01'
  ) THEN
    RAISE EXCEPTION 'failure report omitted the confirmed checkpoint and resume station: %', r;
  END IF;

  IF EXISTS (
    SELECT 1 FROM sjm_ops.factory360_items_v1
    WHERE item_key IN ('qa-retryable', 'qa-permanent')
      AND current_station <> 4
  ) THEN
    RAISE EXCEPTION 'unexpected exception did not preserve station 4';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.factory360_events_v1
      WHERE item_key IN ('qa-retryable', 'qa-permanent')
        AND station_no = 3 AND outcome = 'pass') <> 2 THEN
    RAISE EXCEPTION 'last confirmed station 3 was not preserved exactly once';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.factory360_events_v1
      WHERE item_key IN ('qa-retryable', 'qa-permanent')
        AND station_no = 4 AND outcome = 'pass') <> 0 THEN
    RAISE EXCEPTION 'failed handoff left a partial station-4 pass event';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key = 'qa-retryable'
      AND last_confirmed_station = 3
      AND resume_station = 4
      AND failure_sqlstate = '40P01'
      AND status = 'retry_wait'
      AND attempt_count = 1
      AND next_retry_at > clock_timestamp()
  ) THEN
    RAISE EXCEPTION 'retryable exception was not checkpointed from station 3';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key = 'qa-permanent'
      AND last_confirmed_station = 3
      AND resume_station = 4
      AND failure_sqlstate = 'P0001'
      AND status = 'needs_review'
      AND next_retry_at IS NULL
  ) THEN
    RAISE EXCEPTION 'non-retryable exception did not fail closed';
  END IF;
END
$first$;

DO $not_due$
DECLARE r jsonb;
BEGIN
  r := sjm_ops.factory360_public_proof_handoff_v1();
  IF (r->>'scoped_candidates_checked')::integer <> 0 THEN
    RAISE EXCEPTION 'retry ran before retry_after or permanent error retried: %', r;
  END IF;
END
$not_due$;

-- Advance only the disposable fixture clock; no production queue is touched.
UPDATE sjm_ops.factory360_handoff_recovery_v1
SET next_retry_at = clock_timestamp() - interval '1 second'
WHERE item_key = 'qa-retryable' AND status = 'retry_wait';

DO $resume$
DECLARE r jsonb;
BEGIN
  r := sjm_ops.factory360_public_proof_handoff_v1();
  IF (r->>'scoped_candidates_checked')::integer <> 1
     OR (r->>'advanced_to_eligibility')::integer <> 1
     OR (r->>'retryable_errors')::integer <> 0 THEN
    RAISE EXCEPTION 'natural retry did not resume from station 4: %', r;
  END IF;

  IF (SELECT current_station FROM sjm_ops.factory360_items_v1
      WHERE item_key = 'qa-retryable') <> 5 THEN
    RAISE EXCEPTION 'retryable item did not advance to station 5';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.factory360_events_v1
      WHERE item_key = 'qa-retryable' AND station_no = 3 AND outcome = 'pass') <> 1
     OR (SELECT count(*) FROM sjm_ops.factory360_events_v1
         WHERE item_key = 'qa-retryable' AND station_no = 4 AND outcome = 'pass') <> 1 THEN
    RAISE EXCEPTION 'confirmed stages were duplicated or omitted';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key = 'qa-retryable'
      AND status = 'completed'
      AND next_retry_at IS NULL
  ) THEN
    RAISE EXCEPTION 'successful retry was not closed';
  END IF;

  IF (SELECT current_station FROM sjm_ops.factory360_items_v1
      WHERE item_key = 'qa-permanent') <> 4 THEN
    RAISE EXCEPTION 'permanent failure was incorrectly advanced';
  END IF;
END
$resume$;

DO $no_duplicate$
DECLARE r jsonb;
BEGIN
  r := sjm_ops.factory360_public_proof_handoff_v1();
  IF (r->>'scoped_candidates_checked')::integer <> 0 THEN
    RAISE EXCEPTION 'completed handoff was selected again: %', r;
  END IF;

  IF (SELECT count(*) FROM sjm_ops.factory360_events_v1
      WHERE item_key = 'qa-retryable' AND station_no = 3 AND outcome = 'pass') <> 1
     OR (SELECT count(*) FROM sjm_ops.factory360_events_v1
         WHERE item_key = 'qa-retryable' AND station_no = 4 AND outcome = 'pass') <> 1 THEN
    RAISE EXCEPTION 'repeat cycle duplicated a confirmed stage';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.official_application_receipts_v1) <> 0
     OR (SELECT count(*) FROM sjm_ops.application_submission_claims_v1) <> 0 THEN
    RAISE EXCEPTION 'test touched receipt or submission-claim storage';
  END IF;
END
$no_duplicate$;

DO $success_notices$
BEGIN
  RAISE NOTICE 'PASS: unexpected handoff exception rolls back partial stage writes';
  RAISE NOTICE 'PASS: last confirmed stage is preserved and retry resumes from station 4';
  RAISE NOTICE 'PASS: transient exception retries after backoff; permanent exception stays in review';
  RAISE NOTICE 'PASS: station 3 and station 4 events are not duplicated';
  RAISE NOTICE 'PASS: receipt and submission-claim storage remains untouched';
END
$success_notices$;

ROLLBACK;
