\set ON_ERROR_STOP on

-- Disposable PostgreSQL 17 regression for the existing Radar GitHub -> C360
-- scheduled sync path. This fixture contains synthetic feed rows only.
CREATE SCHEMA sjm_ops;

CREATE TABLE sjm_ops.control360_registry_v1 (
  source_system text NOT NULL,
  source_id text NOT NULL,
  source_hash text NOT NULL,
  semantic_hash text NOT NULL,
  payload jsonb NOT NULL,
  detected_radar smallint CHECK (detected_radar BETWEEN 1 AND 6 OR detected_radar IS NULL),
  radar_method text NOT NULL DEFAULT 'unassigned',
  first_ingested_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz NOT NULL DEFAULT now(),
  last_changed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (source_system, source_id)
);

CREATE TABLE sjm_ops.control360_change_log_v1 (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  source_system text NOT NULL,
  source_id text NOT NULL,
  source_hash text NOT NULL,
  operation text NOT NULL CHECK (operation IN ('created','updated')),
  recorded_at timestamptz NOT NULL DEFAULT now(),
  payload jsonb NOT NULL
);

CREATE TABLE sjm_ops.control360_assignments_v1 (
  source_system text NOT NULL,
  source_id text NOT NULL,
  radar_id smallint NOT NULL CHECK (radar_id BETWEEN 1 AND 6),
  basis text NOT NULL,
  assigned_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (source_system, source_id)
);

CREATE TABLE sjm_ops.control360_source_health_v1 (
  source_name text PRIMARY KEY,
  source_kind text NOT NULL,
  last_success_at timestamptz,
  last_error text,
  last_record_count integer NOT NULL DEFAULT 0,
  checked_at timestamptz
);

CREATE TABLE sjm_ops.radar_github_observations (
  source_id text PRIMARY KEY,
  project_key text NOT NULL,
  kind text NOT NULL,
  opportunity_name text NOT NULL,
  official_url text NOT NULL,
  signal text NOT NULL,
  checked_at timestamptz NOT NULL,
  imported_at timestamptz NOT NULL DEFAULT now(),
  http_status integer,
  source_sha256 text,
  access_error text,
  eligibility_note text,
  formal_submission_verified boolean NOT NULL DEFAULT false,
  eligibility_verified boolean NOT NULL DEFAULT false
);

CREATE OR REPLACE VIEW sjm_ops.control360_sources_v1 AS
SELECT
  'radar_github_observations'::text AS source_system,
  t.source_id,
  jsonb_build_object(
    'organization', split_part(t.official_url, '/', 3),
    'program', t.opportunity_name,
    'status', 'identified',
    'source_url', t.official_url,
    'kind', t.kind,
    'project', t.project_key,
    'availability_signal', t.signal,
    'http_status', t.http_status,
    'source_sha256', t.source_sha256,
    'access_error', t.access_error,
    'eligibility_note', t.eligibility_note,
    'checked_at', t.checked_at,
    'source_reported_submission_verified', t.formal_submission_verified,
    'source_reported_eligibility_verified', t.eligibility_verified,
    'source_note', 'GitHub official public source observation. Not a formal application receipt.',
    'next_action', 'Verify current eligibility, application requirements and previous receipts. Never auto-submit solely on this signal.'
  ) AS payload
FROM sjm_ops.radar_github_observations t;

-- Exact deployed classifier baseline; the migration below is the only candidate
-- change under test.
CREATE OR REPLACE FUNCTION sjm_ops.c360_detect_radar_v1(p_source text, p_id text, p_data jsonb)
RETURNS smallint
LANGUAGE plpgsql
IMMUTABLE
SET search_path TO ''
AS $function$
DECLARE
  country text := lower(coalesce(p_data->>'country', p_data->>'region', ''));
  label text := lower(concat_ws(' ',
    p_id, p_data->>'original_key', p_data->>'source_key', p_data->>'case_key',
    p_data->>'entity', p_data->>'organization', p_data->>'program',
    p_data->>'program_label', p_data->>'title', p_data->>'role_label',
    p_data->>'employer_label'
  ));
