-- Proposed migration only. Never applied to the active Supabase database.
-- Adds a UUID-bound, append-only audit row and one private atomic writer.
CREATE UNIQUE INDEX IF NOT EXISTS application_submission_claims_v1_receipt_identity_uq
  ON sjm_ops.application_submission_claims_v1 (claim_id, case_key, application_url);

CREATE UNIQUE INDEX IF NOT EXISTS official_application_receipts_v1_case_url_uq
  ON sjm_ops.official_application_receipts_v1 (case_key, application_url);

-- A site-issued application reference may belong to only one expediente.
-- Employer-email descriptive references are intentionally outside this index.
CREATE UNIQUE INDEX IF NOT EXISTS official_application_receipts_v1_site_reference_uq
  ON sjm_ops.official_application_receipts_v1 (employer_reference)
  WHERE receipt_origin = 'site_confirmation' AND employer_reference IS NOT NULL;

-- Site-confirmation summary rows are immutable after the writer commits them.
-- Verified employer-email receipts retain their existing lifecycle.
CREATE OR REPLACE FUNCTION sjm_ops.reject_site_receipt_mutation_v1()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path TO ''
AS $fn$
BEGIN
  IF OLD.receipt_origin = 'site_confirmation' THEN
    RAISE EXCEPTION 'site_confirmation_receipt_is_append_only';
  END IF;
  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  RETURN NEW;
END;
$fn$;

REVOKE ALL ON FUNCTION sjm_ops.reject_site_receipt_mutation_v1()
  FROM PUBLIC, anon, authenticated, service_role;

DROP TRIGGER IF EXISTS official_site_receipt_immutable_v1
  ON sjm_ops.official_application_receipts_v1;
CREATE TRIGGER official_site_receipt_immutable_v1
  BEFORE UPDATE OR DELETE ON sjm_ops.official_application_receipts_v1
  FOR EACH ROW EXECUTE FUNCTION sjm_ops.reject_site_receipt_mutation_v1();

CREATE TABLE IF NOT EXISTS sjm_ops.official_application_receipt_evidence_v1 (
  claim_id uuid PRIMARY KEY,
  case_key text NOT NULL,
  application_url text NOT NULL,
  role_label text NOT NULL CHECK (role_label = 'Motion and Gesture Performer'),
  receipt_origin text NOT NULL CHECK (receipt_origin = 'site_confirmation'),
  employer_reference text NOT NULL,
  employer_reference_line text NOT NULL,
  attempt_started_at timestamptz NOT NULL,
  received_at timestamptz NOT NULL,
  portal_response_url text NOT NULL CHECK (
    portal_response_url = 'https://freelancer.ypai.ai/api/jobs/apply'
  ),
  portal_response_method text NOT NULL CHECK (portal_response_method = 'POST'),
  portal_page_url text NOT NULL CHECK (
    portal_page_url ~ '^https://freelancer[.]ypai[.]ai/jobs/openings/motion-performer-co/?$'
  ),
  portal_page_origin text NOT NULL CHECK (
    portal_page_origin = 'https://freelancer.ypai.ai'
  ),
  portal_http_status integer NOT NULL CHECK (portal_http_status BETWEEN 200 AND 299),
  outgoing_post_count integer NOT NULL CHECK (outgoing_post_count = 1),
  receipt_marker text NOT NULL CHECK (receipt_marker = 'Application received'),
  confirmation_text text NOT NULL CHECK (
    confirmation_text = 'Thank you for applying for Motion and Gesture Performer.'
  ),
  receipt_evidence_sha256 text NOT NULL CHECK (receipt_evidence_sha256 ~ '^[0-9a-f]{64}$'),
  payload_sha256 text NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
  recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  CONSTRAINT official_application_receipt_evidence_case_url_uq
    UNIQUE (case_key, application_url),
  CONSTRAINT official_application_receipt_evidence_claim_fk
    FOREIGN KEY (claim_id, case_key, application_url)
    REFERENCES sjm_ops.application_submission_claims_v1
      (claim_id, case_key, application_url),
  CONSTRAINT official_application_receipt_evidence_receipt_fk
    FOREIGN KEY (case_key, application_url)
    REFERENCES sjm_ops.official_application_receipts_v1
      (case_key, application_url),
  CONSTRAINT official_application_receipt_reference_line_ck CHECK (
    employer_reference_line ~* '^(application[[:space:]]+(id|reference|number)|submission[[:space:]]+(id|reference|number)|reference([[:space:]]+(id|number))?)[[:space:]]*[:#][[:space:]]*[A-Za-z0-9][A-Za-z0-9._/-]{3,79}$'
    AND regexp_replace(employer_reference_line, '^[^:#]+[:#][[:space:]]*', '') = employer_reference
  )
);

