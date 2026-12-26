\set ON_ERROR_STOP on

-- Reconstruct the live table shapes, constraints, indexes, RLS posture and
-- source-proof gate used by factory360_public_proof_handoff_v1.
-- No production rows, receipt identities or application URLs are copied.
-- Everything runs in a disposable PostgreSQL 17 database and is rolled back.

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    CREATE ROLE anon NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    CREATE ROLE authenticated NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    CREATE ROLE service_role NOLOGIN BYPASSRLS;
  END IF;
END
$roles$;

BEGIN;
CREATE SCHEMA sjm_ops;
GRANT USAGE ON SCHEMA sjm_ops TO service_role;

-- Minimal referenced parent table; no production project data is imported.
CREATE TABLE sjm_ops.projects (
  project_key text PRIMARY KEY
);

CREATE TABLE sjm_ops.cases (
  case_key text PRIMARY KEY
    CHECK (length(case_key) >= 10 AND length(case_key) <= 180),
  project_key text NOT NULL REFERENCES sjm_ops.projects(project_key),
  lane text NOT NULL CHECK (lane IN ('radar','creation','design','operations','funding','commercial')),
  entity text NOT NULL,
  program text NOT NULL,
  cycle text NOT NULL,
  status text NOT NULL CHECK (status IN
    ('identified','eligibility_review','draft','query_sent','application_sent','response','approved','rejected','paused')),
  source_url text NOT NULL DEFAULT '',
  evidence text NOT NULL DEFAULT '',
  last_action text NOT NULL DEFAULT '',
  next_action text NOT NULL DEFAULT '',
  due_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  UNIQUE (project_key,lane,entity,program,cycle)
);

