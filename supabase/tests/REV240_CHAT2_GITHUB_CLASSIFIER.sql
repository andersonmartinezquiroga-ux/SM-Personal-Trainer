\set ON_ERROR_STOP on

-- PostgreSQL 17 isolated fixture. Synthetic source rows only.
-- The real cron #43 call chain is verified read-only in production:
-- c360_pulse_15m_command_center_v1 -> c360_refresh_sources_with_memory_v1
-- -> c360_refresh_sources_v1 -> c360_upsert_record_v1.
-- This fixture exercises the existing GitHub adapter/view and the same upsert key.
BEGIN;
CREATE SCHEMA sjm_ops;

CREATE TABLE sjm_ops.control360_registry_v1 (
  source_system text NOT NULL,
  source_id text NOT NULL,
  source_hash text NOT NULL,
  semantic_hash text NOT NULL,
  payload jsonb NOT NULL,
  detected_radar smallint,
  radar_method text NOT NULL,
  last_seen_at timestamptz NOT NULL DEFAULT now(),
  last_changed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(source_system,source_id)
);
CREATE TABLE sjm_ops.control360_change_log_v1 (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  source_system text NOT NULL,
  source_id text NOT NULL,
  operation text NOT NULL,
  payload jsonb NOT NULL
);
CREATE TABLE sjm_ops.radar_github_observations (
  source_id text PRIMARY KEY,
  project_key text NOT NULL,
  kind text NOT NULL,
  opportunity_name text NOT NULL,
  official_url text NOT NULL,
  signal text NOT NULL,
  checked_at timestamptz NOT NULL,
  http_status integer,
  source_sha256 text,
  access_error text,
  eligibility_note text,
  formal_submission_verified boolean NOT NULL DEFAULT false,
  eligibility_verified boolean NOT NULL DEFAULT false
);
CREATE VIEW sjm_ops.control360_sources_v1 AS
SELECT
  'radar_github_observations'::text AS source_system,
  t.source_id,
  jsonb_build_object(
    'organization',split_part(t.official_url,'/',3),
    'program',t.opportunity_name,
    'status','identified',
    'source_url',t.official_url,
    'kind',t.kind,
    'project',t.project_key,
    'availability_signal',t.signal,
    'http_status',t.http_status,
    'source_sha256',t.source_sha256,
    'access_error',t.access_error,
    'eligibility_note',t.eligibility_note,
    'checked_at',t.checked_at,
    'source_reported_submission_verified',t.formal_submission_verified,
    'source_reported_eligibility_verified',t.eligibility_verified
  ) AS payload
FROM sjm_ops.radar_github_observations t;

-- Candidate classifier migration under test.
\i supabase/migrations/20261211070000_radar_rev240_chat2_github_regional_classifier.sql

CREATE FUNCTION sjm_ops.qa_assert(p_ok boolean,p_message text)
RETURNS boolean LANGUAGE plpgsql AS $assert$
BEGIN
  IF NOT coalesce(p_ok,false) THEN RAISE EXCEPTION '%',p_message; END IF;
  RETURN true;
END
$assert$;

-- Existing source-identity dedup contract: one registry row per
-- (source_system,source_id), and volatile checked_at changes are not new cases.
CREATE FUNCTION sjm_ops.c360_upsert_record_v1(
  p_system text,p_id text,p_payload jsonb,p_radar smallint DEFAULT NULL
)
RETURNS boolean LANGUAGE plpgsql
SET search_path TO 'pg_catalog','sjm_ops'
AS $function$
DECLARE
  full_hash text;
  meaningful_hash text;
  detected smallint;
  previous_semantic text;
  previous_radar smallint;
  changed boolean:=false;