BEGIN
  IF p_source='radar3_candidates' OR p_source='radar3_alerts' THEN RETURN 3; END IF;
  IF p_source ~ '^radar_chat_[1-6]$' THEN
    RETURN substring(p_source from '([1-6])$')::smallint;
  END IF;
  IF p_source='airtable_opportunities' AND p_data->>'original_key' LIKE 'radar6x7-%' THEN RETURN 6; END IF;
  IF p_source='airtable_opportunities' AND p_data->>'original_key' LIKE 'radar-latam-%' THEN RETURN 1; END IF;
  IF label ~ '(^|[^a-z])radar1[:_-]' THEN RETURN 1; END IF;
  IF label ~ '(^|[^a-z])radar2[:_-]' THEN RETURN 2; END IF;
  IF label ~ '(^|[^a-z])radar3[:_-]' THEN RETURN 3; END IF;
  IF label ~ '(^|[^a-z])radar4[:_-]' THEN RETURN 4; END IF;
  IF label ~ '(^|[^a-z])radar5[:_-]' THEN RETURN 5; END IF;
  IF label ~ '(^|[^a-z])radar6[:_-]' THEN RETURN 6; END IF;
  IF country ~ '(colombia|chile|méxico|mexico|perú|peru|brasil|argentina|costa rica|latino|caribe)' THEN RETURN 1; END IF;
  IF country ~ '(estados unidos|united states|^usa$|canadá|canada)' THEN RETURN 2; END IF;
  IF country ~ '(europa|italia|noruega|reino unido|francia|alemania|españa)' THEN RETURN 3; END IF;
  IF country ~ '(oriente medio|arabia saudita|emiratos|catar|omán|oman|egypt|egipto|morocco|marruecos)' THEN RETURN 4; END IF;
  IF country ~ '(asia|oceanía|china|japón|japan|australia|nueva zelanda|korea|corea|india)' THEN RETURN 5; END IF;
  IF country ~ '(sudáfrica|sudafrica|south africa|kenia|kenya|nigeria|ghana|uganda|ruanda|rwanda)' THEN RETURN 6; END IF;
  IF label ~ '(^|[^a-z])ypai([^a-z]|$)' THEN
    IF label ~ 'ypai[^[:space:]]*-co-[0-9]+' THEN RETURN 1; END IF;
    RETURN NULL;
  END IF;
  IF label ~ 'wmf|we make future|ai for future|aifestival' THEN RETURN 3; END IF;
  IF label ~ 'nba launchpad|techstars|amd developer|nvidia inception|mit solve' THEN RETURN 2; END IF;
  IF label ~ 'beeah|future pioneers award|future health.*abu dhabi|itlaq|mostaql|ureed|one million startups' THEN RETURN 4; END IF;
  IF label ~ 'pcbway|jlcpcb|elecrow|apnic|isif asia' THEN RETURN 5; END IF;
  IF label ~ 'zindi|terawork|selar' THEN RETURN 6; END IF;
  IF label ~ 'incae|invertec|tauret|gaming tools|compumax|fundación click|fundacion click|colnodo|mintic|innpulsa|cámara de comercio de bogotá' THEN RETURN 1; END IF;
  RETURN NULL;
END
$function$;

-- Exact deployed central upsert contract: source_system + source_id is the key,
-- and checked_at/last_seen-only refreshes do not create change-log events.
CREATE OR REPLACE FUNCTION sjm_ops.c360_upsert_record_v1(
  p_system text,
  p_id text,
  p_payload jsonb,
  p_radar smallint DEFAULT NULL
)
RETURNS boolean
LANGUAGE plpgsql
SET search_path TO 'pg_catalog', 'sjm_ops'
AS $function$
DECLARE
  full_hash text;
  meaningful_hash text;
  detected smallint;
  previous_semantic text;
  previous_radar smallint;
  changed boolean := false;