CREATE TABLE sjm_ops.public_job_site_allowlist (
  url text PRIMARY KEY CHECK (length(url) <= 500 AND url LIKE 'https://%'),
  site_label text NOT NULL,
  inspection_class text NOT NULL CHECK (inspection_class IN ('form','listing')),
  enabled boolean NOT NULL DEFAULT true,
  added_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sjm_ops.factory360_items_v1 (
  item_key text PRIMARY KEY,
  item_kind text NOT NULL CHECK (item_kind IN ('empleo','equipo','patrocinio','subvencion','cliente','alianza','otro')),
  origin_case_key text,
  is_synthetic boolean NOT NULL DEFAULT true,
  current_station smallint NOT NULL DEFAULT 1 CHECK (current_station BETWEEN 1 AND 14),
  run_state text NOT NULL DEFAULT 'ready' CHECK (run_state IN ('ready','blocked','completed')),
  attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  last_error text,
  created_at timestamptz NOT NULL DEFAULT now(),
  changed_at timestamptz NOT NULL DEFAULT now(),
  CHECK (is_synthetic OR run_state = 'blocked')
);

CREATE TABLE sjm_ops.factory360_events_v1 (
  event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  item_key text NOT NULL REFERENCES sjm_ops.factory360_items_v1(item_key),
  station_no smallint NOT NULL CHECK (station_no BETWEEN 1 AND 14),
  outcome text NOT NULL CHECK (outcome IN ('pass','fail','reconciled')),
  before_state text NOT NULL,
  after_state text NOT NULL,
  next_station smallint NOT NULL CHECK (next_station BETWEEN 1 AND 14),
  diagnostic text,
  happened_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE sjm_ops.factory360_source_proofs_v1 (
  proof_key text PRIMARY KEY,
  item_key text NOT NULL REFERENCES sjm_ops.factory360_items_v1(item_key),
  source_url text NOT NULL,
  proof_kind text NOT NULL CHECK (proof_kind IN ('official_platform_reminder','official_job_listing')),
  source_ref text NOT NULL,
  observed_at timestamptz NOT NULL,
  valid_through timestamptz NOT NULL,
  evidence_scope text NOT NULL,
  evidence_note text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  CHECK (valid_through > observed_at AND valid_through <= observed_at + interval '10 days'),
  UNIQUE (item_key,source_ref)
);

CREATE TABLE sjm_ops.browser_jobs (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  job_key text NOT NULL UNIQUE,
  operation text NOT NULL CHECK (operation IN ('self_test','inspect')),
  target_url text,
  state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','waiting','done','failed')),
  created_at timestamptz NOT NULL DEFAULT now(),
  dispatched_at timestamptz,
  completed_at timestamptz,
  last_checked_at timestamptz,
  request_id bigint UNIQUE,
  attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0 AND attempts <= 3),
  response_summary jsonb,
  last_error text,
  CHECK (
    (operation = 'self_test' AND target_url IS NULL)
    OR (operation = 'inspect' AND target_url IS NOT NULL)
  ),
  CHECK (length(COALESCE(target_url,'')) < 650)
);

CREATE UNIQUE INDEX sjm_browser_active_exact_url_once_v1
  ON sjm_ops.browser_jobs(target_url)
  WHERE operation = 'inspect' AND state IN ('queued','waiting');

CREATE OR REPLACE FUNCTION sjm_ops.guard_browser_self_test_submission_v1()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO 'pg_catalog','sjm_ops'
AS $guard$
BEGIN
  IF NEW.operation = 'self_test'
     AND NEW.response_summary IS NOT NULL
     AND NEW.response_summary->>'submitted' = 'true' THEN
    NEW.response_summary := jsonb_set(
      jsonb_set(NEW.response_summary,'{qa_original_submitted_flag}','true'::jsonb,true),
      '{submitted}','false'::jsonb,true
    );
  END IF;
  RETURN NEW;
END
$guard$;

CREATE TRIGGER browser_self_test_submission_truth_guard_v1
BEFORE INSERT OR UPDATE OF operation,response_summary
ON sjm_ops.browser_jobs
FOR EACH ROW EXECUTE FUNCTION sjm_ops.guard_browser_self_test_submission_v1();

-- These tables are represented with the exact live columns and key constraints.
-- The production-specific URL allowlists and all production records are omitted.
CREATE TABLE sjm_ops.official_application_receipts_v1 (
  application_url text PRIMARY KEY,
  case_key text NOT NULL UNIQUE,
  role_label text NOT NULL,
  receipt_origin text NOT NULL CHECK (receipt_origin IN ('verified_employer_email','site_confirmation')),
  gmail_message_id text,
  employer_reference text,
  received_at timestamptz NOT NULL,
  recorded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sjm_ops.application_submission_claims_v1 (
  case_key text PRIMARY KEY,
  application_url text NOT NULL UNIQUE,
  claim_id uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
  claimed_at timestamptz NOT NULL DEFAULT now(),
  state text NOT NULL DEFAULT 'reserved'
    CHECK (state IN ('reserved','receipt_verified','manual_review'))
);

-- Match production's RLS posture on the participating tables: enabled, no policies.
ALTER TABLE sjm_ops.projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE sjm_ops.cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE sjm_ops.public_job_site_allowlist ENABLE ROW LEVEL SECURITY;
ALTER TABLE sjm_ops.factory360_items_v1 ENABLE ROW LEVEL SECURITY;
ALTER TABLE sjm_ops.factory360_events_v1 ENABLE ROW LEVEL SECURITY;
ALTER TABLE sjm_ops.factory360_source_proofs_v1 ENABLE ROW LEVEL SECURITY;
ALTER TABLE sjm_ops.browser_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE sjm_ops.official_application_receipts_v1 ENABLE ROW LEVEL SECURITY;
ALTER TABLE sjm_ops.application_submission_claims_v1 ENABLE ROW LEVEL SECURITY;

-- Exact production source-proof gate body, not a simplified test substitute.
CREATE OR REPLACE FUNCTION sjm_ops.factory360_source_proof_gate_v1(p_item_key text)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO 'pg_catalog', 'sjm_ops'
AS $function$
declare
 v_item sjm_ops.factory360_items_v1%rowtype;
 v_case sjm_ops.cases%rowtype;
 v_proof sjm_ops.factory360_source_proofs_v1%rowtype;
begin
 select * into v_item from sjm_ops.factory360_items_v1 where item_key=p_item_key for update;
 if not found or v_item.is_synthetic or v_item.current_station<>4 or v_item.run_state <> 'blocked' then
   raise exception 'factory_source_proof_requires_blocked_real_station4';
 end if;
 select * into v_case from sjm_ops.cases where case_key=v_item.origin_case_key;
 if not found then raise exception 'factory_missing_source_case'; end if;
 select * into v_proof from sjm_ops.factory360_source_proofs_v1
 where item_key=p_item_key and source_url=v_case.source_url
 and valid_through>clock_timestamp()
 and observed_at<=clock_timestamp()
 and observed_at>=clock_timestamp()-interval '48 hours'
 order by observed_at desc limit 1;
 if not found then
   return jsonb_build_object('item_key',p_item_key,'blocked',true,
    'reason','NO_RECENT_VALID_OFFICIAL_EVIDENCE','station',4,'no_submission',true);
 end if;

 -- factory_source_job_listing_proof_guard_20261123.
 -- Un comprobante de vacante prueba vigencia pública, NO una postulación.
 -- El expediente pausado/rechazado nunca debe avanzar.
 if v_case.status in ('paused','rejected') then
   return jsonb_build_object('item_key',p_item_key,'blocked',true,
     'reason','CASE_PAUSED_OR_REJECTED','station',4,'no_submission',true);
 end if;
 if v_proof.proof_kind='official_job_listing' and (
    v_proof.evidence_scope <> 'public_job_listing_only'
    or v_proof.source_ref not like 'official:https://%'
    or position(v_case.source_url in v_proof.source_ref)=0
    or length(btrim(v_proof.evidence_note))<70) then
   return jsonb_build_object('item_key',p_item_key,'blocked',true,
     'reason','JOB_LISTING_PROOF_SCOPE_OR_SOURCE_INVALID','station',4,'no_submission',true);
 end if;
 
 if v_proof.proof_kind='official_platform_reminder' and (
    v_case.source_url not like 'https://www.teacheron.com/%'
    or v_proof.evidence_scope <> 'existing_incomplete_profile_completion_only'
    or v_proof.source_ref not like 'gmail:%') then
    raise exception 'factory_proof_type_source_mismatch';
 end if;

 update sjm_ops.factory360_items_v1
   set current_station=5,last_error='WAIT_REAL_ELIGIBILITY',
       changed_at=clock_timestamp() where item_key=p_item_key;
 insert into sjm_ops.factory360_events_v1
 (item_key,station_no,outcome,before_state,after_state,next_station,diagnostic)
 values (p_item_key,4,'pass','blocked','blocked',5,
   'official_source_proof='||v_proof.proof_key||
   ';scope='||v_proof.evidence_scope||
   ';observed='||v_proof.observed_at::text||
   ';expires='||v_proof.valid_through::text||
   ';registration_only_no_public_profile_no_submission');
 return jsonb_build_object('item_key',p_item_key,'station_4','pass',
  'next_station',5,'remaining_block','WAIT_REAL_ELIGIBILITY',
  'proof_kind',v_proof.proof_kind,'scope',v_proof.evidence_scope,
  'valid_through',v_proof.valid_through,
  'public_profile_verified',false,
  'vacancy_verified',v_proof.proof_kind='official_job_listing',
  'eligibility_verified',false,'owner_session_verified',false,
  'application_submitted',false,'no_submission',true);
end;
$function$;

DO $source_gate_integrity$
BEGIN
  IF md5(pg_get_functiondef('sjm_ops.factory360_source_proof_gate_v1(text)'::regprocedure))
     <> '40c3b0b4328869d9db884372e6e444e8' THEN
    RAISE EXCEPTION 'fixture source-proof gate differs from the reviewed live production definition';
  END IF;
  RAISE NOTICE 'PASS: source-proof gate fixture matches the exact reviewed production function checksum';
END
$source_gate_integrity$;

-- One-shot SQLSTATE injection: transaction rollback restores station 4 while
-- the non-transactional sequence lets the next natural attempt succeed.
CREATE SEQUENCE sjm_ops.qa_stage4_deadlock_once_seq START 1;

CREATE OR REPLACE FUNCTION sjm_ops.qa_inject_handoff_exception_v1()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO 'pg_catalog','sjm_ops'
AS $fault$
BEGIN
  IF NEW.station_no=4 AND NEW.outcome='pass' THEN
    IF NEW.item_key='qa-retryable'
       AND nextval('sjm_ops.qa_stage4_deadlock_once_seq')=1 THEN
      RAISE EXCEPTION 'isolated injected deadlock during station-4 handoff'
        USING ERRCODE='40P01';
    END IF;
    IF NEW.item_key='qa-permanent' THEN
      RAISE EXCEPTION 'isolated permanent handoff contract failure'
        USING ERRCODE='P0001';
    END IF;
    IF NEW.item_key='qa-exhausted' THEN
      RAISE EXCEPTION 'isolated repeated deadlock for retry exhaustion'
        USING ERRCODE='40P01';
    END IF;
  END IF;
  RETURN NEW;
END
$fault$;

CREATE TRIGGER qa_inject_handoff_exception
BEFORE INSERT ON sjm_ops.factory360_events_v1
FOR EACH ROW EXECUTE FUNCTION sjm_ops.qa_inject_handoff_exception_v1();

-- Apply the proposed table + function change against the production-shaped
-- fixture and the exact live source-proof gate above.
\i supabase/migrations/20261211030000_radar_mundial_rev240_handoff_recovery.sql

DO $least_privilege$
BEGIN
  IF NOT has_table_privilege('postgres','sjm_ops.factory360_handoff_recovery_v1','SELECT')
     OR NOT has_table_privilege('postgres','sjm_ops.factory360_handoff_recovery_v1','INSERT')
     OR NOT has_table_privilege('postgres','sjm_ops.factory360_handoff_recovery_v1','UPDATE') THEN
    RAISE EXCEPTION 'cron owner postgres lacks recovery-table privileges';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_indexes
    WHERE schemaname='sjm_ops'
      AND indexname='factory360_events_item_station_outcome_v1_idx'
  ) THEN
    RAISE EXCEPTION 'station-event lookup index is missing';
  END IF;

  IF has_table_privilege('service_role','sjm_ops.factory360_handoff_recovery_v1','SELECT')
     OR has_table_privilege('service_role','sjm_ops.factory360_handoff_recovery_v1','INSERT')
     OR has_table_privilege('service_role','sjm_ops.factory360_handoff_recovery_v1','UPDATE')
     OR has_table_privilege('anon','sjm_ops.factory360_handoff_recovery_v1','SELECT')
     OR has_table_privilege('authenticated','sjm_ops.factory360_handoff_recovery_v1','SELECT') THEN
    RAISE EXCEPTION 'recovery table was exposed beyond its postgres cron owner';
  END IF;

  IF NOT (SELECT rolbypassrls FROM pg_roles WHERE rolname='service_role') THEN
    RAISE EXCEPTION 'fixture service_role does not match Supabase BYPASSRLS posture';
  END IF;
END
$least_privilege$;

INSERT INTO sjm_ops.projects(project_key) VALUES ('commercial');

INSERT INTO sjm_ops.factory360_items_v1
  (item_key,item_kind,origin_case_key,is_synthetic,current_station,run_state)
VALUES
  ('qa-retryable','empleo','radar1:qa-retryable',false,4,'blocked'),
  ('qa-permanent','empleo','radar1:qa-permanent',false,4,'blocked'),
  ('qa-exhausted','empleo','radar1:qa-exhausted',false,4,'blocked');

INSERT INTO sjm_ops.cases
  (case_key,project_key,lane,entity,program,cycle,status,source_url)
VALUES
  ('radar1:qa-retryable','commercial','radar','QA retryable','QA','fixture','eligibility_review','https://jobs.example.test/qa-retryable'),
  ('radar1:qa-permanent','commercial','radar','QA permanent','QA','fixture','eligibility_review','https://jobs.example.test/qa-permanent'),
  ('radar1:qa-exhausted','commercial','radar','QA exhausted','QA','fixture','eligibility_review','https://jobs.example.test/qa-exhausted');

INSERT INTO sjm_ops.public_job_site_allowlist(url,site_label,inspection_class,enabled)
VALUES
  ('https://jobs.example.test/qa-retryable','QA fixture','listing',true),
  ('https://jobs.example.test/qa-permanent','QA fixture','listing',true),
  ('https://jobs.example.test/qa-exhausted','QA fixture','listing',true);

INSERT INTO sjm_ops.browser_jobs
  (job_key,operation,target_url,state,completed_at,response_summary)
VALUES
  ('qa-job-retryable','inspect','https://jobs.example.test/qa-retryable','done',
   clock_timestamp()-interval '1 minute',
   '{"passed":true,"submitted":false,"http_status":"200","semantic_status":"inspection_candidate_only","listing_visible":true,"application_form_visible":true,"challenge_detected":false,"final_url":"https://jobs.example.test/qa-retryable"}'),
  ('qa-job-permanent','inspect','https://jobs.example.test/qa-permanent','done',
   clock_timestamp()-interval '1 minute',
   '{"passed":true,"submitted":false,"http_status":"200","semantic_status":"inspection_candidate_only","listing_visible":true,"application_form_visible":true,"challenge_detected":false,"final_url":"https://jobs.example.test/qa-permanent"}'),
  ('qa-job-exhausted','inspect','https://jobs.example.test/qa-exhausted','done',
   clock_timestamp()-interval '1 minute',
   '{"passed":true,"submitted":false,"http_status":"200","semantic_status":"inspection_candidate_only","listing_visible":true,"application_form_visible":true,"challenge_detected":false,"final_url":"https://jobs.example.test/qa-exhausted"}');

INSERT INTO sjm_ops.factory360_source_proofs_v1
  (proof_key,item_key,source_url,proof_kind,source_ref,observed_at,valid_through,evidence_scope,evidence_note)
SELECT
  'F360-PUBLIC-INSPECT-'||md5(i.item_key||':'||b.id::text),
  i.item_key,c.source_url,'official_job_listing',
  'official:'||c.source_url||'#sjm-browser-inspection-'||b.id::text,
  b.completed_at, b.completed_at+interval '2 days',
  'public_job_listing_only',
  repeat('verified public listing evidence ',4)
FROM sjm_ops.factory360_items_v1 i
JOIN sjm_ops.cases c ON c.case_key=i.origin_case_key
JOIN sjm_ops.browser_jobs b ON b.job_key=CASE i.item_key
  WHEN 'qa-retryable' THEN 'qa-job-retryable'
  WHEN 'qa-permanent' THEN 'qa-job-permanent'
  WHEN 'qa-exhausted' THEN 'qa-job-exhausted'
END;

INSERT INTO sjm_ops.factory360_events_v1
  (item_key,station_no,outcome,before_state,after_state,next_station,diagnostic)
VALUES
  ('qa-retryable',3,'pass','blocked','blocked',4,'confirmed-stage-3'),
  ('qa-permanent',3,'pass','blocked','blocked',4,'confirmed-stage-3'),
  ('qa-exhausted',3,'pass','blocked','blocked',4,'confirmed-stage-3');

DO $first$
DECLARE r jsonb;
BEGIN
  r := sjm_ops.factory360_public_proof_handoff_v1();

  IF (r->>'scoped_candidates_checked')::integer<>3
     OR (r->>'retryable_errors')::integer<>3
     OR (r->>'auto_retry_scheduled')::integer<>2
     OR (r->>'needs_review_errors')::integer<>1
     OR jsonb_array_length(r->'handoff_failures')<>3 THEN
    RAISE EXCEPTION 'first-cycle failure accounting mismatch: %',r;
  END IF;

  IF COALESCE((r->>'external_submission')::boolean,true) IS DISTINCT FROM false
     OR COALESCE((r->>'eligibility_verified')::boolean,true) IS DISTINCT FROM false THEN
    RAISE EXCEPTION 'handoff result exceeded registration-only scope: %',r;
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM jsonb_array_elements(r->'handoff_failures') f
    WHERE f->>'item_key'='qa-retryable'
      AND (f->>'last_confirmed_station')::integer=3
      AND (f->>'resume_from_station')::integer=4
      AND f->>'error_sqlstate'='40P01'
      AND (f->>'attempt_count')::integer=1
  ) THEN
    RAISE EXCEPTION 'failure report omitted retryable checkpoint and resume station: %',r;
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key='qa-exhausted' AND last_confirmed_station=3
      AND resume_station=4 AND failure_sqlstate='40P01'
      AND status='retry_wait' AND attempt_count=1
      AND next_retry_at>clock_timestamp()
  ) THEN
    RAISE EXCEPTION 'repeated deadlock did not start retry budget';
  END IF;

  IF EXISTS (
    SELECT 1 FROM sjm_ops.factory360_items_v1
    WHERE item_key IN ('qa-retryable','qa-permanent','qa-exhausted') AND current_station<>4
  ) THEN
    RAISE EXCEPTION 'exception did not preserve station 4';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.factory360_events_v1
      WHERE item_key IN ('qa-retryable','qa-permanent','qa-exhausted')
        AND station_no=3 AND outcome='pass')<>3 THEN
    RAISE EXCEPTION 'last confirmed station 3 was not preserved exactly once';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.factory360_events_v1
      WHERE item_key IN ('qa-retryable','qa-permanent','qa-exhausted')
        AND station_no=4 AND outcome='pass')<>0 THEN
    RAISE EXCEPTION 'failed handoff left a partial station-4 event';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key='qa-retryable' AND last_confirmed_station=3
      AND resume_station=4 AND failure_sqlstate='40P01'
      AND status='retry_wait' AND attempt_count=1
      AND next_retry_at>clock_timestamp()
  ) THEN
    RAISE EXCEPTION 'transient error was not checkpointed from station 3';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key='qa-permanent' AND last_confirmed_station=3
      AND resume_station=4 AND failure_sqlstate='P0001'
      AND status='needs_review' AND next_retry_at IS NULL
  ) THEN
    RAISE EXCEPTION 'permanent error did not fail closed';
  END IF;