ALTER TABLE sjm_ops.official_application_receipt_evidence_v1 ENABLE ROW LEVEL SECURITY;

-- Fail closed if an IF NOT EXISTS operation encountered a same-named but
-- incompatible index, or if a prior partial table creation left a bad schema.
DO $compatibility_guard$
DECLARE
  v_bad_columns integer;
  v_bad_constraints integer;
  v_bad_receipt_summary_columns integer;
  v_claim_state_check_count integer;
  v_claim_state_supported_count integer;
  v_receipt_origin_check_count integer;
  v_receipt_origin_supported_count integer;
  v_rls_enabled boolean;
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_catalog.pg_index i
    JOIN pg_catalog.pg_class idx ON idx.oid = i.indexrelid
    JOIN pg_catalog.pg_namespace ns ON ns.oid = idx.relnamespace
    WHERE ns.nspname = 'sjm_ops'
      AND idx.relname = 'application_submission_claims_v1_receipt_identity_uq'
      AND i.indisunique AND i.indisvalid AND i.indisready
      AND (
        SELECT pg_catalog.array_agg(a.attname::text ORDER BY k.ordinality)
        FROM unnest(i.indkey) WITH ORDINALITY AS k(attnum, ordinality)
        JOIN pg_catalog.pg_attribute a
          ON a.attrelid = i.indrelid AND a.attnum = k.attnum
        WHERE k.ordinality <= i.indnkeyatts
      ) = ARRAY['claim_id','case_key','application_url']::text[]
  ) THEN
    RAISE EXCEPTION 'receipt_writer_incompatible_claim_identity_index';
  END IF;

  IF NOT EXISTS (
    SELECT 1
    FROM pg_catalog.pg_index i
    JOIN pg_catalog.pg_class idx ON idx.oid = i.indexrelid
    JOIN pg_catalog.pg_namespace ns ON ns.oid = idx.relnamespace
    WHERE ns.nspname = 'sjm_ops'
      AND idx.relname = 'official_application_receipts_v1_case_url_uq'
      AND i.indisunique AND i.indisvalid AND i.indisready
      AND (
        SELECT pg_catalog.array_agg(a.attname::text ORDER BY k.ordinality)
        FROM unnest(i.indkey) WITH ORDINALITY AS k(attnum, ordinality)
        JOIN pg_catalog.pg_attribute a
          ON a.attrelid = i.indrelid AND a.attnum = k.attnum
        WHERE k.ordinality <= i.indnkeyatts
      ) = ARRAY['case_key','application_url']::text[]
  ) THEN
    RAISE EXCEPTION 'receipt_writer_incompatible_receipt_identity_index';
  END IF;

  IF NOT EXISTS (
    SELECT 1
    FROM pg_catalog.pg_index i
    JOIN pg_catalog.pg_class idx ON idx.oid = i.indexrelid
    JOIN pg_catalog.pg_namespace ns ON ns.oid = idx.relnamespace
    WHERE ns.nspname = 'sjm_ops'
      AND idx.relname = 'official_application_receipts_v1_site_reference_uq'
      AND i.indisunique AND i.indisvalid AND i.indisready
      AND (
        SELECT pg_catalog.array_agg(a.attname::text ORDER BY k.ordinality)
        FROM unnest(i.indkey) WITH ORDINALITY AS k(attnum, ordinality)
        JOIN pg_catalog.pg_attribute a
          ON a.attrelid = i.indrelid AND a.attnum = k.attnum
        WHERE k.ordinality <= i.indnkeyatts
      ) = ARRAY['employer_reference']::text[]
      AND i.indpred IS NOT NULL
      AND pg_catalog.pg_get_expr(i.indpred, i.indrelid) ILIKE '%receipt_origin%'
      AND pg_catalog.pg_get_expr(i.indpred, i.indrelid) ILIKE '%site_confirmation%'
      AND pg_catalog.pg_get_expr(i.indpred, i.indrelid) ILIKE '%employer_reference IS NOT NULL%'
  ) THEN
    RAISE EXCEPTION 'receipt_writer_incompatible_site_reference_index';
  END IF;

  IF NOT EXISTS (
    SELECT 1
    FROM pg_catalog.pg_index i
    JOIN pg_catalog.pg_class idx ON idx.oid = i.indexrelid
    JOIN pg_catalog.pg_namespace ns ON ns.oid = idx.relnamespace
    WHERE ns.nspname = 'sjm_ops'
      AND idx.relname = 'official_application_receipt_evidence_v1_pkey'
      AND i.indisprimary AND i.indisunique AND i.indisvalid
      AND (
        SELECT pg_catalog.array_agg(a.attname::text ORDER BY k.ordinality)
        FROM unnest(i.indkey) WITH ORDINALITY AS k(attnum, ordinality)
        JOIN pg_catalog.pg_attribute a
          ON a.attrelid = i.indrelid AND a.attnum = k.attnum
        WHERE k.ordinality <= i.indnkeyatts
      ) = ARRAY['claim_id']::text[]
  ) THEN
    RAISE EXCEPTION 'receipt_writer_incompatible_evidence_primary_key';
  END IF;

  IF NOT EXISTS (
    SELECT 1
    FROM pg_catalog.pg_index i
    JOIN pg_catalog.pg_class idx ON idx.oid = i.indexrelid
    JOIN pg_catalog.pg_namespace ns ON ns.oid = idx.relnamespace
    WHERE ns.nspname = 'sjm_ops'
      AND idx.relname = 'official_application_receipt_evidence_case_url_uq'
      AND i.indisunique AND i.indisvalid
      AND (
        SELECT pg_catalog.array_agg(a.attname::text ORDER BY k.ordinality)
        FROM unnest(i.indkey) WITH ORDINALITY AS k(attnum, ordinality)
        JOIN pg_catalog.pg_attribute a
          ON a.attrelid = i.indrelid AND a.attnum = k.attnum
        WHERE k.ordinality <= i.indnkeyatts
      ) = ARRAY['case_key','application_url']::text[]
  ) THEN
    RAISE EXCEPTION 'receipt_writer_incompatible_evidence_identity_index';
  END IF;

  WITH expected(column_name, expected_type) AS (
    VALUES
      ('claim_id','uuid'),
      ('case_key','text'),
      ('application_url','text'),
      ('role_label','text'),
      ('receipt_origin','text'),
      ('employer_reference','text'),
      ('employer_reference_line','text'),
      ('attempt_started_at','timestamp with time zone'),
      ('received_at','timestamp with time zone'),
      ('portal_response_url','text'),
      ('portal_response_method','text'),
      ('portal_page_url','text'),
      ('portal_page_origin','text'),
      ('portal_http_status','integer'),
      ('outgoing_post_count','integer'),
      ('receipt_marker','text'),
      ('confirmation_text','text'),
      ('receipt_evidence_sha256','text'),
      ('payload_sha256','text'),
      ('recorded_at','timestamp with time zone')
  )
  SELECT count(*) INTO v_bad_columns
  FROM expected e
  LEFT JOIN pg_catalog.pg_attribute a
    ON a.attrelid = 'sjm_ops.official_application_receipt_evidence_v1'::regclass
   AND a.attname = e.column_name
   AND a.attnum > 0 AND NOT a.attisdropped
  WHERE a.attnum IS NULL
     OR pg_catalog.format_type(a.atttypid, a.atttypmod) <> e.expected_type
     OR a.attnotnull IS NOT TRUE;

  IF v_bad_columns <> 0 THEN
    RAISE EXCEPTION 'receipt_writer_incompatible_evidence_columns';
  END IF;

  IF NOT EXISTS (
    SELECT 1
    FROM pg_catalog.pg_attribute a
    JOIN pg_catalog.pg_attrdef d
      ON d.adrelid = a.attrelid AND d.adnum = a.attnum
    WHERE a.attrelid = 'sjm_ops.official_application_receipt_evidence_v1'::regclass
      AND a.attname = 'recorded_at'
      AND a.attnum > 0 AND NOT a.attisdropped
  ) THEN
    RAISE EXCEPTION 'receipt_writer_incompatible_evidence_recorded_at_default';
  END IF;

  WITH expected(constraint_name) AS (
    VALUES
      ('official_application_receipt_evidence_case_url_uq'),
      ('official_application_receipt_evidence_claim_fk'),
      ('official_application_receipt_evidence_receipt_fk'),
      ('official_application_receipt_reference_line_ck')
  )
  SELECT count(*) INTO v_bad_constraints
  FROM expected e
  LEFT JOIN pg_catalog.pg_constraint c
    ON c.conrelid = 'sjm_ops.official_application_receipt_evidence_v1'::regclass
   AND c.conname = e.constraint_name
  WHERE c.oid IS NULL OR c.convalidated IS NOT TRUE;

  IF v_bad_constraints <> 0 THEN
    RAISE EXCEPTION 'receipt_writer_incompatible_evidence_constraints';
  END IF;

  -- The summary table predates this migration. Site receipts deliberately
  -- store NULL gmail_message_id and rely on its existing recorded_at default.
  -- Check these preconditions now so the writer cannot fail only at runtime.
  WITH expected(column_name, expected_type, must_allow_null, must_have_default) AS (
    VALUES
      ('application_url','text',false,false),
      ('case_key','text',false,false),
      ('role_label','text',false,false),
      ('receipt_origin','text',false,false),
      ('gmail_message_id','text',true,false),
      ('employer_reference','text',false,false),
      ('received_at','timestamp with time zone',false,false),
      ('recorded_at','timestamp with time zone',false,true)
  )
  SELECT count(*) INTO v_bad_receipt_summary_columns
  FROM expected e
  LEFT JOIN pg_catalog.pg_attribute a
    ON a.attrelid = 'sjm_ops.official_application_receipts_v1'::regclass
   AND a.attname = e.column_name
   AND a.attnum > 0 AND NOT a.attisdropped
  LEFT JOIN pg_catalog.pg_attrdef d
    ON d.adrelid = a.attrelid AND d.adnum = a.attnum
  WHERE a.attnum IS NULL
     OR pg_catalog.format_type(a.atttypid, a.atttypmod) <> e.expected_type
     OR (e.must_allow_null AND a.attnotnull IS TRUE)
     OR (e.column_name = 'recorded_at' AND a.attnotnull IS NOT TRUE)
     OR (e.must_have_default AND d.oid IS NULL);

  IF v_bad_receipt_summary_columns <> 0 THEN
    RAISE EXCEPTION 'receipt_writer_incompatible_summary_table_nullability_or_default';
  END IF;

  -- Reservation timestamps are security-relevant: a NULL claimed_at
  -- would make the "attempt happened after reservation" comparison UNKNOWN.
  IF NOT EXISTS (
    SELECT 1
    FROM pg_catalog.pg_attribute a
    WHERE a.attrelid = 'sjm_ops.application_submission_claims_v1'::regclass
      AND a.attname = 'claimed_at'
      AND a.attnum > 0 AND NOT a.attisdropped
      AND a.attnotnull IS TRUE
  ) THEN
    RAISE EXCEPTION 'receipt_writer_claimed_at_must_be_not_null';
  END IF;

  -- The writer changes the reservation to receipt_verified and inserts a
  -- site_confirmation summary. Existing CHECK constraints must permit both.
  SELECT count(*) INTO v_claim_state_check_count
  FROM pg_catalog.pg_constraint c
  WHERE c.conrelid = 'sjm_ops.application_submission_claims_v1'::regclass
    AND c.contype = 'c'
    AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%state%';

  SELECT count(*) INTO v_claim_state_supported_count
  FROM pg_catalog.pg_constraint c
  WHERE c.conrelid = 'sjm_ops.application_submission_claims_v1'::regclass
    AND c.contype = 'c'
    AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%state%'
    AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%reserved%'
    AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%receipt_verified%';

  IF v_claim_state_check_count > 0 AND v_claim_state_supported_count = 0 THEN
    RAISE EXCEPTION 'receipt_writer_claim_state_check_must_allow_receipt_verified';
  END IF;

  SELECT count(*) INTO v_receipt_origin_check_count
  FROM pg_catalog.pg_constraint c
  WHERE c.conrelid = 'sjm_ops.official_application_receipts_v1'::regclass
    AND c.contype = 'c'
    AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%receipt_origin%';

  SELECT count(*) INTO v_receipt_origin_supported_count
  FROM pg_catalog.pg_constraint c
  WHERE c.conrelid = 'sjm_ops.official_application_receipts_v1'::regclass
    AND c.contype = 'c'
    AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%receipt_origin%'
    AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%site_confirmation%';

  IF v_receipt_origin_check_count > 0 AND v_receipt_origin_supported_count = 0 THEN
    RAISE EXCEPTION 'receipt_writer_receipt_origin_check_must_allow_site_confirmation';
  END IF;

  SELECT relrowsecurity INTO v_rls_enabled
  FROM pg_catalog.pg_class
  WHERE oid = 'sjm_ops.official_application_receipt_evidence_v1'::regclass;

  IF v_rls_enabled IS NOT TRUE THEN
    RAISE EXCEPTION 'receipt_writer_evidence_rls_required';
  END IF;