BEGIN
  IF nullif(trim(p_system),'') IS NULL OR nullif(trim(p_id),'') IS NULL OR p_payload IS NULL THEN
    RAISE EXCEPTION 'Invalid source record';
  END IF;

  full_hash := md5(p_payload::text);
  meaningful_hash := md5((p_payload - 'updated_at' - 'last_checked' - 'checked_at' -
    'last_verified_at' - 'evidence_checked_at' - 'last_reconciled_at' -
    'recorded_at' - 'last_inspection_at')::text);
  detected := coalesce(p_radar, sjm_ops.c360_detect_radar_v1(p_system,p_id,p_payload));

  SELECT semantic_hash,detected_radar
    INTO previous_semantic,previous_radar
    FROM sjm_ops.control360_registry_v1
   WHERE source_system=p_system AND source_id=p_id
   FOR UPDATE;

  changed := (previous_semantic IS NULL
    OR previous_semantic IS DISTINCT FROM meaningful_hash
    OR previous_radar IS DISTINCT FROM detected);

  INSERT INTO sjm_ops.control360_registry_v1
    (source_system,source_id,source_hash,semantic_hash,payload,detected_radar,radar_method)
  VALUES
    (p_system,p_id,full_hash,meaningful_hash,p_payload,detected,
     CASE WHEN p_radar IS NOT NULL THEN 'explicit'
          WHEN detected IS NULL THEN 'unassigned' ELSE 'derived' END)
  ON CONFLICT(source_system,source_id) DO UPDATE
    SET last_seen_at=now(),
        last_changed_at=CASE
          WHEN control360_registry_v1.semantic_hash IS DISTINCT FROM excluded.semantic_hash
            OR control360_registry_v1.detected_radar IS DISTINCT FROM excluded.detected_radar
          THEN now() ELSE control360_registry_v1.last_changed_at END,
        source_hash=excluded.source_hash,
        semantic_hash=excluded.semantic_hash,
        payload=excluded.payload,
        detected_radar=excluded.detected_radar,
        radar_method=excluded.radar_method;

  IF changed THEN
    INSERT INTO sjm_ops.control360_change_log_v1
      (source_system,source_id,source_hash,operation,payload)
    VALUES
      (p_system,p_id,meaningful_hash,
       CASE WHEN previous_semantic IS NULL THEN 'created' ELSE 'updated' END,p_payload);
  END IF;
  RETURN changed;
END
$function$;

-- Exact deployed refresh path, narrowed only to the GitHub source view above.
CREATE OR REPLACE FUNCTION sjm_ops.c360_refresh_sources_v1()
RETURNS jsonb
LANGUAGE plpgsql
SET search_path TO 'pg_catalog', 'sjm_ops'
AS $function$
DECLARE
  row_ record;
  visited integer := 0;
  changed_count integer := 0;
  unmapped integer;
  reconciled integer := 0;
BEGIN
  FOR row_ IN
    SELECT source_system,source_id,payload
    FROM sjm_ops.control360_sources_v1
    WHERE source_id IS NOT NULL
  LOOP
    visited := visited+1;
    IF sjm_ops.c360_upsert_record_v1(row_.source_system,row_.source_id,row_.payload,NULL) THEN
      changed_count := changed_count+1;
    END IF;
  END LOOP;

  WITH refs AS (
    SELECT r.source_system,r.source_id,
      coalesce(nullif(r.payload->>'case_key',''),
        CASE WHEN r.source_system='cases' THEN r.source_id END) AS case_key,
      coalesce(a.radar_id,r.detected_radar) AS radar,
      ((a.radar_id IS NOT NULL AND a.basis NOT LIKE 'AUTO_B3_CASE_MATCH:%'
          AND a.basis NOT LIKE '2026-12-04 B3:%')
        OR r.radar_method IN ('explicit','official_verified_original','official_public_listing_review')) AS authoritative
    FROM sjm_ops.control360_registry_v1 r
    LEFT JOIN sjm_ops.control360_assignments_v1 a USING(source_system,source_id)
  ),
  consensus AS (
    SELECT case_key,min(radar) AS radar,count(DISTINCT radar) AS regions,
      bool_or(authoritative AND radar IS NOT NULL) AS verified
    FROM refs
    WHERE case_key IS NOT NULL
    GROUP BY 1
  )
  INSERT INTO sjm_ops.control360_assignments_v1
    (source_system,source_id,radar_id,basis,assigned_at)
  SELECT r.source_system,r.source_id,c.radar,
    'AUTO_B3_CASE_MATCH: same exact case_key, authoritative regional evidence and no observed conflict',now()
  FROM refs r
  JOIN consensus c USING(case_key)
  WHERE r.radar IS NULL
    AND r.source_system IN ('cases','application_pipeline','official_application_receipts')
    AND c.regions=1 AND c.verified
  ON CONFLICT(source_system,source_id) DO NOTHING;
  GET DIAGNOSTICS reconciled=ROW_COUNT;

  SELECT count(*)::integer INTO unmapped
  FROM sjm_ops.control360_registry_v1 t
  LEFT JOIN sjm_ops.control360_assignments_v1 a USING(source_system,source_id)
  WHERE coalesce(a.radar_id,t.detected_radar) IS NULL;

  INSERT INTO sjm_ops.control360_source_health_v1
    (source_name,source_kind,last_success_at,last_record_count,checked_at,last_error)
  VALUES ('supabase','automatic',now(),visited,now(),NULL)
  ON CONFLICT(source_name) DO UPDATE
    SET last_success_at=excluded.last_success_at,
        last_record_count=excluded.last_record_count,
        checked_at=excluded.checked_at,
        last_error=NULL;

  RETURN jsonb_build_object(
    'visited',visited,'updated',changed_count,
    'reconciledRegionalReferences',reconciled,
    'unmapped',unmapped,'checkedAt',now()
  );