END
$first$;

DO $not_due$
DECLARE r jsonb;
BEGIN
  r := sjm_ops.factory360_public_proof_handoff_v1();
  IF (r->>'scoped_candidates_checked')::integer<>0 THEN
    RAISE EXCEPTION 'retry ran before retry_after or permanent error retried: %',r;
  END IF;
END
$not_due$;

-- Advance only the disposable fixture clock; no production queue is touched.
UPDATE sjm_ops.factory360_handoff_recovery_v1
SET next_retry_at=clock_timestamp()-interval '1 second'
WHERE item_key IN ('qa-retryable','qa-exhausted') AND status='retry_wait';

DO $resume$
DECLARE r jsonb;
BEGIN
  r := sjm_ops.factory360_public_proof_handoff_v1();

  IF (r->>'scoped_candidates_checked')::integer<>2
     OR (r->>'advanced_to_eligibility')::integer<>1
     OR (r->>'retryable_errors')::integer<>1
     OR (r->>'auto_retry_scheduled')::integer<>1
     OR (r->>'needs_review_errors')::integer<>0 THEN
    RAISE EXCEPTION 'second natural retry did not advance one item and reschedule the repeated deadlock: %',r;
  END IF;

  IF (SELECT current_station FROM sjm_ops.factory360_items_v1
      WHERE item_key='qa-retryable')<>5 THEN
    RAISE EXCEPTION 'retryable item did not advance to station 5';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.factory360_events_v1
      WHERE item_key='qa-retryable' AND station_no=3 AND outcome='pass')<>1
     OR (SELECT count(*) FROM sjm_ops.factory360_events_v1
         WHERE item_key='qa-retryable' AND station_no=4 AND outcome='pass')<>1 THEN
    RAISE EXCEPTION 'confirmed stages were duplicated or omitted';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key='qa-retryable' AND status='completed'
      AND next_retry_at IS NULL
  ) THEN
    RAISE EXCEPTION 'successful retry was not closed';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key='qa-exhausted' AND status='retry_wait'
      AND attempt_count=2 AND failure_sqlstate='40P01'
      AND next_retry_at>clock_timestamp()
  ) THEN
    RAISE EXCEPTION 'second transient failure did not consume retry attempt 2';
  END IF;

  IF (SELECT current_station FROM sjm_ops.factory360_items_v1
      WHERE item_key IN ('qa-permanent','qa-exhausted')
      ORDER BY item_key LIMIT 1) IS NULL THEN
    RAISE EXCEPTION 'expected station-4 failures disappeared';
  END IF;

  IF (SELECT current_station FROM sjm_ops.factory360_items_v1
      WHERE item_key='qa-permanent')<>4
     OR (SELECT current_station FROM sjm_ops.factory360_items_v1
         WHERE item_key='qa-exhausted')<>4 THEN
    RAISE EXCEPTION 'failed or exhausted item advanced without a successful handoff';
  END IF;
