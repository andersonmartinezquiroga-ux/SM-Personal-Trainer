-- Proposed migration only. Not applied to the active Supabase database.
-- The existing receipt and claim tables remain the source of truth.
-- This adds the missing UUID-bound evidence/audit row and one private atomic writer.

CREATE UNIQUE INDEX IF NOT EXISTS application_submission_claims_v1_receipt_identity_uq
  ON sjm_ops.application_submission_claims_v1 (claim_id, case_key, application_url);

CREATE UNIQUE INDEX IF NOT EXISTS official_application_receipts_v1_case_url_uq
  ON sjm_ops.official_application_receipts_v1 (case_key, application_url);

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
  v_claimed_at timestamptz;
  v_claim_state text;
  v_claim_found boolean;
  v_receipt_found boolean;
  v_evidence_found boolean;
  v_receipt_count integer;
  v_evidence_count integer;
  v_rows integer;
  v_receipt sjm_ops.official_application_receipts_v1%ROWTYPE;
  v_evidence sjm_ops.official_application_receipt_evidence_v1%ROWTYPE;
  v_readback_state text;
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
  -- Same server-only token already used by the motion claim bridge.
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

  IF (p_payload->>'claim_id') IS DISTINCT FROM v_claim_id::text
     OR v_reference IS NULL
     OR v_reference !~ '^[A-Za-z0-9][A-Za-z0-9._/-]{3,79}
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'receipt_evidence_invalid');
  END IF;

  -- Lock the exact existing reservation; no caller can create or retarget a claim here.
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

  v_claim_found := FOUND;
  IF NOT v_claim_found THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'exact_reserved_claim_not_found');
  END IF;
  IF v_claimed_at > v_attempt_started_at THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'attempt_predates_reservation');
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
  v_receipt_found := v_receipt_count = 1;
  v_evidence_found := v_evidence_count = 1;
  IF v_receipt_found THEN
    SELECT * INTO v_receipt
    FROM sjm_ops.official_application_receipts_v1
    WHERE case_key = v_case_key OR application_url = v_application_url;
  END IF;
  IF v_evidence_found THEN
    SELECT * INTO v_evidence
    FROM sjm_ops.official_application_receipt_evidence_v1
    WHERE claim_id = v_claim_id OR case_key = v_case_key OR application_url = v_application_url;
  END IF;

  IF v_claim_state = 'receipt_verified' THEN
    IF NOT v_receipt_found OR NOT v_evidence_found
       OR v_receipt.case_key IS DISTINCT FROM v_case_key
       OR v_receipt.application_url IS DISTINCT FROM v_application_url
       OR v_receipt.receipt_origin IS DISTINCT FROM 'site_confirmation'
       OR v_receipt.employer_reference IS DISTINCT FROM v_reference
       OR v_receipt.received_at IS DISTINCT FROM v_received_at
       OR v_evidence.claim_id IS DISTINCT FROM v_claim_id
       OR v_evidence.case_key IS DISTINCT FROM v_case_key
       OR v_evidence.application_url IS DISTINCT FROM v_application_url
       OR v_evidence.payload_sha256 IS DISTINCT FROM v_payload_sha256
       OR v_evidence.receipt_evidence_sha256 IS DISTINCT FROM v_receipt_evidence_sha256
       OR v_evidence.employer_reference_line IS DISTINCT FROM v_reference_line THEN
      RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'existing_receipt_conflict');
    END IF;
    v_replayed := true;
  ELSIF v_claim_state <> 'reserved' THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'claim_not_reserved');
  ELSIF v_receipt_found OR v_evidence_found THEN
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

     OR v_reference_line IS NULL
     OR v_reference_line !~* '^(application[[:space:]]+(id|reference|number)|submission[[:space:]]+(id|reference|number)|reference([[:space:]]+(id|number))?)[[:space:]]*[:#][[:space:]]*[A-Za-z0-9][A-Za-z0-9._/-]{3,79}
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'receipt_evidence_invalid');
  END IF;

  -- Lock the exact existing reservation; no caller can create or retarget a claim here.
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

  v_claim_found := FOUND;
  IF NOT v_claim_found THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'exact_reserved_claim_not_found');
  END IF;
  IF v_claimed_at > v_attempt_started_at THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'attempt_predates_reservation');
  END IF;

  SELECT * INTO v_receipt
  FROM sjm_ops.official_application_receipts_v1
  WHERE case_key = v_case_key OR application_url = v_application_url;
  v_receipt_found := FOUND;

  SELECT * INTO v_evidence
  FROM sjm_ops.official_application_receipt_evidence_v1
  WHERE claim_id = v_claim_id OR case_key = v_case_key OR application_url = v_application_url;
  v_evidence_found := FOUND;

  IF v_claim_state = 'receipt_verified' THEN
    IF NOT v_receipt_found OR NOT v_evidence_found
       OR v_receipt.case_key IS DISTINCT FROM v_case_key
       OR v_receipt.application_url IS DISTINCT FROM v_application_url
       OR v_receipt.receipt_origin IS DISTINCT FROM 'site_confirmation'
       OR v_receipt.employer_reference IS DISTINCT FROM v_reference
       OR v_receipt.received_at IS DISTINCT FROM v_received_at
       OR v_evidence.claim_id IS DISTINCT FROM v_claim_id
       OR v_evidence.case_key IS DISTINCT FROM v_case_key
       OR v_evidence.application_url IS DISTINCT FROM v_application_url
       OR v_evidence.payload_sha256 IS DISTINCT FROM v_payload_sha256
       OR v_evidence.receipt_evidence_sha256 IS DISTINCT FROM v_receipt_evidence_sha256
       OR v_evidence.employer_reference_line IS DISTINCT FROM v_reference_line THEN
      RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'existing_receipt_conflict');
    END IF;
    v_replayed := true;
  ELSIF v_claim_state <> 'reserved' THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'claim_not_reserved');
  ELSIF v_receipt_found OR v_evidence_found THEN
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

     OR pg_catalog.regexp_replace(v_reference_line, '^[^:#]+[:#][[:space:]]*', '') <> v_reference
     OR v_attempt_started_at IS NULL
     OR v_received_at IS NULL
     OR v_portal_page_url IS NULL
     OR v_portal_page_url !~ '^https://freelancer[.]ypai[.]ai/jobs/openings/motion-performer-co/?
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'receipt_evidence_invalid');
  END IF;

  -- Lock the exact existing reservation; no caller can create or retarget a claim here.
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

  v_claim_found := FOUND;
  IF NOT v_claim_found THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'exact_reserved_claim_not_found');
  END IF;
  IF v_claimed_at > v_attempt_started_at THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'attempt_predates_reservation');
  END IF;

  SELECT * INTO v_receipt
  FROM sjm_ops.official_application_receipts_v1
  WHERE case_key = v_case_key OR application_url = v_application_url;
  v_receipt_found := FOUND;

  SELECT * INTO v_evidence
  FROM sjm_ops.official_application_receipt_evidence_v1
  WHERE claim_id = v_claim_id OR case_key = v_case_key OR application_url = v_application_url;
  v_evidence_found := FOUND;

  IF v_claim_state = 'receipt_verified' THEN
    IF NOT v_receipt_found OR NOT v_evidence_found
       OR v_receipt.case_key IS DISTINCT FROM v_case_key
       OR v_receipt.application_url IS DISTINCT FROM v_application_url
       OR v_receipt.receipt_origin IS DISTINCT FROM 'site_confirmation'
       OR v_receipt.employer_reference IS DISTINCT FROM v_reference
       OR v_receipt.received_at IS DISTINCT FROM v_received_at
       OR v_evidence.claim_id IS DISTINCT FROM v_claim_id
       OR v_evidence.case_key IS DISTINCT FROM v_case_key
       OR v_evidence.application_url IS DISTINCT FROM v_application_url
       OR v_evidence.payload_sha256 IS DISTINCT FROM v_payload_sha256
       OR v_evidence.receipt_evidence_sha256 IS DISTINCT FROM v_receipt_evidence_sha256
       OR v_evidence.employer_reference_line IS DISTINCT FROM v_reference_line THEN
      RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'existing_receipt_conflict');
    END IF;
    v_replayed := true;
  ELSIF v_claim_state <> 'reserved' THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'claim_not_reserved');
  ELSIF v_receipt_found OR v_evidence_found THEN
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

     OR p_payload->>'portal_http_status' !~ '^2[0-9]{2}
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'receipt_evidence_invalid');
  END IF;

  -- Lock the exact existing reservation; no caller can create or retarget a claim here.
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

  v_claim_found := FOUND;
  IF NOT v_claim_found THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'exact_reserved_claim_not_found');
  END IF;
  IF v_claimed_at > v_attempt_started_at THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'attempt_predates_reservation');
  END IF;

  SELECT * INTO v_receipt
  FROM sjm_ops.official_application_receipts_v1
  WHERE case_key = v_case_key OR application_url = v_application_url;
  v_receipt_found := FOUND;

  SELECT * INTO v_evidence
  FROM sjm_ops.official_application_receipt_evidence_v1
  WHERE claim_id = v_claim_id OR case_key = v_case_key OR application_url = v_application_url;
  v_evidence_found := FOUND;

  IF v_claim_state = 'receipt_verified' THEN
    IF NOT v_receipt_found OR NOT v_evidence_found
       OR v_receipt.case_key IS DISTINCT FROM v_case_key
       OR v_receipt.application_url IS DISTINCT FROM v_application_url
       OR v_receipt.receipt_origin IS DISTINCT FROM 'site_confirmation'
       OR v_receipt.employer_reference IS DISTINCT FROM v_reference
       OR v_receipt.received_at IS DISTINCT FROM v_received_at
       OR v_evidence.claim_id IS DISTINCT FROM v_claim_id
       OR v_evidence.case_key IS DISTINCT FROM v_case_key
       OR v_evidence.application_url IS DISTINCT FROM v_application_url
       OR v_evidence.payload_sha256 IS DISTINCT FROM v_payload_sha256
       OR v_evidence.receipt_evidence_sha256 IS DISTINCT FROM v_receipt_evidence_sha256
       OR v_evidence.employer_reference_line IS DISTINCT FROM v_reference_line THEN
      RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'existing_receipt_conflict');
    END IF;
    v_replayed := true;
  ELSIF v_claim_state <> 'reserved' THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'claim_not_reserved');
  ELSIF v_receipt_found OR v_evidence_found THEN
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

     OR p_payload->>'outgoing_post_count' IS DISTINCT FROM '1'
     OR v_portal_http_status IS NULL
     OR v_outgoing_post_count IS NULL
     OR v_receipt_evidence_sha256 IS NULL
     OR v_receipt_evidence_sha256 !~ '^[0-9a-f]{64}
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'receipt_evidence_invalid');
  END IF;

  -- Lock the exact existing reservation; no caller can create or retarget a claim here.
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

  v_claim_found := FOUND;
  IF NOT v_claim_found THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'exact_reserved_claim_not_found');
  END IF;
  IF v_claimed_at > v_attempt_started_at THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'attempt_predates_reservation');
  END IF;

  SELECT * INTO v_receipt
  FROM sjm_ops.official_application_receipts_v1
  WHERE case_key = v_case_key OR application_url = v_application_url;
  v_receipt_found := FOUND;

  SELECT * INTO v_evidence
  FROM sjm_ops.official_application_receipt_evidence_v1
  WHERE claim_id = v_claim_id OR case_key = v_case_key OR application_url = v_application_url;
  v_evidence_found := FOUND;

  IF v_claim_state = 'receipt_verified' THEN
    IF NOT v_receipt_found OR NOT v_evidence_found
       OR v_receipt.case_key IS DISTINCT FROM v_case_key
       OR v_receipt.application_url IS DISTINCT FROM v_application_url
       OR v_receipt.receipt_origin IS DISTINCT FROM 'site_confirmation'
       OR v_receipt.employer_reference IS DISTINCT FROM v_reference
       OR v_receipt.received_at IS DISTINCT FROM v_received_at
       OR v_evidence.claim_id IS DISTINCT FROM v_claim_id
       OR v_evidence.case_key IS DISTINCT FROM v_case_key
       OR v_evidence.application_url IS DISTINCT FROM v_application_url
       OR v_evidence.payload_sha256 IS DISTINCT FROM v_payload_sha256
       OR v_evidence.receipt_evidence_sha256 IS DISTINCT FROM v_receipt_evidence_sha256
       OR v_evidence.employer_reference_line IS DISTINCT FROM v_reference_line THEN
      RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'existing_receipt_conflict');
    END IF;
    v_replayed := true;
  ELSIF v_claim_state <> 'reserved' THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'claim_not_reserved');
  ELSIF v_receipt_found OR v_evidence_found THEN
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

     OR v_payload_sha256 IS NULL
     OR v_payload_sha256 !~ '^[0-9a-f]{64}
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'receipt_evidence_invalid');
  END IF;

  -- Lock the exact existing reservation; no caller can create or retarget a claim here.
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

  v_claim_found := FOUND;
  IF NOT v_claim_found THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'exact_reserved_claim_not_found');
  END IF;
  IF v_claimed_at > v_attempt_started_at THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'attempt_predates_reservation');
  END IF;

  SELECT * INTO v_receipt
  FROM sjm_ops.official_application_receipts_v1
  WHERE case_key = v_case_key OR application_url = v_application_url;
  v_receipt_found := FOUND;

  SELECT * INTO v_evidence
  FROM sjm_ops.official_application_receipt_evidence_v1
  WHERE claim_id = v_claim_id OR case_key = v_case_key OR application_url = v_application_url;
  v_evidence_found := FOUND;

  IF v_claim_state = 'receipt_verified' THEN
    IF NOT v_receipt_found OR NOT v_evidence_found
       OR v_receipt.case_key IS DISTINCT FROM v_case_key
       OR v_receipt.application_url IS DISTINCT FROM v_application_url
       OR v_receipt.receipt_origin IS DISTINCT FROM 'site_confirmation'
       OR v_receipt.employer_reference IS DISTINCT FROM v_reference
       OR v_receipt.received_at IS DISTINCT FROM v_received_at
       OR v_evidence.claim_id IS DISTINCT FROM v_claim_id
       OR v_evidence.case_key IS DISTINCT FROM v_case_key
       OR v_evidence.application_url IS DISTINCT FROM v_application_url
       OR v_evidence.payload_sha256 IS DISTINCT FROM v_payload_sha256
       OR v_evidence.receipt_evidence_sha256 IS DISTINCT FROM v_receipt_evidence_sha256
       OR v_evidence.employer_reference_line IS DISTINCT FROM v_reference_line THEN
      RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'existing_receipt_conflict');
    END IF;
    v_replayed := true;
  ELSIF v_claim_state <> 'reserved' THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'claim_not_reserved');
  ELSIF v_receipt_found OR v_evidence_found THEN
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

     OR v_received_at <= v_attempt_started_at
     OR v_received_at > pg_catalog.clock_timestamp() THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'receipt_evidence_invalid');
  END IF;

  -- Lock the exact existing reservation; no caller can create or retarget a claim here.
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

  v_claim_found := FOUND;
  IF NOT v_claim_found THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'exact_reserved_claim_not_found');
  END IF;
  IF v_claimed_at > v_attempt_started_at THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'attempt_predates_reservation');
  END IF;

  SELECT * INTO v_receipt
  FROM sjm_ops.official_application_receipts_v1
  WHERE case_key = v_case_key OR application_url = v_application_url;
  v_receipt_found := FOUND;

  SELECT * INTO v_evidence
  FROM sjm_ops.official_application_receipt_evidence_v1
  WHERE claim_id = v_claim_id OR case_key = v_case_key OR application_url = v_application_url;
  v_evidence_found := FOUND;

  IF v_claim_state = 'receipt_verified' THEN
    IF NOT v_receipt_found OR NOT v_evidence_found
       OR v_receipt.case_key IS DISTINCT FROM v_case_key
       OR v_receipt.application_url IS DISTINCT FROM v_application_url
       OR v_receipt.receipt_origin IS DISTINCT FROM 'site_confirmation'
       OR v_receipt.employer_reference IS DISTINCT FROM v_reference
       OR v_receipt.received_at IS DISTINCT FROM v_received_at
       OR v_evidence.claim_id IS DISTINCT FROM v_claim_id
       OR v_evidence.case_key IS DISTINCT FROM v_case_key
       OR v_evidence.application_url IS DISTINCT FROM v_application_url
       OR v_evidence.payload_sha256 IS DISTINCT FROM v_payload_sha256
       OR v_evidence.receipt_evidence_sha256 IS DISTINCT FROM v_receipt_evidence_sha256
       OR v_evidence.employer_reference_line IS DISTINCT FROM v_reference_line THEN
      RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'existing_receipt_conflict');
    END IF;
    v_replayed := true;
  ELSIF v_claim_state <> 'reserved' THEN
    RETURN pg_catalog.jsonb_build_object('recorded', false, 'reason', 'claim_not_reserved');
  ELSIF v_receipt_found OR v_evidence_found THEN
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