END
$function$;

CREATE TABLE sjm_ops.incidents (
  fingerprint text PRIMARY KEY,
  severity text,
  status text,
  description text,
  last_seen timestamptz,
  resolved_at timestamptz
);

CREATE OR REPLACE FUNCTION sjm_ops.kairos_memory_capture_v1()
RETURNS jsonb
LANGUAGE sql
AS $function$
  SELECT jsonb_build_object('status','ok','externalActions',0)
$function$;

-- Exact deployed wrapper called by scheduled job 43 through the existing
-- c360_pulse_15m_command_center_v1() entry point.
CREATE OR REPLACE FUNCTION sjm_ops.c360_refresh_sources_with_memory_v1()
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'pg_catalog', 'pg_temp'
AS $function$
DECLARE
  refreshed jsonb;
  recorded jsonb;
  err text;
BEGIN
  refreshed := sjm_ops.c360_refresh_sources_v1();
  BEGIN
    recorded := sjm_ops.kairos_memory_capture_v1();
    UPDATE sjm_ops.incidents
       SET status='resolved',resolved_at=clock_timestamp(),last_seen=clock_timestamp()
     WHERE fingerprint='kairos-operational-memory-capture' AND status='open';
  EXCEPTION WHEN OTHERS THEN
    GET STACKED DIAGNOSTICS err=message_text;
    INSERT INTO sjm_ops.incidents(fingerprint,severity,status,description,last_seen)
    VALUES('kairos-operational-memory-capture','warning','open',
      'Memoria operativa no actualizada: '||left(err,110),clock_timestamp())
    ON CONFLICT(fingerprint) DO UPDATE
      SET status='open',severity='warning',description=excluded.description,
          last_seen=excluded.last_seen,resolved_at=NULL;
    recorded := jsonb_build_object('status','failed','externalActions',0);
  END;
  RETURN jsonb_build_object('registry',refreshed,'memory',recorded,'externalActions',0);
END
$function$;

-- Apply the single candidate migration under test.
\i supabase/migrations/20261211070000_radar_rev240_chat2_github_regional_classifier.sql