END
$resume$;

UPDATE sjm_ops.factory360_handoff_recovery_v1
SET next_retry_at=clock_timestamp()-interval '1 second'
WHERE item_key='qa-exhausted' AND status='retry_wait';

DO $retry_exhausted$
DECLARE r jsonb;
BEGIN
  r := sjm_ops.factory360_public_proof_handoff_v1();

  IF (r->>'scoped_candidates_checked')::integer<>1
     OR (r->>'retryable_errors')::integer<>1
     OR (r->>'auto_retry_scheduled')::integer<>0
     OR (r->>'needs_review_errors')::integer<>1 THEN
    RAISE EXCEPTION 'third transient failure was not capped into manual review: %',r;
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key='qa-exhausted' AND status='needs_review'
      AND attempt_count=3 AND failure_sqlstate='40P01'
      AND next_retry_at IS NULL
  ) THEN
    RAISE EXCEPTION 'retry budget was not capped at three attempts';
  END IF;

  IF (SELECT current_station FROM sjm_ops.factory360_items_v1
      WHERE item_key='qa-exhausted')<>4 THEN
    RAISE EXCEPTION 'exhausted item advanced despite three failed handoffs';
  END IF;
END
$retry_exhausted$;

DO $no_duplicate$
DECLARE r jsonb;
BEGIN
  r := sjm_ops.factory360_public_proof_handoff_v1();

  IF (r->>'scoped_candidates_checked')::integer<>0 THEN
    RAISE EXCEPTION 'completed handoff was selected again: %',r;
  END IF;

  IF (SELECT count(*) FROM sjm_ops.factory360_events_v1
      WHERE item_key='qa-retryable' AND station_no=3 AND outcome='pass')<>1
     OR (SELECT count(*) FROM sjm_ops.factory360_events_v1
         WHERE item_key='qa-retryable' AND station_no=4 AND outcome='pass')<>1
     OR (SELECT count(*) FROM sjm_ops.factory360_events_v1
         WHERE item_key='qa-exhausted' AND station_no=3 AND outcome='pass')<>1
     OR (SELECT count(*) FROM sjm_ops.factory360_events_v1
         WHERE item_key='qa-exhausted' AND station_no=4 AND outcome='pass')<>0 THEN
    RAISE EXCEPTION 'repeat cycle duplicated a confirmed stage or replayed an exhausted item';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.official_application_receipts_v1)<>0
     OR (SELECT count(*) FROM sjm_ops.application_submission_claims_v1)<>0 THEN
    RAISE EXCEPTION 'test touched receipt or submission-claim storage';
  END IF;
