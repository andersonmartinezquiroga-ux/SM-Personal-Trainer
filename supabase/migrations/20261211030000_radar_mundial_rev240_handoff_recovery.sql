-- REV240 Chat 3: isolated proposal for idempotent station-4 handoff recovery.
-- This migration is a candidate only. Do not deploy without owner review.
-- It does not read, write, or create application receipts or submission claims.

-- Supports exact station-event checkpoint lookups and the existing item_key FK.
CREATE INDEX factory360_events_item_station_outcome_v1_idx
  ON sjm_ops.factory360_events_v1(item_key, station_no, outcome);

CREATE TABLE sjm_ops.factory360_handoff_recovery_v1 (
  item_key text NOT NULL
    REFERENCES sjm_ops.factory360_items_v1(item_key) ON DELETE RESTRICT,
  proof_key text NOT NULL,
  last_confirmed_station smallint NOT NULL
    CHECK (last_confirmed_station BETWEEN 1 AND 13),
  resume_station smallint NOT NULL
    CHECK (resume_station BETWEEN 2 AND 14),
  failure_sqlstate text NOT NULL
    CHECK (failure_sqlstate ~ '^[0-9A-Z]{5}$'),
  failure_code text NOT NULL,
  attempt_count integer NOT NULL
    CHECK (attempt_count BETWEEN 1 AND 3),
  status text NOT NULL
    CHECK (status IN ('retry_wait', 'needs_review', 'completed')),
  next_retry_at timestamptz,
  first_failed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  last_failed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (item_key, proof_key, resume_station),
  CHECK (resume_station = last_confirmed_station + 1),
  CHECK (
    (status = 'retry_wait' AND next_retry_at IS NOT NULL)
    OR (status <> 'retry_wait' AND next_retry_at IS NULL)
  )
);

CREATE INDEX factory360_handoff_recovery_due_v1_idx
  ON sjm_ops.factory360_handoff_recovery_v1(status, next_retry_at)
  WHERE status = 'retry_wait';

ALTER TABLE sjm_ops.factory360_handoff_recovery_v1 ENABLE ROW LEVEL SECURITY;
-- Cron job 75 executes this worker as postgres (the table owner).
-- Do not grant service_role: it lacks SELECT on some existing source tables,
-- and broadening those grants would be an unrelated security expansion.
REVOKE ALL ON sjm_ops.factory360_handoff_recovery_v1
  FROM PUBLIC, anon, authenticated, service_role;

CREATE OR REPLACE FUNCTION sjm_ops.factory360_public_proof_handoff_v1()
RETURNS jsonb
LANGUAGE plpgsql
SET search_path TO ''
AS $function$
-- REV240_CHAT3_HANDOFF_RECOVERY_CANDIDATE_20261211
DECLARE
  v_candidate record;
  v_item text;
  v_proof_key text;
  v_advances integer := 0;
  v_step jsonb;
  v_attempted integer := 0;
  v_errors integer := 0;
  v_auto_retry integer := 0;
  v_needs_review integer := 0;
  v_seen text[] := ARRAY[]::text[];
  v_failures jsonb := '[]'::jsonb;
  v_sqlstate text;
  v_failure_code text;
  v_retryable boolean;
  v_attempt_no integer;
  v_retry_state text;
  v_retry_at timestamptz;