BEGIN
  full_hash:=md5(p_payload::text);
  meaningful_hash:=md5((p_payload-'updated_at'-'last_checked'-'checked_at'
    -'last_verified_at'-'evidence_checked_at'-'last_reconciled_at'
    -'recorded_at'-'last_inspection_at')::text);
  detected:=coalesce(p_radar,sjm_ops.c360_detect_radar_v1(p_system,p_id,p_payload));
  SELECT semantic_hash,detected_radar INTO previous_semantic,previous_radar
  FROM sjm_ops.control360_registry_v1
  WHERE source_system=p_system AND source_id=p_id FOR UPDATE;
  changed:=previous_semantic IS NULL
    OR previous_semantic IS DISTINCT FROM meaningful_hash
    OR previous_radar IS DISTINCT FROM detected;
  INSERT INTO sjm_ops.control360_registry_v1
    (source_system,source_id,source_hash,semantic_hash,payload,detected_radar,radar_method)
  VALUES(p_system,p_id,full_hash,meaningful_hash,p_payload,detected,
    CASE WHEN p_radar IS NOT NULL THEN 'explicit'
         WHEN detected IS NULL THEN 'unassigned' ELSE 'derived' END)
  ON CONFLICT(source_system,source_id) DO UPDATE
    SET last_seen_at=now(),
        last_changed_at=CASE
          WHEN sjm_ops.control360_registry_v1.semantic_hash IS DISTINCT FROM excluded.semantic_hash
            OR sjm_ops.control360_registry_v1.detected_radar IS DISTINCT FROM excluded.detected_radar
          THEN now() ELSE sjm_ops.control360_registry_v1.last_changed_at END,
        source_hash=excluded.source_hash,
        semantic_hash=excluded.semantic_hash,
        payload=excluded.payload,
        detected_radar=excluded.detected_radar,
        radar_method=excluded.radar_method;
  IF changed THEN
    INSERT INTO sjm_ops.control360_change_log_v1(source_system,source_id,operation,payload)
    VALUES(p_system,p_id,CASE WHEN previous_semantic IS NULL THEN 'created' ELSE 'updated' END,p_payload);
  END IF;
  RETURN changed;
END
$function$;

-- Existing scheduled refresh loop, narrowed to this connector's source view.
CREATE FUNCTION sjm_ops.c360_refresh_sources_v1()
RETURNS jsonb LANGUAGE plpgsql
SET search_path TO 'pg_catalog','sjm_ops'
AS $function$
DECLARE
  row_ record;
  visited integer:=0;
  changed_count integer:=0;
BEGIN
  FOR row_ IN SELECT source_system,source_id,payload
              FROM sjm_ops.control360_sources_v1 WHERE source_id IS NOT NULL
  LOOP
    visited:=visited+1;
    IF sjm_ops.c360_upsert_record_v1(row_.source_system,row_.source_id,row_.payload,NULL) THEN
      changed_count:=changed_count+1;
    END IF;
  END LOOP;
  RETURN jsonb_build_object('visited',visited,'updated',changed_count,'externalActions',0);
END
$function$;

-- Thin test entry point for the already-scheduled refresh path.
CREATE FUNCTION sjm_ops.c360_pulse_15m_command_center_v1()
RETURNS jsonb LANGUAGE sql
AS $function$
  SELECT sjm_ops.c360_refresh_sources_v1()
$function$;

SELECT sjm_ops.qa_assert(
  sjm_ops.c360_detect_radar_v1('radar_github_observations','qa-latam',
    jsonb_build_object('program','MSR Project - Spanish (LATAM) Culture Expert')) IS NOT DISTINCT FROM 1,
  'LATAM title did not route to Radar 1');
SELECT sjm_ops.qa_assert(
  sjm_ops.c360_detect_radar_v1('radar_github_observations','qa-official-colombia',
    jsonb_build_object('program','AI Trainers Network - Spanish',
      'eligibility_note','Official posting lists Colombia. Verify English and equipment.')) IS NOT DISTINCT FROM 1,
  'positive official Colombia evidence did not route to Radar 1');