END
$no_duplicate$;

DO $success_notices$
BEGIN
  RAISE NOTICE 'PASS: live-shaped tables, constraints, RLS posture and exact source-proof gate compile';
  RAISE NOTICE 'PASS: unexpected 40P01 rolls back partial station-4 writes and preserves station 3';
  RAISE NOTICE 'PASS: retry resumes at station 4 after backoff; permanent P0001 stays in review';
  RAISE NOTICE 'PASS: repeated 40P01 is retried twice and capped at attempt 3 into needs_review';
  RAISE NOTICE 'PASS: confirmed station events are not duplicated';
  RAISE NOTICE 'PASS: receipt and submission-claim storage remains untouched';
END
$success_notices$;

COMMIT;


-- The gate chooses the newest valid proof, not simply the proof joined by
-- the recovery worker. A newer non-listing proof or an observed_at tie must
-- be excluded before calling the live gate.
INSERT INTO sjm_ops.factory360_items_v1
  (item_key,item_kind,origin_case_key,is_synthetic,current_station,run_state)
VALUES
  ('qa-proof-mismatch','empleo','radar1:qa-proof-mismatch',false,4,'blocked'),
  ('qa-proof-tie','empleo','radar1:qa-proof-tie',false,4,'blocked'),
  ('qa-downstream-pass','empleo','radar1:qa-downstream-pass',false,4,'blocked');

INSERT INTO sjm_ops.cases
  (case_key,project_key,lane,entity,program,cycle,status,source_url)