-- Classifier regressions: regional fields, positive official evidence, and
-- explicit country precedence must all be preserved.
DO $classifier$
BEGIN
  IF sjm_ops.c360_detect_radar_v1(
      'radar_github_observations','qa-latam',
      jsonb_build_object('program','MSR Project - Spanish (LATAM) Culture Expert')
    ) IS DISTINCT FROM 1 THEN
    RAISE EXCEPTION 'LATAM title did not route to Radar 1';
  END IF;

  IF sjm_ops.c360_detect_radar_v1(
      'radar_github_observations','qa-official-colombia',
      jsonb_build_object('program','AI Trainers Network - Spanish',
        'eligibility_note','Official posting lists Colombia. Verify English and equipment.')
    ) IS DISTINCT FROM 1 THEN
    RAISE EXCEPTION 'positive official Colombia evidence did not route to Radar 1';
  END IF;

  IF sjm_ops.c360_detect_radar_v1(
      'radar_github_observations','qa-colombian',
      jsonb_build_object('program','Remote Work From Home: Record Colombian Spanish')
    ) IS DISTINCT FROM 1 THEN
    RAISE EXCEPTION 'Colombian demonym did not route to Radar 1';
  END IF;

  IF sjm_ops.c360_detect_radar_v1(
      'radar_github_observations','qa-techstars',
      jsonb_build_object('program','Techstars Anywhere')
    ) IS DISTINCT FROM 2 THEN
    RAISE EXCEPTION 'existing Techstars -> Radar 2 rule changed';
  END IF;

  IF sjm_ops.c360_detect_radar_v1(
      'radar_github_observations','qa-explicit-us',
      jsonb_build_object('country','United States','program','Spanish coach in Colombia')
    ) IS DISTINCT FROM 2 THEN
    RAISE EXCEPTION 'explicit United States location did not retain precedence';
  END IF;

  IF sjm_ops.c360_detect_radar_v1(
      'radar_github_observations','qa-negative-colombia',
      jsonb_build_object('program','Generic Spanish evaluator',
        'eligibility_note','Official posting does not list Colombia; only U.S. residents are eligible.')
    ) IS NOT NULL THEN
    RAISE EXCEPTION 'negative Colombia evidence was incorrectly accepted';
  END IF;

  IF sjm_ops.c360_detect_radar_v1(
      'radar_github_observations','qa-global',
      jsonb_build_object('program','Welo Data global contributor community',
        'eligibility_note','Individual offers require separate review.')
    ) IS NOT NULL THEN
    RAISE EXCEPTION 'global opportunity without regional evidence was assigned';
  END IF;

  IF sjm_ops.c360_detect_radar_v1('radar_chat_1','qa-explicit-radar-1','{}'::jsonb)
     IS DISTINCT FROM 1 THEN
    RAISE EXCEPTION 'explicit radar_chat_1 source routing changed';
  END IF;
END
$classifier$;

-- Synthetic feed fixture. The fields match the existing GitHub source view.
INSERT INTO sjm_ops.radar_github_observations
  (source_id,project_key,kind,opportunity_name,official_url,signal,checked_at,
   imported_at,http_status,source_sha256,access_error,eligibility_note,
   formal_submission_verified,eligibility_verified)
VALUES
  ('qa-welo-latam','income','job','MSR Project - Spanish (LATAM) Culture Expert',
   'https://jobs.lever.co/example/qa-welo-latam','active_in_official_feed',
   '2026-12-11 03:28:50+00','2026-12-11 06:00:00+00',200,'sha-qa-1',NULL,
   'Official posting lists Colombia. Verify English and equipment.',false,false),
  ('qa-welo-colombia','income','job','AI Trainers Network - Spanish',
   'https://jobs.lever.co/example/qa-welo-colombia','active_in_official_feed',
   '2026-12-11 03:28:50+00','2026-12-11 06:00:00+00',200,'sha-qa-2',NULL,
   'Official posting lists Colombia. Verify language and payment conditions.',false,false),
  ('qa-colombian','income','job','Remote Work From Home: Record Colombian Spanish',
   'https://jobs.lever.co/example/qa-colombian','active_in_official_feed',
   '2026-12-11 03:28:50+00','2026-12-11 06:00:00+00',200,'sha-qa-3',NULL,
   'Colombian Spanish project. Consent and payment require separate review.',false,false),
  ('qa-hydrus-colombia','income','job','Hydrus - Session Director - Spanish (Colombia)',
   'https://jobs.lever.co/example/qa-hydrus-colombia','active_in_official_feed',
   '2026-12-11 03:28:50+00','2026-12-11 06:00:00+00',200,'sha-qa-4',NULL,
   'Official posting lists Colombia. Verify role requirements.',false,false),
  ('qa-techstars','human','accelerator','Techstars Anywhere',
   'https://www.techstars.com/accelerators/anywhere','application_route_visible',
   '2026-12-11 03:28:50+00','2026-12-11 06:00:00+00',200,'sha-qa-5',NULL,
   'Global accelerator; prior application must be checked before any action.',false,false),
  ('qa-awesome','human','grant','Awesome Foundation — chapters',
   'https://www.awesomefoundation.org/en','application_route_visible',
   '2026-12-11 03:28:50+00','2026-12-11 06:00:00+00',200,'sha-qa-6',NULL,
   'Chapter fit and any prior submission require separate review.',false,false),
  ('qa-welo-global','income','job','Welo Data — AI work community',
   'https://welodata.ai/join-the-community/','application_route_visible',
   '2026-12-11 03:28:50+00','2026-12-11 06:00:00+00',200,'sha-qa-7',NULL,
   'Account, assessments and individual offers require separate review.',false,false),
  ('qa-negative','income','job','Generic Spanish language evaluator',
   'https://jobs.lever.co/example/qa-negative','active_in_official_feed',
   '2026-12-11 03:28:50+00','2026-12-11 06:00:00+00',200,'sha-qa-8',NULL,
   'Official posting does not list Colombia; only U.S. residents are eligible.',false,false)