SELECT sjm_ops.qa_assert(
  sjm_ops.c360_detect_radar_v1('radar_github_observations','qa-colombian',
    jsonb_build_object('program','Remote Work From Home: Record Colombian Spanish')) IS NOT DISTINCT FROM 1,
  'Colombian demonym did not route to Radar 1');
SELECT sjm_ops.qa_assert(
  sjm_ops.c360_detect_radar_v1('radar_github_observations','qa-transperfect-audio',
    jsonb_build_object('program','Audio QA Reviewer Spanish Colombia')) IS NOT DISTINCT FROM 1,
  'TransPerfect Colombia listing title did not route to Radar 1');
SELECT sjm_ops.qa_assert(
  sjm_ops.c360_detect_radar_v1('radar_github_observations','qa-transperfect-voice',
    jsonb_build_object('program','Voice Director Spanish Colombia')) IS NOT DISTINCT FROM 1,
  'TransPerfect voice director listing title did not route to Radar 1');
SELECT sjm_ops.qa_assert(
  sjm_ops.c360_detect_radar_v1('radar_github_observations','qa-welo-automotive',
    jsonb_build_object('program','English to Spanish (Latin America) Automotive Linguist')) IS NOT DISTINCT FROM 1,
  'Latin America automotive linguist listing title did not route to Radar 1');
SELECT sjm_ops.qa_assert(
  sjm_ops.c360_detect_radar_v1('radar_github_observations','qa-techstars',
    jsonb_build_object('program','Techstars Anywhere')) IS NOT DISTINCT FROM 2,
  'existing Techstars Radar 2 rule changed');
SELECT sjm_ops.qa_assert(
  sjm_ops.c360_detect_radar_v1('radar_github_observations','qa-us-precedence',
    jsonb_build_object('country','United States','program','Spanish coach in Colombia')) IS NOT DISTINCT FROM 2,
  'explicit United States location did not retain precedence');
SELECT sjm_ops.qa_assert(
  sjm_ops.c360_detect_radar_v1('radar_github_observations','qa-negative-colombia',
    jsonb_build_object('program','Generic Spanish evaluator',
      'eligibility_note','Official posting does not list Colombia, only U.S. residents are eligible.')) IS NULL,
  'negative Colombia evidence was incorrectly accepted');
SELECT sjm_ops.qa_assert(
  sjm_ops.c360_detect_radar_v1('radar_github_observations','qa-global',
    jsonb_build_object('program','Welo Data global contributor community',
      'eligibility_note','Individual offers require separate review.')) IS NULL,
  'global opportunity without regional evidence was assigned');
SELECT sjm_ops.qa_assert(
  sjm_ops.c360_detect_radar_v1('radar_chat_1','qa-explicit-radar-1','{}'::jsonb) IS NOT DISTINCT FROM 1,
  'explicit radar_chat_1 routing changed');

-- Synthetic feed: four Radar 1 observations, one Radar 2, three safely unassigned.
INSERT INTO sjm_ops.radar_github_observations
  (source_id,project_key,kind,opportunity_name,official_url,signal,checked_at,
   http_status,source_sha256,access_error,eligibility_note,
   formal_submission_verified,eligibility_verified)