VALUES
  ('radar1:qa-proof-mismatch','commercial','radar','QA proof mismatch','QA','fixture','eligibility_review','https://jobs.example.test/qa-proof-mismatch'),
  ('radar1:qa-proof-tie','commercial','radar','QA proof tie','QA','fixture','eligibility_review','https://jobs.example.test/qa-proof-tie'),
  ('radar1:qa-downstream-pass','commercial','radar','QA downstream pass','QA','fixture','eligibility_review','https://jobs.example.test/qa-downstream-pass');

INSERT INTO sjm_ops.public_job_site_allowlist(url,site_label,inspection_class,enabled)
VALUES
  ('https://jobs.example.test/qa-proof-mismatch','QA fixture','listing',true),
  ('https://jobs.example.test/qa-proof-tie','QA fixture','listing',true),
  ('https://jobs.example.test/qa-downstream-pass','QA fixture','listing',true);

WITH t AS (
  SELECT clock_timestamp()-interval '2 minutes' AS old_observed,
         clock_timestamp()-interval '1 minute' AS new_observed
)
INSERT INTO sjm_ops.browser_jobs
  (job_key,operation,target_url,state,completed_at,response_summary)
SELECT
  'qa-job-proof-mismatch','inspect','https://jobs.example.test/qa-proof-mismatch','done',
  t.old_observed,
  '{"passed":true,"submitted":false,"http_status":"200","semantic_status":"inspection_candidate_only","listing_visible":true,"application_form_visible":true,"challenge_detected":false,"final_url":"https://jobs.example.test/qa-proof-mismatch"}'::jsonb
FROM t;

WITH t AS (
  SELECT clock_timestamp()-interval '1 minute' AS tied_observed
)
INSERT INTO sjm_ops.browser_jobs
  (job_key,operation,target_url,state,completed_at,response_summary)
SELECT
  'qa-job-proof-tie-a','inspect','https://jobs.example.test/qa-proof-tie','done',
  t.tied_observed,
  '{"passed":true,"submitted":false,"http_status":"200","semantic_status":"inspection_candidate_only","listing_visible":true,"application_form_visible":true,"challenge_detected":false,"final_url":"https://jobs.example.test/qa-proof-tie"}'::jsonb
FROM t
UNION ALL
SELECT
  'qa-job-proof-tie-b','inspect','https://jobs.example.test/qa-proof-tie','done',
  t.tied_observed,
  '{"passed":true,"submitted":false,"http_status":"200","semantic_status":"inspection_candidate_only","listing_visible":true,"application_form_visible":true,"challenge_detected":false,"final_url":"https://jobs.example.test/qa-proof-tie"}'::jsonb
FROM t;

INSERT INTO sjm_ops.browser_jobs
  (job_key,operation,target_url,state,completed_at,response_summary)
VALUES (
  'qa-job-downstream-pass','inspect','https://jobs.example.test/qa-downstream-pass','done',
  clock_timestamp()-interval '1 minute',
  '{"passed":true,"submitted":false,"http_status":"200","semantic_status":"inspection_candidate_only","listing_visible":true,"application_form_visible":true,"challenge_detected":false,"final_url":"https://jobs.example.test/qa-downstream-pass"}'::jsonb
);

INSERT INTO sjm_ops.factory360_source_proofs_v1
  (proof_key,item_key,source_url,proof_kind,source_ref,observed_at,valid_through,evidence_scope,evidence_note)
SELECT
  'F360-PUBLIC-INSPECT-'||md5('qa-proof-mismatch:'||b.id::text),
  'qa-proof-mismatch','https://jobs.example.test/qa-proof-mismatch','official_job_listing',
  'official:https://jobs.example.test/qa-proof-mismatch#sjm-browser-inspection-'||b.id::text,
  b.completed_at,b.completed_at+interval '2 days',
  'public_job_listing_only',repeat('verified public listing evidence ',4)
FROM sjm_ops.browser_jobs b
WHERE b.job_key='qa-job-proof-mismatch';

-- This newer reminder would be selected by the live gate and is invalid for
-- this non-TeacherOn URL. The recovery worker must not pair the older listing
-- proof with it or attempt a handoff.
INSERT INTO sjm_ops.factory360_source_proofs_v1
  (proof_key,item_key,source_url,proof_kind,source_ref,observed_at,valid_through,evidence_scope,evidence_note)
SELECT
  'QA-NEWER-REMINDER','qa-proof-mismatch','https://jobs.example.test/qa-proof-mismatch',
  'official_platform_reminder','gmail:qa-newer-reminder',
  clock_timestamp()-interval '1 minute',
  clock_timestamp()+interval '2 days',
  'existing_incomplete_profile_completion_only',
  'Newer reminder proof deliberately conflicts with the older listing proof.';

INSERT INTO sjm_ops.factory360_source_proofs_v1
  (proof_key,item_key,source_url,proof_kind,source_ref,observed_at,valid_through,evidence_scope,evidence_note)
SELECT
  'F360-PUBLIC-INSPECT-'||md5('qa-proof-tie:'||b.id::text),
  'qa-proof-tie','https://jobs.example.test/qa-proof-tie','official_job_listing',
  'official:https://jobs.example.test/qa-proof-tie#sjm-browser-inspection-'||b.id::text,
  b.completed_at,b.completed_at+interval '2 days',
  'public_job_listing_only',repeat('verified public listing evidence ',4)
FROM sjm_ops.browser_jobs b
WHERE b.job_key IN ('qa-job-proof-tie-a','qa-job-proof-tie-b');

INSERT INTO sjm_ops.factory360_source_proofs_v1
  (proof_key,item_key,source_url,proof_kind,source_ref,observed_at,valid_through,evidence_scope,evidence_note)
