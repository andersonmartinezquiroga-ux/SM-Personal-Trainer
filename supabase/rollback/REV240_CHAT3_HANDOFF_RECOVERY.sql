-- MANUAL ROLLBACK ONLY for REV240 Chat 3 handoff recovery.
-- Before production use: pause cron job 75 and wait for any safe-cycle run to finish.
-- This script refuses to discard recovery rows. Export/reconcile them manually first.
-- Run only after the matching forward migration has been applied and reviewed.

BEGIN;

DO $rollback_guard$
BEGIN
  IF to_regclass('sjm_ops.factory360_handoff_recovery_v1') IS NULL THEN
    RAISE EXCEPTION 'recovery table is absent; forward migration may not be applied';
  END IF;

  IF EXISTS (SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1) THEN
    RAISE EXCEPTION 'recovery table is not empty; export and reconcile rows before rollback';
  END IF;

  IF pg_catalog.strpos(
       pg_catalog.pg_get_functiondef('sjm_ops.factory360_public_proof_handoff_v1()'::regprocedure),
       'REV240_CHAT3_HANDOFF_RECOVERY_CANDIDATE_20261211'
     ) = 0 THEN
    RAISE EXCEPTION 'live handoff function no longer matches this rollback candidate';
  END IF;

  IF pg_catalog.md5(
       pg_catalog.pg_get_functiondef('sjm_ops.factory360_public_proof_handoff_v1()'::regprocedure)
     ) <> '2d4d7bdc09a1d1b05c978d778bdc4002' THEN
    RAISE EXCEPTION 'live handoff function checksum differs from the reviewed rollback target';
  END IF;

  IF NOT pg_catalog.pg_try_advisory_xact_lock(9063601494) THEN
    RAISE EXCEPTION 'handoff recovery worker is active; wait for it to finish before rollback';
  END IF;

  -- In production, require cron job 75 to be paused and all of its runs stopped.
  -- Disposable CI omits cron entirely until the workflow creates a controlled fixture.
  IF pg_catalog.to_regclass('cron.job') IS NOT NULL THEN
    IF pg_catalog.to_regclass('cron.job_run_details') IS NULL THEN
      RAISE EXCEPTION 'cannot verify cron job 75 is stopped; cron.job_run_details is unavailable';
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM cron.job WHERE jobid = 75 AND active IS FALSE
    ) THEN
      RAISE EXCEPTION 'pause cron job 75 before rollback';
    END IF;

    IF EXISTS (
      SELECT 1 FROM cron.job_run_details
      WHERE jobid = 75 AND status = 'running'
    ) THEN
      RAISE EXCEPTION 'wait for cron job 75 to finish before rollback';
    END IF;

    IF EXISTS (
      SELECT 1 FROM pg_catalog.pg_stat_activity
      WHERE pid <> pg_catalog.pg_backend_pid()
        AND state = 'active'
        AND query ILIKE '%factory360_safe_cycle_v1%'
    ) THEN
      RAISE EXCEPTION 'a safe-cycle worker is still active; wait before rollback';
    END IF;
  END IF;
END
$rollback_guard$;