BEGIN
  IF NOT pg_catalog.pg_try_advisory_xact_lock(9063601494) THEN
    RETURN pg_catalog.jsonb_build_object(
      'status', 'busy',
      'advanced_to_eligibility', 0,
      'external_submission', false
    );
  END IF;

  FOR v_candidate IN
    SELECT i.item_key, p.proof_key
    FROM sjm_ops.factory360_items_v1 i
    JOIN sjm_ops.cases c ON c.case_key = i.origin_case_key
    JOIN sjm_ops.public_job_site_allowlist a
      ON a.url = c.source_url AND a.enabled IS TRUE
    JOIN sjm_ops.factory360_source_proofs_v1 p
      ON p.item_key = i.item_key
     AND p.source_url = c.source_url
     AND p.proof_kind = 'official_job_listing'
     AND p.evidence_scope = 'public_job_listing_only'
    JOIN sjm_ops.browser_jobs b
      ON p.source_ref = 'official:' || c.source_url ||
         '#sjm-browser-inspection-' || b.id::text
     AND p.proof_key = 'F360-PUBLIC-INSPECT-' ||
         pg_catalog.md5(i.item_key || ':' || b.id::text)
     AND b.target_url = c.source_url
     AND b.operation = 'inspect'
     AND b.state = 'done'
     AND b.completed_at = p.observed_at
     AND b.completed_at <= pg_catalog.clock_timestamp()
     AND b.completed_at > pg_catalog.clock_timestamp() - interval '48 hours'
     AND b.response_summary->>'passed' = 'true'
     AND b.response_summary->>'submitted' = 'false'
     AND b.response_summary->>'http_status' = '200'
     AND b.response_summary->>'semantic_status' = 'inspection_candidate_only'
     AND b.response_summary->>'listing_visible' = 'true'
     AND b.response_summary->>'application_form_visible' = 'true'
     AND b.response_summary->>'challenge_detected' = 'false'
     AND b.response_summary->>'final_url' = c.source_url
    WHERE NOT i.is_synthetic
      AND i.current_station = 4
      AND i.run_state = 'blocked'
      AND c.project_key = 'commercial'
      AND c.lane = 'radar'
      AND c.case_key ~ '^radar[1-6]:'
      AND c.status IN ('identified', 'eligibility_review', 'draft')
      -- Match the exact proof selected by the live gate, which chooses the
      -- newest valid proof for this item/source URL regardless of proof kind.
      -- Refuse timestamp ties because the live gate has no tie-breaker.
      AND p.valid_through > pg_catalog.clock_timestamp()
      AND p.observed_at <= pg_catalog.clock_timestamp()
      AND p.observed_at >= pg_catalog.clock_timestamp() - interval '48 hours'
      AND p.observed_at = (
        SELECT pg_catalog.max(p_latest.observed_at)
        FROM sjm_ops.factory360_source_proofs_v1 p_latest
        WHERE p_latest.item_key = i.item_key
          AND p_latest.source_url = c.source_url
          AND p_latest.valid_through > pg_catalog.clock_timestamp()
          AND p_latest.observed_at <= pg_catalog.clock_timestamp()
          AND p_latest.observed_at >= pg_catalog.clock_timestamp() - interval '48 hours'
      )
      AND (
        SELECT pg_catalog.count(*)
        FROM sjm_ops.factory360_source_proofs_v1 p_latest
        WHERE p_latest.item_key = i.item_key
          AND p_latest.source_url = c.source_url
          AND p_latest.valid_through > pg_catalog.clock_timestamp()
          AND p_latest.observed_at <= pg_catalog.clock_timestamp()
          AND p_latest.observed_at >= pg_catalog.clock_timestamp() - interval '48 hours'
          AND p_latest.observed_at = p.observed_at
      ) = 1
      AND pg_catalog.length(pg_catalog.btrim(p.evidence_note)) >= 70
      AND (
        SELECT pg_catalog.count(*)
        FROM sjm_ops.factory360_events_v1 ev
        WHERE ev.item_key = i.item_key
          AND ev.station_no = 3
          AND ev.outcome = 'pass'
      ) = 1
      -- A stale station-4 queue row must not replay after ANY later
      -- confirmed or manually reconciled station has already been recorded.
      AND NOT EXISTS (
        SELECT 1
        FROM sjm_ops.factory360_events_v1 ev_after
        WHERE ev_after.item_key = i.item_key
          AND ev_after.station_no > 3
          AND ev_after.outcome IN ('pass', 'reconciled')
      )
      AND NOT EXISTS (
        SELECT 1
        FROM sjm_ops.official_application_receipts_v1 r
        WHERE r.case_key = c.case_key OR r.application_url = c.source_url
      )
      AND NOT EXISTS (
        SELECT 1
        FROM sjm_ops.application_submission_claims_v1 cl
        WHERE cl.case_key = c.case_key OR cl.application_url = c.source_url
      )
      AND NOT EXISTS (
        SELECT 1
        FROM sjm_ops.browser_jobs newer
        WHERE newer.target_url = c.source_url
          AND newer.operation = 'inspect'
          AND newer.id > b.id
          AND newer.state IN ('queued', 'waiting', 'failed')
      )
      -- Retry only when the same proof's retry window is due. Permanent or
      -- exhausted errors stay in review; a new proof_key starts a new attempt.
      AND NOT EXISTS (
        SELECT 1
        FROM sjm_ops.factory360_handoff_recovery_v1 rcv
        WHERE rcv.item_key = i.item_key
          AND rcv.proof_key = p.proof_key
          AND rcv.resume_station = 4
          AND (
            rcv.status IN ('needs_review', 'completed')
            OR (
              rcv.status = 'retry_wait'
              AND rcv.next_retry_at > pg_catalog.clock_timestamp()
            )
          )
      )
    ORDER BY b.completed_at DESC, i.item_key
    LIMIT 3
    FOR UPDATE OF i SKIP LOCKED
  LOOP
    v_item := v_candidate.item_key;
    v_proof_key := v_candidate.proof_key;

    IF v_item = ANY(v_seen) THEN
      CONTINUE;
    END IF;

    v_seen := pg_catalog.array_append(v_seen, v_item);
    v_attempted := v_attempted + 1;

    BEGIN
      -- This function atomically updates current_station and inserts the
      -- station-4 pass event. An exception rolls both writes back together.
      v_step := sjm_ops.factory360_source_proof_gate_v1(v_item);

      IF v_step->>'station_4' = 'pass'
         AND v_step->>'next_station' = '5'
         AND v_step->>'application_submitted' = 'false'
         AND v_step->>'no_submission' = 'true'
         AND v_step->>'eligibility_verified' = 'false'
         AND (
           SELECT pg_catalog.count(*)
           FROM sjm_ops.factory360_events_v1 ev4
           WHERE ev4.item_key = v_item
             AND ev4.station_no = 4
             AND ev4.outcome = 'pass'
         ) = 1
         AND EXISTS (
           SELECT 1
           FROM sjm_ops.factory360_events_v1 ev4
           WHERE ev4.item_key = v_item
             AND ev4.station_no = 4
             AND ev4.outcome = 'pass'
             AND pg_catalog.left(
               ev4.diagnostic,
               pg_catalog.length('official_source_proof=' || v_proof_key || ';')
             ) = 'official_source_proof=' || v_proof_key || ';'
         ) THEN
        v_advances := v_advances + 1;

        UPDATE sjm_ops.factory360_handoff_recovery_v1
        SET status = 'completed',
            next_retry_at = NULL,
            updated_at = pg_catalog.clock_timestamp()
        WHERE item_key = v_item
          AND proof_key = v_proof_key
          AND resume_station = 4
          AND status = 'retry_wait';
      ELSE
        -- The live gate can return a blocked JSON result without raising.
        -- Treat any unexpected result or proof mismatch as a permanent,
        -- fail-closed error so a due retry cannot spin forever.
        RAISE EXCEPTION 'factory_handoff_gate_did_not_advance_with_selected_proof'
          USING ERRCODE = 'P0001';
      END IF;

    EXCEPTION
      -- PostgreSQL deliberately excludes QUERY_CANCELED from WHEN OTHERS.
      -- Record cancellation as manual review so a timed-out/cancelled cycle
      -- cannot bypass the retry budget and be retried on every cron tick.
      WHEN query_canceled THEN
        GET STACKED DIAGNOSTICS v_sqlstate = RETURNED_SQLSTATE;
        v_errors := v_errors + 1;
        v_failure_code := 'query_canceled_requires_review';
        v_retryable := false;

        SELECT COALESCE(MAX(rcv.attempt_count), 0) + 1
        INTO v_attempt_no
        FROM sjm_ops.factory360_handoff_recovery_v1 rcv
        WHERE rcv.item_key = v_item
          AND rcv.proof_key = v_proof_key
          AND rcv.resume_station = 4;

        v_retry_state := 'needs_review';
        v_retry_at := NULL;
        v_needs_review := v_needs_review + 1;

        INSERT INTO sjm_ops.factory360_handoff_recovery_v1 (
          item_key, proof_key, last_confirmed_station, resume_station,
          failure_sqlstate, failure_code, attempt_count, status, next_retry_at,
          first_failed_at, last_failed_at, updated_at
        )
        VALUES (
          v_item, v_proof_key, 3, 4,
          v_sqlstate, v_failure_code, v_attempt_no, v_retry_state, v_retry_at,
          pg_catalog.clock_timestamp(), pg_catalog.clock_timestamp(), pg_catalog.clock_timestamp()
        )
        ON CONFLICT (item_key, proof_key, resume_station)
        DO UPDATE SET
          failure_sqlstate = EXCLUDED.failure_sqlstate,
          failure_code = EXCLUDED.failure_code,
          attempt_count = EXCLUDED.attempt_count,
          status = EXCLUDED.status,
          next_retry_at = EXCLUDED.next_retry_at,
          last_failed_at = pg_catalog.clock_timestamp(),
          updated_at = pg_catalog.clock_timestamp();

        v_failures := v_failures || pg_catalog.jsonb_build_array(
          pg_catalog.jsonb_build_object(
            'item_key', v_item,
            'last_confirmed_station', 3,
            'resume_from_station', 4,
            'proof_key', v_proof_key,
            'error_sqlstate', v_sqlstate,
            'failure_code', v_failure_code,
            'retryable', false,
            'recovery_state', v_retry_state,
            'attempt_count', v_attempt_no,
            'retry_after', NULL,
            'external_submission', false
          )
        );

      WHEN OTHERS THEN
      GET STACKED DIAGNOSTICS v_sqlstate = RETURNED_SQLSTATE;
      v_errors := v_errors + 1;

      v_failure_code := CASE v_sqlstate
        WHEN '40001' THEN 'serialization_failure'
        WHEN '40P01' THEN 'deadlock_detected'
        WHEN '55P03' THEN 'lock_not_available'
        ELSE 'unexpected_non_retryable_exception'
      END;
      v_retryable := v_sqlstate IN ('40001', '40P01', '55P03');

      SELECT COALESCE(MAX(rcv.attempt_count), 0) + 1
      INTO v_attempt_no
      FROM sjm_ops.factory360_handoff_recovery_v1 rcv
      WHERE rcv.item_key = v_item
        AND rcv.proof_key = v_proof_key
        AND rcv.resume_station = 4;

      IF v_retryable AND v_attempt_no < 3 THEN
        v_retry_state := 'retry_wait';
        v_retry_at := pg_catalog.clock_timestamp()
          + pg_catalog.make_interval(mins => (pg_catalog.power(2, v_attempt_no - 1))::integer);
        v_auto_retry := v_auto_retry + 1;
      ELSE
        v_retry_state := 'needs_review';
        v_retry_at := NULL;
        v_needs_review := v_needs_review + 1;
      END IF;

      INSERT INTO sjm_ops.factory360_handoff_recovery_v1 (
        item_key, proof_key, last_confirmed_station, resume_station,
        failure_sqlstate, failure_code, attempt_count, status, next_retry_at,
        first_failed_at, last_failed_at, updated_at
      )
      VALUES (
        v_item, v_proof_key, 3, 4,
        v_sqlstate, v_failure_code, v_attempt_no, v_retry_state, v_retry_at,
        pg_catalog.clock_timestamp(), pg_catalog.clock_timestamp(), pg_catalog.clock_timestamp()
      )
      ON CONFLICT (item_key, proof_key, resume_station)
      DO UPDATE SET
        failure_sqlstate = EXCLUDED.failure_sqlstate,
        failure_code = EXCLUDED.failure_code,
        attempt_count = EXCLUDED.attempt_count,
        status = EXCLUDED.status,
        next_retry_at = EXCLUDED.next_retry_at,
        last_failed_at = pg_catalog.clock_timestamp(),
        updated_at = pg_catalog.clock_timestamp();

      v_failures := v_failures || pg_catalog.jsonb_build_array(
        pg_catalog.jsonb_build_object(
          'item_key', v_item,
          'last_confirmed_station', 3,
          'resume_from_station', 4,
          'proof_key', v_proof_key,
          'error_sqlstate', v_sqlstate,
          'failure_code', v_failure_code,
          'retryable', v_retryable,
          'recovery_state', v_retry_state,
          'attempt_count', v_attempt_no,
          'retry_after', v_retry_at,
          'external_submission', false
        )
      );
    END;
  END LOOP;

  RETURN pg_catalog.jsonb_build_object(
    'status', 'ok',
    'scoped_candidates_checked', v_attempted,
    -- Kept for compatibility: this is the total caught exception count.
    'retryable_errors', v_errors,
    'auto_retry_scheduled', v_auto_retry,
    'needs_review_errors', v_needs_review,
    'handoff_failures', v_failures,
    'advanced_to_eligibility', v_advances,
    'eligibility_verified', false,
    'external_submission', false
  );
END
$function$;

REVOKE ALL ON FUNCTION sjm_ops.factory360_public_proof_handoff_v1()
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION sjm_ops.factory360_public_proof_handoff_v1()
  TO service_role;