END
$compatibility_guard$;
REVOKE ALL ON TABLE sjm_ops.official_application_receipt_evidence_v1
  FROM PUBLIC, anon, authenticated, service_role;

CREATE OR REPLACE FUNCTION sjm_ops.reject_official_receipt_evidence_mutation_v1()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path TO ''
AS $function$
BEGIN
  RAISE EXCEPTION 'official_receipt_evidence_is_append_only';
END;
$function$;

REVOKE ALL ON FUNCTION sjm_ops.reject_official_receipt_evidence_mutation_v1()
  FROM PUBLIC, anon, authenticated, service_role;

DROP TRIGGER IF EXISTS official_receipt_evidence_immutable_v1
  ON sjm_ops.official_application_receipt_evidence_v1;
CREATE TRIGGER official_receipt_evidence_immutable_v1
  BEFORE UPDATE OR DELETE ON sjm_ops.official_application_receipt_evidence_v1
  FOR EACH ROW EXECUTE FUNCTION sjm_ops.reject_official_receipt_evidence_mutation_v1();

CREATE OR REPLACE FUNCTION public.sjm_c360_official_receipt_writer_v1(
  p_secret text,
  p_payload jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
  v_expected_secret text;
  v_key_count integer;
  v_claim_id uuid;
  v_case_key text;
  v_application_url text;
  v_role_label text;
  v_reference text;
  v_reference_line text;
  v_attempt_started_at timestamptz;
  v_received_at timestamptz;
  v_portal_response_url text;
  v_portal_response_method text;
  v_portal_page_url text;
  v_portal_page_origin text;
  v_portal_http_status integer;
  v_outgoing_post_count integer;
  v_receipt_marker text;
  v_confirmation_text text;
  v_receipt_evidence_sha256 text;
  v_payload_sha256 text;
  v_computed_payload_sha256 text;
  v_claimed_at timestamptz;
  v_claim_state text;
  v_receipt_count integer;
  v_reference_count integer;
  v_evidence_count integer;
  v_rows integer;
  v_receipt sjm_ops.official_application_receipts_v1%ROWTYPE;
  v_evidence sjm_ops.official_application_receipt_evidence_v1%ROWTYPE;
  v_replayed boolean := false;
  v_allowed_keys text[] := ARRAY[
    'contract','claim_id','case_key','application_url','role_label',
    'receipt_origin','employer_reference','employer_reference_line',
    'attempt_started_at','received_at','portal_response_url',
    'portal_response_method','portal_page_url','portal_page_origin',
    'portal_http_status','outgoing_post_count','receipt_marker',
    'confirmation_text','receipt_evidence_sha256','payload_sha256'
  ];
BEGIN
  SELECT decrypted_secret INTO v_expected_secret
  FROM vault.decrypted_secrets
  WHERE name = 'sjm_ypai_submit_token_20261017'
  LIMIT 1;

  IF v_expected_secret IS NULL
     OR length(v_expected_secret) < 25
     OR p_secret IS NULL
     OR length(p_secret) > 512
     OR pg_catalog.sha256(pg_catalog.convert_to(v_expected_secret, 'UTF8'))
        <> pg_catalog.sha256(pg_catalog.convert_to(p_secret, 'UTF8')) THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'unauthorized_executor');
  END IF;

  IF p_payload IS NULL OR pg_catalog.jsonb_typeof(p_payload) IS DISTINCT FROM 'object' THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'payload_object_required');
  END IF;

  SELECT count(*) INTO v_key_count FROM pg_catalog.jsonb_object_keys(p_payload);
  IF v_key_count <> 20 OR EXISTS (
    SELECT 1
    FROM pg_catalog.jsonb_object_keys(p_payload) AS supplied(key)
    WHERE supplied.key <> ALL(v_allowed_keys)
  ) THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'payload_schema_mismatch');
  END IF;

  IF p_payload->>'contract' IS DISTINCT FROM 'sjm_official_receipt_writer_v1'
     OR p_payload->>'case_key' IS DISTINCT FROM 'radar:commercial:ingresos-ypai-motion-performer-co-20261124'
     OR p_payload->>'application_url' IS DISTINCT FROM 'https://freelancer.ypai.ai/jobs/openings/motion-performer-co'
     OR p_payload->>'role_label' IS DISTINCT FROM 'Motion and Gesture Performer'
     OR p_payload->>'receipt_origin' IS DISTINCT FROM 'site_confirmation'
     OR p_payload->>'portal_response_url' IS DISTINCT FROM 'https://freelancer.ypai.ai/api/jobs/apply'
     OR p_payload->>'portal_response_method' IS DISTINCT FROM 'POST'
     OR p_payload->>'portal_page_origin' IS DISTINCT FROM 'https://freelancer.ypai.ai'
     OR p_payload->>'receipt_marker' IS DISTINCT FROM 'Application received'
     OR p_payload->>'confirmation_text' IS DISTINCT FROM 'Thank you for applying for Motion and Gesture Performer.' THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'exact_case_url_role_or_origin_required');
  END IF;

  BEGIN
    v_claim_id := (p_payload->>'claim_id')::uuid;
    v_attempt_started_at := (p_payload->>'attempt_started_at')::timestamptz;
    v_received_at := (p_payload->>'received_at')::timestamptz;
    v_portal_http_status := (p_payload->>'portal_http_status')::integer;
    v_outgoing_post_count := (p_payload->>'outgoing_post_count')::integer;
  EXCEPTION WHEN others THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'identity_or_timestamp_invalid');
  END;

  v_case_key := p_payload->>'case_key';
  v_application_url := p_payload->>'application_url';
  v_role_label := p_payload->>'role_label';
  v_reference := p_payload->>'employer_reference';
  v_reference_line := p_payload->>'employer_reference_line';
  v_portal_response_url := p_payload->>'portal_response_url';
  v_portal_response_method := p_payload->>'portal_response_method';
  v_portal_page_url := p_payload->>'portal_page_url';
  v_portal_page_origin := p_payload->>'portal_page_origin';
  v_receipt_marker := p_payload->>'receipt_marker';
  v_confirmation_text := p_payload->>'confirmation_text';
  v_receipt_evidence_sha256 := p_payload->>'receipt_evidence_sha256';
  v_payload_sha256 := p_payload->>'payload_sha256';

  -- Match Python's sorted-key, compact, UTF-8 JSON serialization over the
  -- 19 pre-digest fields. jsonb_each values are scalar strings/integers only.
  SELECT pg_catalog.encode(
    pg_catalog.sha256(
      pg_catalog.convert_to(
        '{' || pg_catalog.string_agg(
          pg_catalog.to_json(entry.key)::text || ':' || entry.value::text,
          ',' ORDER BY entry.key COLLATE "C"
        ) || '}',
        'UTF8'
      )
    ),
    'hex'
  )
  INTO v_computed_payload_sha256
  FROM pg_catalog.jsonb_each(p_payload - 'payload_sha256') AS entry(key, value);

  IF v_payload_sha256 IS DISTINCT FROM v_computed_payload_sha256 THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'payload_digest_mismatch');
  END IF;

  IF (p_payload->>'claim_id') IS DISTINCT FROM v_claim_id::text
     OR v_reference IS NULL
     OR v_reference !~ '^[A-Za-z0-9][A-Za-z0-9._/-]{3,79}$'
     OR v_reference_line IS NULL
     OR v_reference_line !~* '^(application[[:space:]]+(id|reference|number)|submission[[:space:]]+(id|reference|number)|reference([[:space:]]+(id|number))?)[[:space:]]*[:#][[:space:]]*[A-Za-z0-9][A-Za-z0-9._/-]{3,79}$'
     OR pg_catalog.regexp_replace(v_reference_line, '^[^:#]+[:#][[:space:]]*', '') <> v_reference
     OR v_attempt_started_at IS NULL
     OR v_received_at IS NULL
     OR v_portal_page_url IS NULL
     OR v_portal_page_url !~ '^https://freelancer[.]ypai[.]ai/jobs/openings/motion-performer-co/?$'
     OR (p_payload->>'portal_http_status') !~ '^2[0-9]{2}$'
     OR (p_payload->>'outgoing_post_count') IS DISTINCT FROM '1'
     OR v_portal_http_status IS NULL
     OR v_outgoing_post_count IS NULL
     OR v_receipt_evidence_sha256 IS NULL
     OR v_receipt_evidence_sha256 !~ '^[0-9a-f]{64}$'
     OR v_payload_sha256 IS NULL
     OR v_payload_sha256 !~ '^[0-9a-f]{64}$'
     OR v_received_at <= v_attempt_started_at
     OR v_received_at > pg_catalog.clock_timestamp() THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'receipt_evidence_invalid');
  END IF;

  SELECT claim.claimed_at, claim.state
    INTO v_claimed_at, v_claim_state
  FROM sjm_ops.application_submission_claims_v1 AS claim
  JOIN sjm_ops.cases AS source
    ON source.case_key = claim.case_key
   AND source.source_url = claim.application_url
  WHERE claim.claim_id = v_claim_id
    AND claim.case_key = v_case_key
    AND claim.application_url = v_application_url
  FOR UPDATE OF claim;

  IF NOT FOUND THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'exact_reserved_claim_not_found');
  END IF;
  IF v_claimed_at > v_attempt_started_at THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'attempt_predates_reservation');
  END IF;

  SELECT count(*) INTO v_reference_count
  FROM sjm_ops.official_application_receipts_v1
  WHERE receipt_origin = 'site_confirmation'
    AND employer_reference = v_reference
    AND (case_key <> v_case_key OR application_url <> v_application_url);
  IF v_reference_count > 0 THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'employer_reference_bound_to_another_case');
  END IF;

  SELECT count(*) INTO v_receipt_count
  FROM sjm_ops.official_application_receipts_v1
  WHERE case_key = v_case_key OR application_url = v_application_url;
  SELECT count(*) INTO v_evidence_count
  FROM sjm_ops.official_application_receipt_evidence_v1
  WHERE claim_id = v_claim_id OR case_key = v_case_key OR application_url = v_application_url;
  IF v_receipt_count > 1 OR v_evidence_count > 1 THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'cross_identity_receipt_collision');
  END IF;

  IF v_receipt_count = 1 THEN
    SELECT * INTO v_receipt
    FROM sjm_ops.official_application_receipts_v1
    WHERE case_key = v_case_key OR application_url = v_application_url;
  END IF;
  IF v_evidence_count = 1 THEN
    SELECT * INTO v_evidence
    FROM sjm_ops.official_application_receipt_evidence_v1
    WHERE claim_id = v_claim_id OR case_key = v_case_key OR application_url = v_application_url;
  END IF;

  IF v_claim_state = 'receipt_verified' THEN
    IF v_receipt_count <> 1 OR v_evidence_count <> 1
       OR v_receipt.case_key IS DISTINCT FROM v_case_key
       OR v_receipt.application_url IS DISTINCT FROM v_application_url
       OR v_receipt.role_label IS DISTINCT FROM v_role_label
       OR v_receipt.gmail_message_id IS NOT NULL
       OR v_receipt.receipt_origin IS DISTINCT FROM 'site_confirmation'
       OR v_receipt.employer_reference IS DISTINCT FROM v_reference
       OR v_receipt.received_at IS DISTINCT FROM v_received_at
       OR v_evidence.claim_id IS DISTINCT FROM v_claim_id
       OR v_evidence.case_key IS DISTINCT FROM v_case_key
       OR v_evidence.application_url IS DISTINCT FROM v_application_url
       OR v_evidence.role_label IS DISTINCT FROM v_role_label
       OR v_evidence.receipt_origin IS DISTINCT FROM 'site_confirmation'
       OR v_evidence.employer_reference IS DISTINCT FROM v_reference
       OR v_evidence.employer_reference_line IS DISTINCT FROM v_reference_line
       OR v_evidence.attempt_started_at IS DISTINCT FROM v_attempt_started_at
       OR v_evidence.received_at IS DISTINCT FROM v_received_at
       OR v_evidence.portal_response_url IS DISTINCT FROM v_portal_response_url
       OR v_evidence.portal_response_method IS DISTINCT FROM v_portal_response_method
       OR v_evidence.portal_page_url IS DISTINCT FROM v_portal_page_url
       OR v_evidence.portal_page_origin IS DISTINCT FROM v_portal_page_origin
       OR v_evidence.portal_http_status IS DISTINCT FROM v_portal_http_status
       OR v_evidence.outgoing_post_count IS DISTINCT FROM v_outgoing_post_count
       OR v_evidence.receipt_marker IS DISTINCT FROM v_receipt_marker
       OR v_evidence.confirmation_text IS DISTINCT FROM v_confirmation_text
       OR v_evidence.receipt_evidence_sha256 IS DISTINCT FROM v_receipt_evidence_sha256
       OR v_evidence.payload_sha256 IS DISTINCT FROM v_payload_sha256 THEN
      RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'existing_receipt_conflict');
    END IF;
    v_replayed := true;
  ELSIF v_claim_state <> 'reserved' THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'claim_not_reserved');
  ELSIF v_receipt_count <> 0 OR v_evidence_count <> 0 THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'receipt_conflict');
  ELSE
    INSERT INTO sjm_ops.official_application_receipts_v1 (
      application_url, case_key, role_label, receipt_origin,
      gmail_message_id, employer_reference, received_at
    ) VALUES (
      v_application_url, v_case_key, v_role_label, 'site_confirmation',
      NULL, v_reference, v_received_at
    );

    INSERT INTO sjm_ops.official_application_receipt_evidence_v1 (
      claim_id, case_key, application_url, role_label, receipt_origin,
      employer_reference, employer_reference_line, attempt_started_at, received_at,
      portal_response_url, portal_response_method, portal_page_url, portal_page_origin,
      portal_http_status, outgoing_post_count, receipt_marker, confirmation_text,
      receipt_evidence_sha256, payload_sha256
    ) VALUES (
      v_claim_id, v_case_key, v_application_url, v_role_label, 'site_confirmation',
      v_reference, v_reference_line, v_attempt_started_at, v_received_at,
      v_portal_response_url, v_portal_response_method, v_portal_page_url, v_portal_page_origin,
      v_portal_http_status, v_outgoing_post_count, v_receipt_marker, v_confirmation_text,
      v_receipt_evidence_sha256, v_payload_sha256
    );

    UPDATE sjm_ops.application_submission_claims_v1
    SET state = 'receipt_verified'
    WHERE claim_id = v_claim_id
      AND case_key = v_case_key
      AND application_url = v_application_url
      AND state = 'reserved';
    GET DIAGNOSTICS v_rows = ROW_COUNT;
    IF v_rows <> 1 THEN
      RAISE EXCEPTION 'claim_state_transition_not_unique';
    END IF;

    SELECT * INTO v_receipt
    FROM sjm_ops.official_application_receipts_v1
    WHERE case_key = v_case_key AND application_url = v_application_url;
    SELECT * INTO v_evidence
    FROM sjm_ops.official_application_receipt_evidence_v1
    WHERE claim_id = v_claim_id AND case_key = v_case_key AND application_url = v_application_url;
    SELECT state INTO v_claim_state
    FROM sjm_ops.application_submission_claims_v1
    WHERE claim_id = v_claim_id AND case_key = v_case_key AND application_url = v_application_url;

    IF v_claim_state IS DISTINCT FROM 'receipt_verified'
       OR v_receipt.case_key IS DISTINCT FROM v_case_key
       OR v_receipt.application_url IS DISTINCT FROM v_application_url
       OR v_receipt.role_label IS DISTINCT FROM v_role_label
       OR v_receipt.gmail_message_id IS NOT NULL
       OR v_receipt.receipt_origin IS DISTINCT FROM 'site_confirmation'
       OR v_receipt.employer_reference IS DISTINCT FROM v_reference
       OR v_receipt.received_at IS DISTINCT FROM v_received_at
       OR v_evidence.claim_id IS DISTINCT FROM v_claim_id
       OR v_evidence.case_key IS DISTINCT FROM v_case_key
       OR v_evidence.application_url IS DISTINCT FROM v_application_url
       OR v_evidence.role_label IS DISTINCT FROM v_role_label
       OR v_evidence.employer_reference_line IS DISTINCT FROM v_reference_line
       OR v_evidence.attempt_started_at IS DISTINCT FROM v_attempt_started_at
       OR v_evidence.received_at IS DISTINCT FROM v_received_at
       OR v_evidence.portal_response_url IS DISTINCT FROM v_portal_response_url
       OR v_evidence.portal_response_method IS DISTINCT FROM v_portal_response_method
       OR v_evidence.portal_page_url IS DISTINCT FROM v_portal_page_url
       OR v_evidence.portal_page_origin IS DISTINCT FROM v_portal_page_origin
       OR v_evidence.portal_http_status IS DISTINCT FROM v_portal_http_status
       OR v_evidence.outgoing_post_count IS DISTINCT FROM v_outgoing_post_count
       OR v_evidence.receipt_marker IS DISTINCT FROM v_receipt_marker
       OR v_evidence.confirmation_text IS DISTINCT FROM v_confirmation_text
       OR v_evidence.receipt_evidence_sha256 IS DISTINCT FROM v_receipt_evidence_sha256
       OR v_evidence.payload_sha256 IS DISTINCT FROM v_payload_sha256
       OR v_evidence.recorded_at < v_received_at THEN
      RAISE EXCEPTION 'official_receipt_atomic_readback_mismatch';
    END IF;
  END IF;

  RETURN pg_catalog.jsonb_build_object(
    'contract', 'sjm_official_receipt_writer_v1',
    'recorded', true,
    'readback_verified', true,
    'claim_state', 'receipt_verified',
    'replayed', v_replayed,
    'claim_id', v_claim_id::text,
    'case_key', v_case_key,
    'application_url', v_application_url,
    'role_label', v_role_label,
    'receipt_origin', 'site_confirmation',
    'employer_reference', v_reference,
    'employer_reference_line', v_reference_line,
    'attempt_started_at', v_attempt_started_at,
    'received_at', v_received_at,
    'portal_response_url', v_portal_response_url,
    'portal_response_method', v_portal_response_method,
    'portal_page_url', v_portal_page_url,
    'portal_page_origin', v_portal_page_origin,
    'portal_http_status', v_portal_http_status,
    'outgoing_post_count', v_outgoing_post_count,
    'receipt_marker', v_receipt_marker,
    'confirmation_text', v_confirmation_text,
    'receipt_evidence_sha256', v_receipt_evidence_sha256,
    'payload_sha256', v_payload_sha256,
    'recorded_at', v_evidence.recorded_at
  );
EXCEPTION WHEN unique_violation THEN
  RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'receipt_conflict');
END;
$function$;

REVOKE ALL ON FUNCTION public.sjm_c360_official_receipt_writer_v1(text, jsonb)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_c360_official_receipt_writer_v1(text, jsonb)
  TO service_role;