VALUES
 ('qa-welo-latam','income','job','MSR Project - Spanish (LATAM) Culture Expert',
  'https://jobs.lever.co/example/qa-welo-latam','active','2026-12-11 03:28:50+00',
  200,'sha-1',NULL,'Official posting lists Colombia. Verify English.',false,false),
 ('qa-welo-colombia','income','job','AI Trainers Network - Spanish',
  'https://jobs.lever.co/example/qa-welo-colombia','active','2026-12-11 03:28:50+00',
  200,'sha-2',NULL,'Official posting lists Colombia. Verify payment.',false,false),
 ('qa-colombian','income','job','Remote Work From Home: Record Colombian Spanish',
  'https://jobs.lever.co/example/qa-colombian','active','2026-12-11 03:28:50+00',
  200,'sha-3',NULL,'Colombian Spanish project. Consent requires review.',false,false),
 ('qa-hydrus-colombia','income','job','Hydrus - Session Director - Spanish (Colombia)',
  'https://jobs.lever.co/example/qa-hydrus-colombia','active','2026-12-11 03:28:50+00',
  200,'sha-4',NULL,'Official posting lists Colombia. Verify role.',false,false),
 ('qa-techstars','human','accelerator','Techstars Anywhere',
  'https://www.techstars.com/accelerators/anywhere','visible','2026-12-11 03:28:50+00',
  200,'sha-5',NULL,'Global accelerator. Check previous application.',false,false),
 ('qa-awesome','human','grant','Awesome Foundation chapters',
  'https://www.awesomefoundation.org/en','visible','2026-12-11 03:28:50+00',
  200,'sha-6',NULL,'Chapter fit requires separate review.',false,false),
 ('qa-welo-global','income','job','Welo Data global contributor community',
  'https://welodata.ai/join-the-community/','visible','2026-12-11 03:28:50+00',
  200,'sha-7',NULL,'Individual offers require separate review.',false,false),
 ('qa-negative','income','job','Generic Spanish language evaluator',
  'https://jobs.lever.co/example/qa-negative','active','2026-12-11 03:28:50+00',
  200,'sha-8',NULL,'Official posting does not list Colombia, only U.S. residents.',false,false)
ON CONFLICT(source_id) DO UPDATE
  SET checked_at=excluded.checked_at,source_sha256=excluded.source_sha256,
      eligibility_note=excluded.eligibility_note;

WITH sync AS (
  SELECT sjm_ops.c360_pulse_15m_command_center_v1() AS result
)
SELECT sjm_ops.qa_assert(
  (result->>'visited')::integer=8 AND (result->>'updated')::integer=8,
  'first scheduled refresh did not create exactly eight registry rows')
FROM sync;

-- Replay the same source IDs with only checked_at changed.
UPDATE sjm_ops.radar_github_observations
SET checked_at=checked_at+interval '1 minute';

WITH sync AS (
  SELECT sjm_ops.c360_pulse_15m_command_center_v1() AS result
)
SELECT sjm_ops.qa_assert(
  (result->>'visited')::integer=8 AND (result->>'updated')::integer=0,
  'replayed scheduled refresh was not idempotent')
FROM sync;
SELECT sjm_ops.qa_assert(
  (SELECT count(*) FROM sjm_ops.radar_github_observations)=8,
  'source connector created duplicate observation rows');
SELECT sjm_ops.qa_assert(
  (SELECT count(*) FROM sjm_ops.control360_registry_v1
   WHERE source_system='radar_github_observations')=8,
  'central registry created duplicate source identities');
SELECT sjm_ops.qa_assert(
  (SELECT count(*) FROM sjm_ops.control360_change_log_v1
   WHERE source_system='radar_github_observations' AND operation='created')=8
  AND (SELECT count(*) FROM sjm_ops.control360_change_log_v1
   WHERE source_system='radar_github_observations' AND operation='updated')=0,
  'replay created duplicate change-log events');
SELECT sjm_ops.qa_assert(
  (SELECT count(*) FROM sjm_ops.control360_registry_v1
   WHERE source_system='radar_github_observations' AND detected_radar=1)=4,
  'expected four Radar 1 observations');
SELECT sjm_ops.qa_assert(
  (SELECT count(*) FROM sjm_ops.control360_registry_v1
   WHERE source_system='radar_github_observations' AND detected_radar=2)=1,
  'existing Radar 2 assignment was not preserved');
SELECT sjm_ops.qa_assert(
  (SELECT count(*) FROM sjm_ops.control360_registry_v1
   WHERE source_system='radar_github_observations' AND detected_radar IS NULL)=3,
  'global or negative-evidence observations should remain unassigned');

DROP SCHEMA sjm_ops CASCADE;
COMMIT;
SELECT 'PASS: PostgreSQL 17 isolated classifier and scheduled-sync replay deduplication' AS result;