SELECT
  'F360-PUBLIC-INSPECT-'||md5('qa-downstream-pass:'||b.id::text),
  'qa-downstream-pass','https://jobs.example.test/qa-downstream-pass','official_job_listing',
  'official:https://jobs.example.test/qa-downstream-pass#sjm-browser-inspection-'||b.id::text,
  b.completed_at,b.completed_at+interval '2 days',
  'public_job_listing_only',repeat('verified public listing evidence ',4)
FROM sjm_ops.browser_jobs b
WHERE b.job_key='qa-job-downstream-pass';

INSERT INTO sjm_ops.factory360_events_v1
  (item_key,station_no,outcome,before_state,after_state,next_station,diagnostic)
VALUES
  ('qa-proof-mismatch',3,'pass','blocked','blocked',4,'confirmed-stage-3'),
  ('qa-proof-tie',3,'pass','blocked','blocked',4,'confirmed-stage-3'),
  ('qa-downstream-pass',3,'pass','blocked','blocked',4,'confirmed-stage-3'),
  ('qa-downstream-pass',4,'reconciled','blocked','blocked',5,'manual-reconciliation-already-recorded'),
  ('qa-downstream-pass',5,'pass','blocked','blocked',6,'confirmed-downstream-stage-already-recorded');

DO $proof_selection$
DECLARE r jsonb;
BEGIN
  r := sjm_ops.factory360_public_proof_handoff_v1();

  IF (r->>'scoped_candidates_checked')::integer<>0 THEN
    RAISE EXCEPTION 'worker selected an older or ambiguous proof instead of the live gate latest proof: %',r;
  END IF;

  IF EXISTS (
    SELECT 1 FROM sjm_ops.factory360_items_v1
    WHERE item_key IN ('qa-proof-mismatch','qa-proof-tie','qa-downstream-pass')
      AND current_station<>4
  ) THEN
    RAISE EXCEPTION 'proof-selection guard advanced an ambiguous/mismatched item';
  END IF;

  IF EXISTS (
    SELECT 1 FROM sjm_ops.factory360_events_v1
    WHERE item_key IN ('qa-proof-mismatch','qa-proof-tie','qa-downstream-pass')
      AND station_no=4 AND outcome='pass'
  ) THEN
    RAISE EXCEPTION 'proof-selection guard wrote a station-4 pass for an ambiguous proof';
  END IF;

  IF EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key IN ('qa-proof-mismatch','qa-proof-tie','qa-downstream-pass')
  ) THEN
    RAISE EXCEPTION 'proof-selection mismatch or already-confirmed downstream state should be excluded, not create a retry record';
  END IF;

  RAISE NOTICE 'PASS: newer non-listing proof excludes an older listing proof';
  RAISE NOTICE 'PASS: tied latest proof timestamps fail closed without handoff';
  RAISE NOTICE 'PASS: stale station-4 row with later pass/reconciled events is excluded';
END
$proof_selection$;

-- QUERY_CANCELED (57014) is intentionally excluded from WHEN OTHERS.
-- Verify it is checkpointed for manual review and cannot be retried every cron tick.
INSERT INTO sjm_ops.factory360_items_v1
  (item_key,item_kind,origin_case_key,is_synthetic,current_station,run_state)
VALUES
  ('qa-query-canceled','empleo','radar1:qa-query-canceled',false,4,'blocked');

INSERT INTO sjm_ops.cases
  (case_key,project_key,lane,entity,program,cycle,status,source_url)
VALUES
  ('radar1:qa-query-canceled','commercial','radar','QA query canceled','QA','fixture',
   'eligibility_review','https://jobs.example.test/qa-query-canceled');

INSERT INTO sjm_ops.public_job_site_allowlist(url,site_label,inspection_class,enabled)
VALUES ('https://jobs.example.test/qa-query-canceled','QA cancellation fixture','listing',true);

WITH b AS (
  INSERT INTO sjm_ops.browser_jobs
    (job_key,operation,target_url,state,completed_at,response_summary)
  VALUES (
    'qa-job-query-canceled','inspect','https://jobs.example.test/qa-query-canceled','done',
    clock_timestamp()-interval '1 minute',
    '{"passed":true,"submitted":false,"http_status":"200","semantic_status":"inspection_candidate_only","listing_visible":true,"application_form_visible":true,"challenge_detected":false,"final_url":"https://jobs.example.test/qa-query-canceled"}'
  )
  RETURNING id,completed_at
)
INSERT INTO sjm_ops.factory360_source_proofs_v1
  (proof_key,item_key,source_url,proof_kind,source_ref,observed_at,valid_through,evidence_scope,evidence_note)
SELECT
  'F360-PUBLIC-INSPECT-'||md5('qa-query-canceled:'||b.id::text),
  'qa-query-canceled','https://jobs.example.test/qa-query-canceled','official_job_listing',
  'official:https://jobs.example.test/qa-query-canceled#sjm-browser-inspection-'||b.id::text,
  b.completed_at,b.completed_at+interval '2 days',
  'public_job_listing_only',repeat('verified public listing evidence ',4)
FROM b;

INSERT INTO sjm_ops.factory360_events_v1
  (item_key,station_no,outcome,before_state,after_state,next_station,diagnostic)
VALUES
  ('qa-query-canceled',3,'pass','blocked','blocked',4,'confirmed-stage-3-before-query-cancel-test');

CREATE OR REPLACE FUNCTION sjm_ops.qa_inject_query_canceled_v1()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO 'pg_catalog','sjm_ops'
AS $cancel$
BEGIN
  IF NEW.item_key='qa-query-canceled'
     AND NEW.station_no=4
     AND NEW.outcome='pass' THEN
    RAISE EXCEPTION 'isolated query cancellation during station-4 handoff'
      USING ERRCODE='57014';
  END IF;
  RETURN NEW;
END
$cancel$;

CREATE TRIGGER qa_inject_query_canceled
BEFORE INSERT ON sjm_ops.factory360_events_v1
FOR EACH ROW EXECUTE FUNCTION sjm_ops.qa_inject_query_canceled_v1();

