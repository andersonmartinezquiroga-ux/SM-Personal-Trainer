-- Rev240 Chat4 — isolated candidate for preserving the source's declared location heading.
-- Apply only after review and only through a separately approved deployment.
-- This does not alter evidence rows, stages, eligibility decisions, or submissions.
CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_eligibility_triage_tick_v1()
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
DECLARE n integer; location_review integer; consent_review integer;
BEGIN
 IF coalesce((SELECT pausa FROM sjm_ops.mando18_modo ORDER BY id DESC LIMIT 1),false) THEN
 RETURN jsonb_build_object('status','paused','new_triage',0,'external_submissions',0); END IF;
 IF NOT pg_try_advisory_xact_lock(9063601927) THEN RETURN jsonb_build_object('status','busy','new_triage',0,'external_submissions',0); END IF;
 WITH latest AS MATERIALIZED (
 SELECT DISTINCT ON (e.case_key) e.*
 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e
 JOIN sjm_ops.cases c ON c.case_key=e.case_key
 JOIN sjm_ops.application_pipeline p ON p.case_key=c.case_key AND p.official_url=c.source_url
 WHERE c.project_key='commercial' AND c.lane='radar' AND c.status IN ('identified','eligibility_review','draft')
 AND p.stage IN ('needs_eligibility','needs_adapter','identified')
 AND (e.official_url=c.source_url OR (
   e.official_url ~ '^https://job-boards[.]eu[.]greenhouse[.]io/agency/jobs/[0-9]+$'
   AND c.source_url ~ '^https://job-boards[.]greenhouse[.]io/agency/jobs/[0-9]+$'
   AND replace(e.official_url,'https://job-boards.eu.greenhouse.io/','https://job-boards.greenhouse.io/')=c.source_url
 ))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.mando18_permisos m WHERE split_part(m.enlace,'#',1) IN (e.official_url,c.source_url) AND m.decision IN ('rechazar','posponer'))
 AND e.last_observed BETWEEN now()-interval '48 hours' AND now()
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.official_application_receipts_v1 r WHERE r.case_key=c.case_key OR r.application_url=c.source_url)
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.application_submission_claims_v1 r WHERE r.case_key=c.case_key OR r.application_url=c.source_url)
 ORDER BY e.case_key,e.last_observed DESC,e.content_digest
 ), picked AS MATERIALIZED (
 SELECT * FROM latest e WHERE NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_eligibility_triage_v1 t WHERE t.case_key=e.case_key AND t.content_digest=e.content_digest AND t.rule_version=2)
 ORDER BY e.last_observed DESC,e.case_key LIMIT 50
 ), flags AS (
 SELECT e.case_key,e.content_digest,f.*
 FROM picked e
 CROSS JOIN LATERAL sjm_ops.radar_mundial_filter_signals_v2(
   coalesce(nullif(btrim(e.declared_location),''),e.location_scope),
   e.title,
   e.description_excerpt
 ) f
 ), written AS (
 INSERT INTO sjm_ops.radar_mundial_eligibility_triage_v1(case_key,content_digest,rule_version,location_signal,work_language_signal,fee_signal,special_consent_signal,profile_signal,review_state)
 SELECT case_key,content_digest,2,location_signal,work_language_signal,fee_signal,special_consent_signal,profile_signal,review_state
 FROM flags ON CONFLICT DO NOTHING RETURNING review_state
 )
 SELECT count(*),count(*) FILTER(WHERE review_state='location_review_required'),count(*) FILTER(WHERE review_state='special_consent_review_required') INTO n,location_review,consent_review FROM written;
 RETURN jsonb_build_object('status','ok','new_triage',n,'location_review',location_review,'special_consent_review',consent_review,'rule_version',2,'eligibility_confirmed',false,'external_submissions',0);
END $function$;