ON CONFLICT(source_id) DO UPDATE
  SET checked_at=excluded.checked_at,
      imported_at=excluded.imported_at,
      source_sha256=excluded.source_sha256,
      eligibility_note=excluded.eligibility_note;

-- First scheduled-sync pass creates one central record per source identity.
DO $first_sync$
DECLARE
  result jsonb;
BEGIN
  result := sjm_ops.c360_refresh_sources_with_memory_v1();
  IF (result->'registry'->>'visited')::integer <> 8
     OR (result->'registry'->>'updated')::integer <> 8 THEN
    RAISE EXCEPTION 'first scheduled sync did not create exactly eight registry records: %',result;
  END IF;
END
$first_sync$;

-- Replay the exact same eight source IDs with a newer checked_at timestamp.
-- The GitHub observation PK and the central registry PK must both upsert.
INSERT INTO sjm_ops.radar_github_observations
  (source_id,project_key,kind,opportunity_name,official_url,signal,checked_at,
   imported_at,http_status,source_sha256,access_error,eligibility_note,
   formal_submission_verified,eligibility_verified)
SELECT
  source_id,project_key,kind,opportunity_name,official_url,signal,
  checked_at+interval '1 minute',imported_at+interval '1 minute',
  http_status,source_sha256,access_error,eligibility_note,
  formal_submission_verified,eligibility_verified
FROM sjm_ops.radar_github_observations
ON CONFLICT(source_id) DO UPDATE
  SET checked_at=excluded.checked_at,
      imported_at=excluded.imported_at;

DO $replay_sync$
DECLARE
  result jsonb;
BEGIN
  result := sjm_ops.c360_refresh_sources_with_memory_v1();
  IF (result->'registry'->>'visited')::integer <> 8
     OR (result->'registry'->>'updated')::integer <> 0 THEN
    RAISE EXCEPTION 'replayed scheduled sync was not idempotent: %',result;
  END IF;

  IF (SELECT count(*) FROM sjm_ops.radar_github_observations) <> 8 THEN
    RAISE EXCEPTION 'source connector created duplicate observation rows';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.control360_registry_v1
      WHERE source_system='radar_github_observations') <> 8 THEN
    RAISE EXCEPTION 'central registry created duplicate source identities';
  END IF;

  IF (SELECT count(DISTINCT source_id) FROM sjm_ops.control360_registry_v1
      WHERE source_system='radar_github_observations') <> 8 THEN
    RAISE EXCEPTION 'central registry source identity is not unique';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.control360_change_log_v1
      WHERE source_system='radar_github_observations' AND operation='created') <> 8
     OR (SELECT count(*) FROM sjm_ops.control360_change_log_v1
      WHERE source_system='radar_github_observations' AND operation='updated') <> 0 THEN
    RAISE EXCEPTION 'replay created duplicate change-log events';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.control360_registry_v1
      WHERE source_system='radar_github_observations' AND detected_radar=1) <> 4 THEN
    RAISE EXCEPTION 'expected four Radar 1 regional observations';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.control360_registry_v1
      WHERE source_system='radar_github_observations' AND detected_radar=2) <> 1 THEN
    RAISE EXCEPTION 'existing Radar 2 assignment was not preserved';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.control360_registry_v1
      WHERE source_system='radar_github_observations' AND detected_radar IS NULL) <> 3 THEN
    RAISE EXCEPTION 'global or negative-evidence observations should remain unassigned';
  END IF;
END
$replay_sync$;

SELECT 'PASS: scheduled source sync assigns regional observations and replay creates no duplicate registry record or change event' AS result;
