-- REVISION 240 / CHAT 5 — ISOLATED INTEGRATION REGRESSION HARNESS
-- Base: shared checkpoint revision 496 only.
-- TEST ONLY: applies the existing-flow patch inside a PL/pgSQL subtransaction,
-- verifies expired, contradictory, and current-official-source routing, then
-- deliberately rolls back all DDL and fixture changes. It does NOT deploy,
-- alter grants/permissions/schedules, submit applications, or spend money.
-- A production rollout requires a separately authorized deployment.
DO $rev240_chat5$
DECLARE
  v text;
  old text;
  new text;
  v_case text := 'radar2:usca:meridial-business-management-ai-20261120';
  v_original_evidence text;
  v_original_due timestamptz;
  v_stage text;
  v_dispatch text;
  v_authorizes boolean;
  v_form_for_preparation boolean;
  v_case_approval boolean;
  v_result jsonb;
BEGIN
  BEGIN
    EXECUTE $ddl$
      CREATE OR REPLACE VIEW sjm_ops.radar_mundial_source_preflight_v1
      WITH (security_invoker=true) AS
      WITH base AS (
        SELECT c.case_key, c.source_url,
               sjm_ops.radar_mundial_validity_gate_v1(c.case_key) AS date_status
        FROM sjm_ops.cases c
        WHERE c.project_key='commercial' AND c.lane='radar'
          AND c.case_key ~ '^radar([1-9]|1[0-8]):'
      ),
      signals AS (
        SELECT b.*,
          EXISTS (SELECT 1 FROM sjm_ops.public_job_site_allowlist a WHERE a.url=b.source_url AND a.enabled) AS allowlisted,
          EXISTS (
            SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e
            WHERE e.case_key=b.case_key AND e.official_url=b.source_url
              AND e.last_observed BETWEEN now()-interval '48 hours' AND now()
          ) AS listing_current,
          EXISTS (
            SELECT 1 FROM sjm_ops.radar_mundial_public_requirements_v1 r
            JOIN sjm_ops.browser_jobs j ON j.id=r.browser_job_id
            WHERE r.case_key=b.case_key AND r.official_url=b.source_url
              AND r.observed_at<=now() AND r.valid_through>now()
              AND j.state='done' AND j.operation='inspect'
              AND j.target_url=b.source_url AND j.completed_at=r.observed_at
              AND j.response_summary->>'workflow_schema'='sjm-own-executor-workflow-v1'
              AND j.response_summary->>'final_url'=b.source_url
              AND j.response_summary->>'http_status'='200'
              AND j.response_summary->>'passed'='true'
              AND j.response_summary->>'submitted'='false'
              AND j.response_summary->>'challenge_detected'='false'
              AND j.response_summary->>'application_form_visible'='true'
          ) AS form_current,
          EXISTS (
            SELECT 1 FROM sjm_ops.radar_mundial_api_form_evidence_v1 a
            WHERE a.case_key=b.case_key AND a.official_url=b.source_url
              AND a.state='captured' AND a.http_status=200
              AND a.observed_at BETWEEN now()-interval '24 hours' AND now()
              AND a.public_schema IS NOT NULL AND a.evidence_digest IS NOT NULL
          ) AS api_schema_current
        FROM base b
      )
      SELECT case_key, source_url, date_status, allowlisted,
             listing_current, form_current, api_schema_current,
        CASE
          WHEN date_status NOT IN ('DATE_REVIEW_ONLY','NO_DEADLINE_EXTRACTED') THEN date_status
          WHEN NOT allowlisted THEN 'OFFICIAL_SITE_NOT_ALLOWLISTED'
          WHEN NOT listing_current THEN 'OFFICIAL_LISTING_MISSING_OR_STALE'
          WHEN NOT form_current THEN 'PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE'
          WHEN NOT api_schema_current THEN 'API_FORM_SCHEMA_MISSING_OR_STALE'
          ELSE 'SOURCE_READY_FOR_FILTER_ONLY'
        END AS gate_status,
        true AS filter_only,
        false AS authorizes_submission
      FROM signals
    $ddl$;

    v := rtrim(pg_get_viewdef('sjm_ops.radar_mundial_preparation_packet_v1'::regclass,true), E';' || chr(10) || ' ');
    IF strpos(v,'radar_mundial_source_preflight_v1')=0 THEN
      EXECUTE 'CREATE OR REPLACE VIEW sjm_ops.radar_mundial_preparation_packet_v1 WITH (security_invoker=true) AS '
        || v
        || ' AND EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g'
        || ' WHERE g.case_key=c.case_key AND g.source_url=c.source_url'
        || ' AND g.gate_status=''SOURCE_READY_FOR_FILTER_ONLY'')';
    END IF;

    v := pg_get_viewdef('sjm_ops.radar_mundial_eligibility_dispatch_v1'::regclass,true);
    old := 'WHEN (c.status = ANY (ARRAY[''identified''::text, ''eligibility_review''::text, ''draft''::text])) AND (sjm_ops.radar_mundial_validity_gate_v1(c.case_key) <> ALL (ARRAY[''DATE_REVIEW_ONLY''::text, ''NO_DEADLINE_EXTRACTED''::text])) THEN ''RECHECK_OFFICIAL_DATES_AND_RULES''::text';
    IF strpos(v,old)=0 THEN RAISE EXCEPTION 'dispatch_date_branch_not_found'; END IF;
    new := old || E'\n' ||
      'WHEN (c.status = ANY (ARRAY[''identified''::text, ''eligibility_review''::text, ''draft''::text])) AND NOT EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=c.case_key AND e.official_url=c.source_url AND e.last_observed BETWEEN now()-interval ''48 hours'' AND now()) THEN ''VERIFY_OFFICIAL_SOURCE''::text' || E'\n' ||
      'WHEN (c.status = ANY (ARRAY[''identified''::text, ''eligibility_review''::text, ''draft''::text])) AND EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=c.case_key AND e.official_url=c.source_url AND e.last_observed BETWEEN now()-interval ''48 hours'' AND now()) AND NOT EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g WHERE g.case_key=c.case_key AND g.source_url=c.source_url AND g.gate_status=''SOURCE_READY_FOR_FILTER_ONLY'') THEN ''FILTER_OFFICIAL_SOURCE_ONLY''::text';
    v := replace(v,old,new);
    EXECUTE 'CREATE OR REPLACE VIEW sjm_ops.radar_mundial_eligibility_dispatch_v1 WITH (security_invoker=true) AS ' || v;

    v := pg_get_functiondef('sjm_ops.radar_mundial_sync_preparation_action_v1()'::regprocedure);
    old := ' ))' || chr(10) || ' AND NOT EXISTS(SELECT 1 FROM sjm_ops.mando18_permisos';
    IF strpos(v,old)=0 THEN RAISE EXCEPTION 'sync_url_branch_end_anchor_not_found'; END IF;
    v := replace(v,old,' ))' || E'\n AND sjm_ops.radar_mundial_validity_gate_v1(c.case_key) IN (''DATE_REVIEW_ONLY'',''NO_DEADLINE_EXTRACTED'')' || chr(10) || ' AND NOT EXISTS(SELECT 1 FROM sjm_ops.mando18_permisos');

    old := 'AND r.observed_at<=now() AND r.valid_through>now()';
    IF strpos(v,old)=0 THEN RAISE EXCEPTION 'sync_form_freshness_anchor_not_found'; END IF;
    v := replace(v,old,old ||
      ' AND EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=c.case_key AND e.official_url=c.source_url AND e.last_observed BETWEEN now()-interval ''48 hours'' AND now())' ||
      ' AND sjm_ops.radar_mundial_validity_gate_v1(c.case_key) IN (''DATE_REVIEW_ONLY'',''NO_DEADLINE_EXTRACTED'')');

    old := 'strpos(coalesce(p.required_action,''''),''RADAR_FORM['')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_public_requirements_v1 v WHERE v.case_key=p.case_key AND v.official_url=p.official_url AND v.observed_at<=now() AND v.valid_through>now()) expire_form,';
    IF strpos(v,old)=0 THEN RAISE EXCEPTION 'sync_expire_form_anchor_not_found'; END IF;
    new := 'strpos(coalesce(p.required_action,''''),''RADAR_FORM['')>0 AND (' ||
      'NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_public_requirements_v1 v WHERE v.case_key=p.case_key AND v.official_url=p.official_url AND v.observed_at<=now() AND v.valid_through>now()) OR ' ||
      'NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=p.case_key AND e.official_url=p.official_url AND e.last_observed BETWEEN now()-interval ''48 hours'' AND now()) OR ' ||
      'sjm_ops.radar_mundial_validity_gate_v1(p.case_key) NOT IN (''DATE_REVIEW_ONLY'',''NO_DEADLINE_EXTRACTED'')) expire_form,';
    v := replace(v,old,new);

    old := 'strpos(coalesce(p.required_action,''''),''RADAR_FILTRO['')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=p.case_key AND e.last_observed BETWEEN now()-interval ''48 hours'' AND now()) expire_filter';
    IF strpos(v,old)=0 THEN RAISE EXCEPTION 'sync_expire_filter_anchor_not_found'; END IF;
    new := 'strpos(coalesce(p.required_action,''''),''RADAR_FILTRO['')>0 AND (' ||
      'NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=p.case_key AND e.official_url=p.official_url AND e.last_observed BETWEEN now()-interval ''48 hours'' AND now()) OR ' ||
      'sjm_ops.radar_mundial_validity_gate_v1(p.case_key) NOT IN (''DATE_REVIEW_ONLY'',''NO_DEADLINE_EXTRACTED'')) expire_filter';
    v := replace(v,old,new);
    EXECUTE v;

    SELECT c.evidence,c.due_at,p.stage,h.form_for_preparation,h.case_approval
      INTO v_original_evidence,v_original_due,v_stage,v_form_for_preparation,v_case_approval
    FROM sjm_ops.cases c
    JOIN sjm_ops.application_pipeline p ON p.case_key=c.case_key AND p.official_url=c.source_url
    JOIN sjm_ops.radar_mundial_submission_handoff_v1 h ON h.case_key=c.case_key AND h.official_url=c.source_url
    WHERE c.case_key=v_case;
    IF NOT FOUND THEN RAISE EXCEPTION 'positive_fixture_missing'; END IF;
    IF NOT EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g WHERE g.case_key=v_case AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY') THEN
      RAISE EXCEPTION 'positive_official_source_did_not_pass_filter';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_preparation_packet_v1 k WHERE k.case_key=v_case) THEN
      RAISE EXCEPTION 'positive_source_packet_not_created';
    END IF;
    SELECT d.dispatch,d.authorizes_submission INTO v_dispatch,v_authorizes
    FROM sjm_ops.radar_mundial_eligibility_dispatch_v1 d WHERE d.case_key=v_case;
    IF v_dispatch IS DISTINCT FROM 'REVIEW_COLLECTED_REQUIREMENTS' OR v_authorizes IS DISTINCT FROM false THEN
      RAISE EXCEPTION 'positive_source_did_not_stop_at_filter: %, %',v_dispatch,v_authorizes;
    END IF;
    IF v_stage IS DISTINCT FROM 'needs_eligibility' OR v_form_for_preparation IS DISTINCT FROM false OR v_case_approval IS DISTINCT FROM false THEN
      RAISE EXCEPTION 'positive_source_passed_preparation_or_approval';
    END IF;
    IF EXISTS (SELECT 1 FROM sjm_ops.official_application_receipts_v1 r WHERE r.case_key=v_case OR r.application_url=(SELECT source_url FROM sjm_ops.cases WHERE case_key=v_case))
       OR EXISTS (SELECT 1 FROM sjm_ops.application_submission_claims_v1 r WHERE r.case_key=v_case OR r.application_url=(SELECT source_url FROM sjm_ops.cases WHERE case_key=v_case)) THEN
      RAISE EXCEPTION 'positive_fixture_has_receipt_or_submission_claim';
    END IF;

    BEGIN
      UPDATE sjm_ops.cases SET due_at=now()-interval '2 days' WHERE case_key=v_case;
      IF (SELECT gate_status FROM sjm_ops.radar_mundial_source_preflight_v1 WHERE case_key=v_case) <> 'EXPIRED_DEADLINE' THEN
        RAISE EXCEPTION 'expired_source_not_blocked';
      END IF;
      IF EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_preparation_packet_v1 WHERE case_key=v_case) THEN
        RAISE EXCEPTION 'expired_source_entered_preparation_filter';
      END IF;
      SELECT dispatch INTO v_dispatch FROM sjm_ops.radar_mundial_eligibility_dispatch_v1 WHERE case_key=v_case;
      IF v_dispatch <> 'RECHECK_EXPIRED_DEADLINE' THEN RAISE EXCEPTION 'expired_source_dispatch_not_blocked: %',v_dispatch; END IF;
      RAISE SQLSTATE 'ZX002';
    EXCEPTION WHEN SQLSTATE 'ZX002' THEN NULL;
    END;

    BEGIN
      UPDATE sjm_ops.cases
      SET due_at=NULL,
          evidence=v_original_evidence || E'\nfecha límite 2026-12-15; fecha de cierre 3 de diciembre de 2026'
      WHERE case_key=v_case;
      IF (SELECT gate_status FROM sjm_ops.radar_mundial_source_preflight_v1 WHERE case_key=v_case) <> 'CONFLICTING_DEADLINES' THEN
        RAISE EXCEPTION 'conflicting_source_not_blocked';
      END IF;
      IF EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_preparation_packet_v1 WHERE case_key=v_case) THEN
        RAISE EXCEPTION 'conflicting_source_entered_preparation_filter';
      END IF;
      SELECT dispatch INTO v_dispatch FROM sjm_ops.radar_mundial_eligibility_dispatch_v1 WHERE case_key=v_case;
      IF v_dispatch <> 'RECHECK_OFFICIAL_DATES_AND_RULES' THEN RAISE EXCEPTION 'conflicting_source_dispatch_not_blocked: %',v_dispatch; END IF;
      RAISE SQLSTATE 'ZX003';
    EXCEPTION WHEN SQLSTATE 'ZX003' THEN NULL;
    END;

    IF NOT EXISTS (
      SELECT 1 FROM sjm_ops.cases c
      WHERE c.case_key=v_case AND c.due_at IS NOT DISTINCT FROM v_original_due
        AND c.evidence IS NOT DISTINCT FROM v_original_evidence
    ) THEN RAISE EXCEPTION 'test_fixture_not_restored'; END IF;
    IF NOT EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_preparation_packet_v1 WHERE case_key=v_case) THEN
      RAISE EXCEPTION 'positive_fixture_not_restored';
    END IF;

    v := pg_get_functiondef('sjm_ops.radar_mundial_sync_preparation_action_v1()'::regprocedure);
    IF strpos(v,'radar_mundial_validity_gate_v1(c.case_key) IN')=0
       OR strpos(v,'e.official_url=c.source_url')=0
       OR strpos(v,'external_submissions')=0
       OR strpos(v,'stage_changes')=0 THEN
      RAISE EXCEPTION 'sync_function_not_fully_guarded';
    END IF;

    v_result := jsonb_build_object(
      'revision_base',496,
      'patch','radar_mundial_source_preflight_v1 + existing preparation/dispatch/sync integration',
      'expired_source','blocked; packet excluded; RECHECK_EXPIRED_DEADLINE',
      'conflicting_source','blocked; packet excluded; RECHECK_OFFICIAL_DATES_AND_RULES',
      'current_official_source','SOURCE_READY_FOR_FILTER_ONLY; REVIEW_COLLECTED_REQUIREMENTS; authorizes_submission=false',
      'preparation_approval','false',
      'pipeline_stage','needs_eligibility unchanged',
      'receipts_or_claims','none',
      'external_submissions',0,
      'schedule_or_permission_changes',0,
      'test_mode','isolated savepoint; all DDL and fixture mutations rolled back'
    );
    RAISE SQLSTATE 'ZX001';
  EXCEPTION WHEN SQLSTATE 'ZX001' THEN
    RAISE NOTICE 'REV240_CHAT5_QA_PASS %',v_result;
  END;
END
$rev240_chat5$;