CREATE OR REPLACE FUNCTION sjm_ops.factory360_public_proof_handoff_v1()
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
DECLARE v_item text; v_advances int:=0; v_step jsonb; v_attempted int:=0; v_errors int:=0; v_seen text[]:=ARRAY[]::text[];
BEGIN
 IF NOT pg_catalog.pg_try_advisory_xact_lock(9063601494) THEN
   RETURN pg_catalog.jsonb_build_object('status','busy','advanced_to_eligibility',0);
 END IF;
 FOR v_item IN
 SELECT i.item_key
 FROM sjm_ops.factory360_items_v1 i
 JOIN sjm_ops.cases c ON c.case_key=i.origin_case_key
 JOIN sjm_ops.public_job_site_allowlist a ON a.url=c.source_url AND a.enabled IS TRUE
 JOIN sjm_ops.factory360_source_proofs_v1 p ON
   p.item_key=i.item_key AND p.source_url=c.source_url
   AND p.proof_kind='official_job_listing'
   AND p.evidence_scope='public_job_listing_only'
 JOIN sjm_ops.browser_jobs b ON
   p.source_ref='official:'||c.source_url||'#sjm-browser-inspection-'||b.id::text
   AND p.proof_key='F360-PUBLIC-INSPECT-'||pg_catalog.md5(i.item_key||':'||b.id::text)
   AND b.target_url=c.source_url AND b.operation='inspect' AND b.state='done'
   AND b.completed_at=p.observed_at AND b.completed_at<=pg_catalog.now()
   AND b.completed_at>pg_catalog.now()-interval '48 hours'
   AND b.response_summary->>'passed'='true'
   AND b.response_summary->>'submitted'='false'
   AND b.response_summary->>'http_status'='200'
   AND b.response_summary->>'semantic_status'='inspection_candidate_only'
   AND b.response_summary->>'listing_visible'='true'
   AND b.response_summary->>'application_form_visible'='true'
   AND b.response_summary->>'challenge_detected'='false'
   AND b.response_summary->>'final_url'=c.source_url
 WHERE NOT i.is_synthetic AND i.current_station=4 AND i.run_state='blocked'
   AND c.project_key='commercial' AND c.lane='radar'
   AND c.case_key ~ '^radar[1-6]:'
   AND c.status IN ('identified','eligibility_review','draft')
   AND p.valid_through>pg_catalog.now()
   AND p.observed_at<=pg_catalog.now()
   AND pg_catalog.length(pg_catalog.btrim(p.evidence_note))>=70
   AND EXISTS (SELECT 1 FROM sjm_ops.factory360_events_v1 ev
               WHERE ev.item_key=i.item_key AND ev.station_no=3 AND ev.outcome='pass')
   AND NOT EXISTS (SELECT 1 FROM sjm_ops.official_application_receipts_v1 r
                   WHERE r.case_key=c.case_key OR r.application_url=c.source_url)
   AND NOT EXISTS (SELECT 1 FROM sjm_ops.application_submission_claims_v1 cl
                   WHERE cl.case_key=c.case_key OR cl.application_url=c.source_url)
   AND NOT EXISTS (SELECT 1 FROM sjm_ops.browser_jobs newer
                   WHERE newer.target_url=c.source_url AND newer.operation='inspect'
                     AND newer.id>b.id AND newer.state IN ('queued','waiting','failed'))
 ORDER BY b.completed_at DESC, i.item_key
 LIMIT 3 FOR UPDATE OF i SKIP LOCKED
 LOOP
   IF v_item=ANY(v_seen) THEN CONTINUE; END IF;
   v_seen:=array_append(v_seen,v_item);
   v_attempted:=v_attempted+1;
   BEGIN
   v_step:=sjm_ops.factory360_source_proof_gate_v1(v_item);
   IF v_step->>'station_4'='pass'
     AND v_step->>'next_station'='5'
     AND v_step->>'application_submitted'='false'
     THEN v_advances:=v_advances+1;
   END IF;
   EXCEPTION WHEN OTHERS THEN v_errors:=v_errors+1;
   END;
 END LOOP;
 RETURN pg_catalog.jsonb_build_object('status','ok',
    'scoped_candidates_checked',v_attempted,'retryable_errors',v_errors,
    'advanced_to_eligibility',v_advances,
    'eligibility_verified',false,'external_submission',false);
END $function$;

REVOKE ALL ON FUNCTION sjm_ops.factory360_public_proof_handoff_v1()
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION sjm_ops.factory360_public_proof_handoff_v1()
  TO service_role;

DROP TABLE sjm_ops.factory360_handoff_recovery_v1;
DROP INDEX sjm_ops.factory360_events_item_station_outcome_v1_idx;

COMMIT;