DO $query_canceled$
DECLARE r jsonb;
BEGIN
  r := sjm_ops.factory360_public_proof_handoff_v1();

  IF (r->>'scoped_candidates_checked')::integer<>1
     OR (r->>'retryable_errors')::integer<>1
     OR (r->>'auto_retry_scheduled')::integer<>0
     OR (r->>'needs_review_errors')::integer<>1 THEN
    RAISE EXCEPTION 'query cancellation was not checkpointed for manual review: %',r;
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM jsonb_array_elements(r->'handoff_failures') f
    WHERE f->>'item_key'='qa-query-canceled'
      AND f->>'error_sqlstate'='57014'
      AND f->>'failure_code'='query_canceled_requires_review'
      AND f->>'retryable'='false'
      AND f->>'recovery_state'='needs_review'
      AND (f->>'attempt_count')::integer=1
  ) THEN
    RAISE EXCEPTION 'query-cancel failure report omitted its SQLSTATE or manual-review state: %',r;
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key='qa-query-canceled'
      AND last_confirmed_station=3
      AND resume_station=4
      AND failure_sqlstate='57014'
      AND failure_code='query_canceled_requires_review'
      AND status='needs_review'
      AND attempt_count=1
      AND next_retry_at IS NULL
  ) THEN
    RAISE EXCEPTION 'query cancellation did not persist a non-retrying recovery checkpoint';
  END IF;

  IF (SELECT current_station FROM sjm_ops.factory360_items_v1
      WHERE item_key='qa-query-canceled')<>4
     OR (SELECT count(*) FROM sjm_ops.factory360_events_v1
         WHERE item_key='qa-query-canceled' AND station_no=3 AND outcome='pass')<>1
     OR (SELECT count(*) FROM sjm_ops.factory360_events_v1
         WHERE item_key='qa-query-canceled' AND station_no=4 AND outcome='pass')<>0 THEN
    RAISE EXCEPTION 'query cancellation did not roll back partial station-4 writes';
  END IF;

  r := sjm_ops.factory360_public_proof_handoff_v1();
  IF (r->>'scoped_candidates_checked')::integer<>0 THEN
    RAISE EXCEPTION 'query-canceled item was automatically retried after manual-review checkpoint: %',r;
  END IF;

  IF (SELECT count(*) FROM sjm_ops.official_application_receipts_v1)<>0
     OR (SELECT count(*) FROM sjm_ops.application_submission_claims_v1)<>0 THEN
    RAISE EXCEPTION 'query-cancel test touched receipt or submission-claim storage';
  END IF;

  RAISE NOTICE 'PASS: SQLSTATE 57014 is caught explicitly despite WHEN OTHERS exclusion';
  RAISE NOTICE 'PASS: query cancellation preserves station 3 and rolls back partial station-4 writes';
  RAISE NOTICE 'PASS: query cancellation is recorded for manual review, not retried every cron tick';
END
$query_canceled$;

-- Persist a fresh, isolated candidate for a two-session advisory-lock test.
BEGIN;
INSERT INTO sjm_ops.factory360_items_v1
  (item_key,item_kind,origin_case_key,is_synthetic,current_station,run_state)
VALUES
  ('qa-concurrent','empleo','radar1:qa-concurrent',false,4,'blocked');

INSERT INTO sjm_ops.cases
  (case_key,project_key,lane,entity,program,cycle,status,source_url)
VALUES
  ('radar1:qa-concurrent','commercial','radar','QA concurrent','QA','fixture',
   'eligibility_review','https://jobs.example.test/qa-concurrent');

INSERT INTO sjm_ops.public_job_site_allowlist(url,site_label,inspection_class,enabled)
VALUES ('https://jobs.example.test/qa-concurrent','QA concurrent fixture','listing',true);

WITH b AS (
  INSERT INTO sjm_ops.browser_jobs
    (job_key,operation,target_url,state,completed_at,response_summary)
  VALUES (
    'qa-job-concurrent','inspect','https://jobs.example.test/qa-concurrent','done',
    clock_timestamp()-interval '5 seconds',
    '{"passed":true,"submitted":false,"http_status":"200","semantic_status":"inspection_candidate_only","listing_visible":true,"application_form_visible":true,"challenge_detected":false,"final_url":"https://jobs.example.test/qa-concurrent"}'
  )
  RETURNING id,completed_at
)
INSERT INTO sjm_ops.factory360_source_proofs_v1
  (proof_key,item_key,source_url,proof_kind,source_ref,observed_at,valid_through,evidence_scope,evidence_note)
SELECT
  'F360-PUBLIC-INSPECT-'||md5('qa-concurrent:'||b.id::text),
  'qa-concurrent','https://jobs.example.test/qa-concurrent','official_job_listing',
  'official:https://jobs.example.test/qa-concurrent#sjm-browser-inspection-'||b.id::text,
  b.completed_at,b.completed_at+interval '2 days',
  'public_job_listing_only',repeat('verified public listing evidence ',4)
FROM b;

INSERT INTO sjm_ops.factory360_events_v1
  (item_key,station_no,outcome,before_state,after_state,next_station,diagnostic)
VALUES
  ('qa-concurrent',3,'pass','blocked','blocked',4,'confirmed-stage-3-before-concurrency-test');

CREATE OR REPLACE FUNCTION sjm_ops.qa_delay_concurrent_handoff_v1()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO 'pg_catalog','sjm_ops'
AS $delay$
BEGIN
  PERFORM pg_sleep(4);
  RETURN NEW;
END
$delay$;

CREATE TRIGGER qa_delay_concurrent_handoff
BEFORE INSERT ON sjm_ops.factory360_events_v1
FOR EACH ROW
WHEN (NEW.item_key='qa-concurrent' AND NEW.station_no=4 AND NEW.outcome='pass')
EXECUTE FUNCTION sjm_ops.qa_delay_concurrent_handoff_v1();

COMMIT;
