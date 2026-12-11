-- Radar Mundial / Chat 5 — Rev. 240
-- Source validity + official listing + browser/API form requirements in preparation.
-- Reuses the deployed deadline reader and existing handoff/sync flow.
-- Source provenance recovered from sjm-control.supabase_migrations.schema_migrations.statements: preparation view 20261210135951 (baseline matches current pg_get_viewdef after canonical SQL formatting); dispatch view 20261209195848 with deadline follow-up 20261210024446; sync function 20261210024325 (exact current pg_get_functiondef match); supporting document requirements/handoff 20261210180219. This candidate adds the new source-preflight view and fail-closed gates; it is a proposal, not an original deployed migration.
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
    EXISTS (SELECT 1 FROM sjm_ops.public_job_site_allowlist a
            WHERE a.url=b.source_url AND a.enabled) AS allowlisted,
    EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e
            WHERE e.case_key=b.case_key AND e.official_url=b.source_url
              AND e.last_observed BETWEEN now()-interval '48 hours' AND now()) AS listing_current,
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
        AND j.response_summary->>'automatic_submission_enabled'='false'
        AND j.response_summary->'full_form_readiness'->>'metadata_complete'='true'
        AND j.response_summary->'full_form_readiness'->>'full_form_verified'='true'
        AND (j.response_summary->'full_form_readiness'->>'missing_required_count') ~ '^[0-9]+$'
        AND (j.response_summary->'full_form_readiness'->>'missing_required_count')::integer=0
        AND (j.response_summary->'full_form_readiness'->>'unidentified_required_count') ~ '^[0-9]+$'
        AND (j.response_summary->'full_form_readiness'->>'unidentified_required_count')::integer=0
    ) AS form_current,
    EXISTS (
      SELECT 1 FROM sjm_ops.radar_mundial_api_form_evidence_v1 a
      WHERE a.case_key=b.case_key AND a.official_url=b.source_url
        AND a.state='captured' AND a.http_status=200
        AND a.observed_at BETWEEN now()-interval '24 hours' AND now()
        AND a.evidence_digest IS NOT NULL AND a.evidence_digest<>''
        -- The current API adapter is Greenhouse-only. Unknown ATS/API hosts fail closed.
        AND a.api_url ~ '^https://boards-api[.]greenhouse[.]io/v1/boards/[A-Za-z0-9_-]+/jobs/[0-9]+([?][^#]*)?$'
        AND b.source_url ~ '^https://job-boards([.]eu)?[.]greenhouse[.]io/[A-Za-z0-9_-]+/jobs/[0-9]+$'
        AND split_part(split_part(a.api_url,'/v1/boards/',2),'/jobs/',1) =
            split_part(split_part(b.source_url,'.io/',2),'/jobs/',1)
        AND a.returned_url ~ '^https://'
        AND (
          a.returned_url = b.source_url
          OR (
            lower(substring(a.returned_url from '^https://([^/:?#]+)')) IN
              ('job-boards.eu.greenhouse.io','job-boards.greenhouse.io')
            AND lower(substring(b.source_url from '^https://([^/:?#]+)')) IN
              ('job-boards.eu.greenhouse.io','job-boards.greenhouse.io')
            AND regexp_replace(a.returned_url,'^https://[^/]+','') =
                regexp_replace(b.source_url,'^https://[^/]+','')
          )
        )
        AND a.job_id = substring(b.source_url from '/jobs/([0-9]+)')
        AND jsonb_typeof(a.public_schema)='object'
        AND jsonb_typeof(a.public_schema->'questions')='array'
        AND a.question_count > 0
        AND a.question_count = jsonb_array_length(a.public_schema->'questions')
        AND a.required_count IS NOT NULL
        AND a.required_count = (
          SELECT count(*) FROM jsonb_array_elements(a.public_schema->'questions') q(item)
          WHERE q.item->>'required'='true'
        )
        AND NOT EXISTS (
          SELECT 1 FROM jsonb_array_elements(a.public_schema->'questions') q(item)
          WHERE q.item->'fields' IS NOT NULL
            AND jsonb_typeof(q.item->'fields')<>'array'
        )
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
FROM signals;

CREATE OR REPLACE VIEW sjm_ops.radar_mundial_preparation_packet_v1
WITH (security_invoker=true) AS
WITH newest AS (
         SELECT DISTINCT ON (radar_mundial_api_form_evidence_v1.case_key, radar_mundial_api_form_evidence_v1.official_url) radar_mundial_api_form_evidence_v1.request_id,
            radar_mundial_api_form_evidence_v1.case_key,
            radar_mundial_api_form_evidence_v1.official_url,
            radar_mundial_api_form_evidence_v1.api_url,
            radar_mundial_api_form_evidence_v1.job_id,
            radar_mundial_api_form_evidence_v1.requested_at,
            radar_mundial_api_form_evidence_v1.observed_at,
            radar_mundial_api_form_evidence_v1.http_status,
            radar_mundial_api_form_evidence_v1.state,
            radar_mundial_api_form_evidence_v1.returned_url,
            radar_mundial_api_form_evidence_v1.question_count,
            radar_mundial_api_form_evidence_v1.required_count,
            radar_mundial_api_form_evidence_v1.evidence_digest,
            radar_mundial_api_form_evidence_v1.public_schema
           FROM sjm_ops.radar_mundial_api_form_evidence_v1
          WHERE radar_mundial_api_form_evidence_v1.state = 'captured'::text AND radar_mundial_api_form_evidence_v1.http_status = 200 AND radar_mundial_api_form_evidence_v1.observed_at >= (now() - '24:00:00'::interval) AND radar_mundial_api_form_evidence_v1.observed_at <= now()
          ORDER BY radar_mundial_api_form_evidence_v1.case_key, radar_mundial_api_form_evidence_v1.official_url, radar_mundial_api_form_evidence_v1.observed_at DESC, radar_mundial_api_form_evidence_v1.request_id DESC
        )
 SELECT e.case_key,
    e.official_url,
    e.observed_at,
    e.evidence_digest,
    e.required_count,
    e.public_schema ->> 'declared_location'::text AS declared_location,
    e.public_schema ->> 'language_of_listing'::text AS listing_language,
    qs.required_questions,
    qs.colombia_selectable,
    qs.non_us_option,
    qs.spanish_selectable,
    qs.linkedin_required,
    qs.privacy_ack_required,
    qs.resume_required,
    qs.phone_required,
    loc.required_location_fields,
    t.location_signal,
    t.work_language_signal,
    t.fee_signal,
    t.special_consent_signal,
    h.next_step AS executor_next_step,
    'country/language dropdowns are not eligibility evidence; listing language is not work language; no consent or personal data prepared'::text AS limitations,
    false AS authorizes_submission,
    COALESCE(prep.next_preparation_action, 'no_matching_application_preparation'::text) AS application_preparation_action,
    COALESCE(prep.document_draft_status, 'no_document_draft_packet'::text) AS document_draft_status,
    COALESCE(prep.document_draft_count, 0::bigint) AS document_draft_count,
    COALESCE(prep.required_document_count, 0::bigint) AS required_document_count,
    COALESCE(prep.required_document_missing_count, 0::bigint) AS required_document_missing_count,
    COALESCE(prep.optional_document_incomplete_count, 0::bigint) AS optional_document_incomplete_count,
    COALESCE(prep.document_missing_fields, ARRAY[]::text[]) AS document_missing_fields,
    COALESCE(prep.document_draft_packet, '[]'::jsonb) AS document_draft_packet,
    COALESCE(prep.document_draft_ready, false) AS document_draft_ready,
    COALESCE(prep.document_draft_authorizes_submission, false) AS document_draft_authorizes_submission,
    COALESCE(prep.form_required_field_names, ARRAY[]::text[]) AS form_required_field_names,
    COALESCE(prep.form_duplicate_field_rows_suppressed, 0::bigint) AS form_duplicate_field_rows_suppressed,
    false AS full_form_verified,
    false AS authorized_to_submit
   FROM newest e
     JOIN sjm_ops.radar_mundial_submission_handoff_v1 h ON h.case_key = e.case_key AND h.official_url = e.official_url
     JOIN sjm_ops.cases c ON c.case_key = e.case_key AND c.source_url = e.official_url
     CROSS JOIN LATERAL ( SELECT COALESCE(jsonb_agg(jsonb_build_object('label', "left"(q.item ->> 'label'::text, 400), 'fields', ( SELECT COALESCE(jsonb_agg(jsonb_build_object('name', f.value ->> 'name'::text, 'type', f.value ->> 'type'::text)), '[]'::jsonb) AS "coalesce"
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value))) ORDER BY q.ord) FILTER (WHERE (q.item ->> 'required'::text) = 'true'::text), '[]'::jsonb) AS required_questions,
            COALESCE(bool_or((q.item ->> 'label'::text) ~* '(country|país)'::text AND (EXISTS ( SELECT 1
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value)
                     CROSS JOIN LATERAL jsonb_array_elements(
                        CASE
                            WHEN jsonb_typeof(f.value -> 'values'::text) = 'array'::text THEN f.value -> 'values'::text
                            ELSE '[]'::jsonb
                        END) v(value)
                  WHERE lower(v.value ->> 'label'::text) = 'colombia'::text))), false) AS colombia_selectable,
            COALESCE(bool_or((q.item ->> 'label'::text) ~* 'united states'::text AND (EXISTS ( SELECT 1
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value)
                     CROSS JOIN LATERAL jsonb_array_elements(
                        CASE
                            WHEN jsonb_typeof(f.value -> 'values'::text) = 'array'::text THEN f.value -> 'values'::text
                            ELSE '[]'::jsonb
                        END) v(value)
                  WHERE (v.value ->> 'label'::text) ~* 'not located in the United States'::text))), false) AS non_us_option,
            COALESCE(bool_or((q.item ->> 'label'::text) ~* '(language|idioma)'::text AND (EXISTS ( SELECT 1
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value)
                     CROSS JOIN LATERAL jsonb_array_elements(
                        CASE
                            WHEN jsonb_typeof(f.value -> 'values'::text) = 'array'::text THEN f.value -> 'values'::text
                            ELSE '[]'::jsonb
                        END) v(value)
                  WHERE (v.value ->> 'label'::text) ~* '^(Spanish|Español)( |$|\()'::text))), false) AS spanish_selectable,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* 'linkedin'::text), false) AS linkedin_required,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* '(privacy|consent|agree|terms|privacidad|consentimiento)'::text), false) AS privacy_ack_required,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* '(resume|curriculum|(^|[^a-z])cv([^a-z]|$))'::text), false) AS resume_required,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* '(phone|teléfono)'::text), false) AS phone_required
           FROM jsonb_array_elements(e.public_schema -> 'questions'::text) WITH ORDINALITY q(item, ord)) qs
     CROSS JOIN LATERAL ( SELECT COALESCE(jsonb_agg("left"(q.value ->> 'label'::text, 150)) FILTER (WHERE (q.value ->> 'required'::text) = 'true'::text), '[]'::jsonb) AS required_location_fields
           FROM jsonb_array_elements(
                CASE
                    WHEN jsonb_typeof(e.public_schema -> 'location_questions'::text) = 'array'::text THEN e.public_schema -> 'location_questions'::text
                    ELSE '[]'::jsonb
                END) q(value)) loc
     LEFT JOIN LATERAL ( SELECT x.location_signal,
            x.work_language_signal,
            x.fee_signal,
            x.special_consent_signal
           FROM sjm_ops.radar_mundial_eligibility_triage_v1 x
          WHERE x.case_key = e.case_key
          ORDER BY x.recorded_at DESC, x.rule_version DESC
         LIMIT 1) t ON true
     LEFT JOIN sjm_ops.application_preparation_handoff_v1 prep ON prep.case_key = e.case_key AND prep.official_url = e.official_url
  WHERE c.project_key = 'commercial'::text AND c.lane = 'radar'::text AND (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND NOT h.duplicate_or_inflight AND NOT (EXISTS ( SELECT 1
           FROM sjm_ops.mando18_permisos m
          WHERE split_part(m.enlace, '#'::text, 1) = e.official_url AND (m.decision = ANY (ARRAY['rechazar'::text, 'posponer'::text])))) AND (sjm_ops.radar_mundial_validity_gate_v1(c.case_key) = ANY (ARRAY['DATE_REVIEW_ONLY'::text, 'NO_DEADLINE_EXTRACTED'::text]))
    AND EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g
                WHERE g.case_key=c.case_key AND g.source_url=c.source_url
                  AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY');

CREATE OR REPLACE VIEW sjm_ops.radar_mundial_eligibility_dispatch_v1
WITH (security_invoker=true) AS
SELECT p.case_key,
    p.official_url,
    p.role_label,
    c.status AS case_status,
    p.stage,
        CASE
            WHEN (EXISTS ( SELECT 1
               FROM sjm_ops.official_application_receipts_v1 r
              WHERE r.case_key = p.case_key OR r.application_url = p.official_url)) OR (EXISTS ( SELECT 1
               FROM sjm_ops.application_submission_claims_v1 r
              WHERE r.case_key = p.case_key OR r.application_url = p.official_url)) THEN 'RECEIPT_OR_CLAIM_REVIEW_NO_RESEND'::text
            WHEN (EXISTS ( SELECT 1
               FROM sjm_ops.mando18_permisos m
              WHERE (split_part(m.enlace, '#'::text, 1) = ANY (ARRAY[p.official_url, c.source_url])) AND (m.decision = ANY (ARRAY['rechazar'::text, 'posponer'::text])))) THEN 'OWNER_HOLD'::text
            WHEN p.official_url IS DISTINCT FROM c.source_url THEN 'VERIFY_EXACT_URL_NO_RESEND'::text
            WHEN c.status = 'query_sent'::text THEN 'MONITOR_PREVIOUS_INQUIRY_NO_RESEND'::text
            WHEN c.status = 'response'::text THEN 'REVIEW_EXISTING_RESPONSE'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND c.due_at < now() THEN 'RECHECK_EXPIRED_DEADLINE'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND (sjm_ops.radar_mundial_validity_gate_v1(c.case_key) <> ALL (ARRAY['DATE_REVIEW_ONLY'::text, 'NO_DEADLINE_EXTRACTED'::text])) THEN 'RECHECK_OFFICIAL_DATES_AND_RULES'::text
WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND NOT EXISTS (SELECT 1 FROM sjm_ops.public_job_site_allowlist a WHERE a.url=c.source_url AND a.enabled) THEN 'OFFICIAL_SOURCE_NOT_ALLOWLISTED'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND NOT EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=c.case_key AND e.official_url=c.source_url AND e.last_observed BETWEEN now()-interval '48 hours' AND now()) THEN 'VERIFY_OFFICIAL_SOURCE'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=c.case_key AND e.official_url=c.source_url AND e.last_observed BETWEEN now()-interval '48 hours' AND now())
              AND NOT EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g WHERE g.case_key=c.case_key AND g.source_url=c.source_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY') THEN 'VERIFY_PUBLIC_FORM_REQUIREMENTS'::text
                        WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND k.case_key IS NOT NULL THEN 'REVIEW_COLLECTED_REQUIREMENTS'::text
            WHEN c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text]) THEN 'VERIFY_REMAINING_ELIGIBILITY'::text
            ELSE 'REVIEW_EXISTING_STATUS_NO_RESEND'::text
        END AS dispatch,
    k.required_count,
    k.observed_at AS requirements_observed_at,
    p.required_action,
    c.next_action,
    false AS authorizes_submission
   FROM sjm_ops.application_pipeline p
     JOIN sjm_ops.cases c ON c.case_key = p.case_key
     LEFT JOIN sjm_ops.radar_mundial_preparation_packet_v1 k ON k.case_key = p.case_key AND k.official_url = p.official_url AND k.official_url = c.source_url
  WHERE p.stage = 'needs_eligibility'::text AND c.case_key ~ '^radar([1-9]|1[0-8]):'::text;

CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_sync_preparation_action_v1()
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
DECLARE n int; f int; w int; x int;
BEGIN
 IF NOT pg_try_advisory_xact_lock(9063601941) THEN RETURN jsonb_build_object('status','busy'); END IF;
 IF coalesce((SELECT pausa FROM sjm_ops.mando18_modo ORDER BY id DESC LIMIT 1),false) THEN RETURN jsonb_build_object('status','paused'); END IF;
 WITH target AS MATERIALIZED (
 SELECT p.case_key,p.official_url,format(E'\nRADAR_API[%s]: %s preguntas obligatorias y %s campos obligatorios de ubicación; Colombia en selector=%s, español en selector=%s (no prueban elegibilidad). LinkedIn=%s, teléfono=%s, CV=%s, privacidad=%s. Consultar radar_mundial_preparation_packet_v1; verificar requisitos efectivos y conservar autorización separada. NO ENVIAR.',k.evidence_digest,k.required_count,jsonb_array_length(k.required_location_fields),k.colombia_selectable,k.spanish_selectable,k.linkedin_required,k.phone_required,k.resume_required,k.privacy_ack_required) AS note
 FROM sjm_ops.application_pipeline p JOIN sjm_ops.radar_mundial_preparation_packet_v1 k ON k.case_key=p.case_key AND k.official_url=p.official_url
 JOIN sjm_ops.radar_mundial_eligibility_dispatch_v1 d ON d.case_key=p.case_key AND d.official_url=p.official_url AND d.dispatch='REVIEW_COLLECTED_REQUIREMENTS'
 WHERE p.stage='needs_eligibility' AND strpos(coalesce(p.required_action,''),'RADAR_API['||k.evidence_digest||']')=0
 ORDER BY p.case_key LIMIT 10 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p SET required_action=regexp_replace(coalesce(p.required_action,''), E'\nRADAR_API(\\[[^\\n]*|_VENCIDO:[^\\n]*)','', 'g')||t.note,updated_at=clock_timestamp()
 FROM target t WHERE p.case_key=t.case_key AND p.official_url=t.official_url AND p.stage='needs_eligibility';
 GET DIAGNOSTICS n=ROW_COUNT;
 WITH latest AS MATERIALIZED (
 SELECT DISTINCT ON(p.case_key) p.case_key,p.official_url,t.content_digest,t.rule_version,t.location_signal,t.work_language_signal,t.fee_signal,t.special_consent_signal,t.profile_signal
 FROM sjm_ops.application_pipeline p
 JOIN sjm_ops.cases c ON c.case_key=p.case_key AND c.source_url=p.official_url
 JOIN sjm_ops.radar_mundial_official_listing_evidence_v1 e ON e.case_key=p.case_key
 JOIN sjm_ops.radar_mundial_source_preflight_v1 g ON g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY'
 JOIN sjm_ops.radar_mundial_eligibility_triage_v1 t ON t.case_key=e.case_key AND t.content_digest=e.content_digest
 WHERE p.stage IN ('needs_eligibility','needs_adapter','identified')
 AND c.project_key='commercial' AND c.lane='radar' AND c.case_key ~ '^radar([1-9]|1[0-8]):'
 AND c.status IN ('identified','eligibility_review','draft') AND (c.due_at IS NULL OR c.due_at>=now())
 AND e.last_observed BETWEEN now()-interval '48 hours' AND now()
 AND (e.official_url=c.source_url OR (
   e.official_url ~ '^https://job-boards[.]eu[.]greenhouse[.]io/agency/jobs/[0-9]+$'
   AND c.source_url ~ '^https://job-boards[.]greenhouse[.]io/agency/jobs/[0-9]+$'
   AND replace(e.official_url,'https://job-boards.eu.greenhouse.io/','https://job-boards.greenhouse.io/')=c.source_url
 ))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.mando18_permisos m WHERE split_part(m.enlace,'#',1) IN (e.official_url,c.source_url) AND m.decision IN ('rechazar','posponer'))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.official_application_receipts_v1 r WHERE r.case_key=c.case_key OR r.application_url IN (c.source_url,e.official_url))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.application_submission_claims_v1 r WHERE r.case_key=c.case_key OR r.application_url IN (c.source_url,e.official_url))
 ORDER BY p.case_key,e.last_observed DESC,t.rule_version DESC,t.content_digest
 ), ready AS MATERIALIZED (
 SELECT q.case_key,q.official_url,format(E'\nRADAR_FILTRO[%s:v%s]: %s %s %s %s %s No confirma elegibilidad ni autoriza enviar.',
 q.content_digest,q.rule_version,
 CASE WHEN q.location_signal='country_restriction_mentioned' THEN 'Restricción geográfica mencionada; verificar incompatibilidad con Colombia.' WHEN q.location_signal='other_or_unspecified' THEN 'Confirmar admisión desde Colombia; “remoto” no basta.' ELSE 'Verificar país permitido en requisitos oficiales.' END,
 CASE WHEN q.work_language_signal='english_requirement_mentioned' THEN 'La oferta menciona inglés; verificar nivel obligatorio.' WHEN q.work_language_signal='spanish_role_mentioned_work_language_unconfirmed' THEN 'El cargo menciona español; confirmar idioma real de trabajo.' ELSE 'El idioma de trabajo no está confirmado.' END,
 CASE WHEN q.fee_signal='fee_mentioned_review_required' THEN 'Se menciona un cobro: comprobarlo; no pagar.' ELSE 'Costo de postulación no confirmado.' END,
 CASE WHEN q.profile_signal='profile_requirement_mentioned' THEN 'Requisitos de formación, experiencia o perfil mencionados: contrastar con el perfil real.' ELSE 'Perfil y requisitos profesionales sin confirmar; pasar a revisión.' END,
 CASE WHEN q.special_consent_signal='special_consent_mentioned' THEN 'Consentimiento especial detectado; revisar por separado, sin aceptarlo.' ELSE 'Revisar condiciones antes de enviar.' END) note
 FROM latest q JOIN sjm_ops.application_pipeline p ON p.case_key=q.case_key AND p.official_url=q.official_url
 WHERE strpos(coalesce(p.required_action,''),'RADAR_FILTRO['||q.content_digest||':v'||q.rule_version||']')=0
 ORDER BY p.updated_at,p.case_key LIMIT 12 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p
 SET required_action=regexp_replace(coalesce(p.required_action,''), E'\nRADAR_FILTRO(\\[[^\\n]*|_VENCIDO:[^\\n]*)','', 'g')||r.note,updated_at=clock_timestamp()
 FROM ready r WHERE p.case_key=r.case_key AND p.official_url=r.official_url AND p.stage IN ('needs_eligibility','needs_adapter','identified');
 GET DIAGNOSTICS f=ROW_COUNT;
 WITH latest_browser AS MATERIALIZED (
 SELECT DISTINCT ON(p.case_key) p.case_key,p.official_url,r.field_count,coalesce(k.phone_required,r.phone_required) phone_required,coalesce(k.resume_required,r.cv_required) cv_required,coalesce(k.privacy_ack_required,r.legal_review_required) legal_review_required,k.linkedin_required,k.case_key IS NOT NULL api_crosschecked
 FROM sjm_ops.application_pipeline p
 JOIN sjm_ops.cases c ON c.case_key=p.case_key AND c.source_url=p.official_url
 JOIN sjm_ops.radar_mundial_public_requirements_v1 r ON r.case_key=p.case_key AND r.official_url=p.official_url
 JOIN sjm_ops.radar_mundial_source_preflight_v1 g ON g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY'
 JOIN sjm_ops.public_job_site_allowlist a ON a.url=p.official_url AND a.enabled
 LEFT JOIN sjm_ops.radar_mundial_preparation_packet_v1 k ON k.case_key=p.case_key AND k.official_url=p.official_url
 WHERE p.stage IN ('needs_eligibility','needs_adapter','identified')
 AND c.project_key='commercial' AND c.lane='radar' AND c.case_key ~ '^radar([1-9]|1[0-8]):'
 AND c.status IN ('identified','eligibility_review','draft') AND (c.due_at IS NULL OR c.due_at>=now())
 AND r.observed_at<=now() AND r.valid_through>now()
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.mando18_permisos m WHERE split_part(m.enlace,'#',1)=c.source_url AND m.decision IN ('rechazar','posponer'))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.official_application_receipts_v1 x WHERE x.case_key=c.case_key OR x.application_url=c.source_url)
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.application_submission_claims_v1 x WHERE x.case_key=c.case_key OR x.application_url=c.source_url)
 ORDER BY p.case_key,r.observed_at DESC,r.browser_job_id DESC
 ), keyed_browser AS MATERIALIZED (
 SELECT b.*,md5(jsonb_build_array(b.official_url,b.field_count,b.phone_required,b.cv_required,b.legal_review_required,b.linkedin_required,b.api_crosschecked)::text) mark
 FROM latest_browser b
 ), browser_ready AS MATERIALIZED (
 SELECT b.case_key,b.official_url,format(E'\nRADAR_FORM[%s]: Formulario oficial inspeccionado: %s campos visibles; teléfono obligatorio: %s; CV obligatorio: %s; revisión de consentimiento: %s; LinkedIn obligatorio: %s.%s No confirma compatibilidad ni autoriza envío.',
 b.mark,coalesce(b.field_count::text,'sin dato'),
 CASE b.phone_required WHEN true THEN 'sí' WHEN false THEN 'no observado' ELSE 'sin dato' END,
 CASE b.cv_required WHEN true THEN 'sí' WHEN false THEN 'no observado' ELSE 'sin dato' END,
 CASE b.legal_review_required WHEN true THEN 'sí' WHEN false THEN 'sin aviso detectado' ELSE 'sin dato' END,
 CASE b.linkedin_required WHEN true THEN 'sí' WHEN false THEN 'no observado' ELSE 'sin dato' END,
 CASE WHEN b.api_crosschecked THEN ' Campos obligatorios contrastados con el esquema oficial.' ELSE '' END) note
 FROM keyed_browser b JOIN sjm_ops.application_pipeline p ON p.case_key=b.case_key AND p.official_url=b.official_url
 WHERE strpos(coalesce(p.required_action,''),'RADAR_FORM['||b.mark||']')=0
 ORDER BY p.updated_at,p.case_key LIMIT 12 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p
 SET required_action=regexp_replace(coalesce(p.required_action,''), E'\nRADAR_FORM(\\[[^\\n]*|_VENCIDO:[^\\n]*)','', 'g')||b.note,updated_at=clock_timestamp()
 FROM browser_ready b WHERE p.case_key=b.case_key AND p.official_url=b.official_url AND p.stage IN ('needs_eligibility','needs_adapter','identified');
 GET DIAGNOSTICS w=ROW_COUNT;
 WITH candidates AS MATERIALIZED (
 SELECT p.case_key,p.official_url,
   strpos(coalesce(p.required_action,''),'RADAR_API[')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_preparation_packet_v1 v WHERE v.case_key=p.case_key AND v.official_url=p.official_url) expire_api,
   strpos(coalesce(p.required_action,''),'RADAR_FORM[')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g WHERE g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY') expire_form,
   strpos(coalesce(p.required_action,''),'RADAR_FILTRO[')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g WHERE g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY') expire_filter
 FROM sjm_ops.application_pipeline p JOIN sjm_ops.cases c ON c.case_key=p.case_key AND c.source_url=p.official_url
 WHERE p.stage IN ('needs_eligibility','needs_adapter','identified') AND c.project_key='commercial' AND c.lane='radar'
 AND c.status IN ('identified','eligibility_review','draft') AND c.case_key ~ '^radar([1-9]|1[0-8]):'
 AND coalesce(p.required_action,'') ~ E'\nRADAR_(API|FORM|FILTRO)\\['
 ), picked AS MATERIALIZED (
 SELECT c.* FROM candidates c JOIN sjm_ops.application_pipeline p ON p.case_key=c.case_key AND p.official_url=c.official_url
 WHERE c.expire_api OR c.expire_form OR c.expire_filter
 ORDER BY p.updated_at,p.case_key LIMIT 24 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p SET required_action=(
   SELECT string_agg(CASE
    WHEN q.expire_api AND line LIKE 'RADAR_API[%' THEN 'RADAR_API_VENCIDO: La evidencia del esquema oficial ya no está vigente. Volver a verificar los campos.'
    WHEN q.expire_form AND line LIKE 'RADAR_FORM[%' THEN 'RADAR_FORM_VENCIDO: No usar como actuales los campos observados. Reinspeccionar el formulario exacto.'
    WHEN q.expire_filter AND line LIKE 'RADAR_FILTRO[%' THEN 'RADAR_FILTRO_VENCIDO: La ficha requiere una lectura nueva antes de evaluar compatibilidad.'
    ELSE line END,E'\n' ORDER BY idx)
   FROM unnest(string_to_array(p.required_action,E'\n')) WITH ORDINALITY x(line,idx)
 ),updated_at=clock_timestamp()
 FROM picked q WHERE p.case_key=q.case_key AND p.official_url=q.official_url
 AND p.stage IN ('needs_eligibility','needs_adapter','identified');
 GET DIAGNOSTICS x=ROW_COUNT;
 RETURN jsonb_build_object('status','ok','updated_actions',n,'triage_handoffs',f,'portal_handoffs',w,'stale_evidence_marked',x,'external_submissions',0,'stage_changes',0);
END $function$;
        AND b.source_url ~ '^https://job-boards([.]eu)?[.]greenhouse[.]io/[A-Za-z0-9_-]+/jobs/[0-9]+
        AND jsonb_typeof(a.public_schema)='object'
        AND jsonb_typeof(a.public_schema->'questions')='array'
        AND a.question_count > 0
        AND a.question_count = jsonb_array_length(a.public_schema->'questions')
        AND a.required_count IS NOT NULL
        AND a.required_count = (
          SELECT count(*) FROM jsonb_array_elements(a.public_schema->'questions') q(item)
          WHERE q.item->>'required'='true'
        )
        AND NOT EXISTS (
          SELECT 1 FROM jsonb_array_elements(a.public_schema->'questions') q(item)
          WHERE q.item->'fields' IS NOT NULL
            AND jsonb_typeof(q.item->'fields')<>'array'
        )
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
FROM signals;

CREATE OR REPLACE VIEW sjm_ops.radar_mundial_preparation_packet_v1
WITH (security_invoker=true) AS
WITH newest AS (
         SELECT DISTINCT ON (radar_mundial_api_form_evidence_v1.case_key, radar_mundial_api_form_evidence_v1.official_url) radar_mundial_api_form_evidence_v1.request_id,
            radar_mundial_api_form_evidence_v1.case_key,
            radar_mundial_api_form_evidence_v1.official_url,
            radar_mundial_api_form_evidence_v1.api_url,
            radar_mundial_api_form_evidence_v1.job_id,
            radar_mundial_api_form_evidence_v1.requested_at,
            radar_mundial_api_form_evidence_v1.observed_at,
            radar_mundial_api_form_evidence_v1.http_status,
            radar_mundial_api_form_evidence_v1.state,
            radar_mundial_api_form_evidence_v1.returned_url,
            radar_mundial_api_form_evidence_v1.question_count,
            radar_mundial_api_form_evidence_v1.required_count,
            radar_mundial_api_form_evidence_v1.evidence_digest,
            radar_mundial_api_form_evidence_v1.public_schema
           FROM sjm_ops.radar_mundial_api_form_evidence_v1
          WHERE radar_mundial_api_form_evidence_v1.state = 'captured'::text AND radar_mundial_api_form_evidence_v1.http_status = 200 AND radar_mundial_api_form_evidence_v1.observed_at >= (now() - '24:00:00'::interval) AND radar_mundial_api_form_evidence_v1.observed_at <= now()
          ORDER BY radar_mundial_api_form_evidence_v1.case_key, radar_mundial_api_form_evidence_v1.official_url, radar_mundial_api_form_evidence_v1.observed_at DESC, radar_mundial_api_form_evidence_v1.request_id DESC
        )
 SELECT e.case_key,
    e.official_url,
    e.observed_at,
    e.evidence_digest,
    e.required_count,
    e.public_schema ->> 'declared_location'::text AS declared_location,
    e.public_schema ->> 'language_of_listing'::text AS listing_language,
    qs.required_questions,
    qs.colombia_selectable,
    qs.non_us_option,
    qs.spanish_selectable,
    qs.linkedin_required,
    qs.privacy_ack_required,
    qs.resume_required,
    qs.phone_required,
    loc.required_location_fields,
    t.location_signal,
    t.work_language_signal,
    t.fee_signal,
    t.special_consent_signal,
    h.next_step AS executor_next_step,
    'country/language dropdowns are not eligibility evidence; listing language is not work language; no consent or personal data prepared'::text AS limitations,
    false AS authorizes_submission,
    COALESCE(prep.next_preparation_action, 'no_matching_application_preparation'::text) AS application_preparation_action,
    COALESCE(prep.document_draft_status, 'no_document_draft_packet'::text) AS document_draft_status,
    COALESCE(prep.document_draft_count, 0::bigint) AS document_draft_count,
    COALESCE(prep.required_document_count, 0::bigint) AS required_document_count,
    COALESCE(prep.required_document_missing_count, 0::bigint) AS required_document_missing_count,
    COALESCE(prep.optional_document_incomplete_count, 0::bigint) AS optional_document_incomplete_count,
    COALESCE(prep.document_missing_fields, ARRAY[]::text[]) AS document_missing_fields,
    COALESCE(prep.document_draft_packet, '[]'::jsonb) AS document_draft_packet,
    COALESCE(prep.document_draft_ready, false) AS document_draft_ready,
    COALESCE(prep.document_draft_authorizes_submission, false) AS document_draft_authorizes_submission,
    COALESCE(prep.form_required_field_names, ARRAY[]::text[]) AS form_required_field_names,
    COALESCE(prep.form_duplicate_field_rows_suppressed, 0::bigint) AS form_duplicate_field_rows_suppressed,
    false AS full_form_verified,
    false AS authorized_to_submit
   FROM newest e
     JOIN sjm_ops.radar_mundial_submission_handoff_v1 h ON h.case_key = e.case_key AND h.official_url = e.official_url
     JOIN sjm_ops.cases c ON c.case_key = e.case_key AND c.source_url = e.official_url
     CROSS JOIN LATERAL ( SELECT COALESCE(jsonb_agg(jsonb_build_object('label', "left"(q.item ->> 'label'::text, 400), 'fields', ( SELECT COALESCE(jsonb_agg(jsonb_build_object('name', f.value ->> 'name'::text, 'type', f.value ->> 'type'::text)), '[]'::jsonb) AS "coalesce"
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value))) ORDER BY q.ord) FILTER (WHERE (q.item ->> 'required'::text) = 'true'::text), '[]'::jsonb) AS required_questions,
            COALESCE(bool_or((q.item ->> 'label'::text) ~* '(country|país)'::text AND (EXISTS ( SELECT 1
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value)
                     CROSS JOIN LATERAL jsonb_array_elements(
                        CASE
                            WHEN jsonb_typeof(f.value -> 'values'::text) = 'array'::text THEN f.value -> 'values'::text
                            ELSE '[]'::jsonb
                        END) v(value)
                  WHERE lower(v.value ->> 'label'::text) = 'colombia'::text))), false) AS colombia_selectable,
            COALESCE(bool_or((q.item ->> 'label'::text) ~* 'united states'::text AND (EXISTS ( SELECT 1
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value)
                     CROSS JOIN LATERAL jsonb_array_elements(
                        CASE
                            WHEN jsonb_typeof(f.value -> 'values'::text) = 'array'::text THEN f.value -> 'values'::text
                            ELSE '[]'::jsonb
                        END) v(value)
                  WHERE (v.value ->> 'label'::text) ~* 'not located in the United States'::text))), false) AS non_us_option,
            COALESCE(bool_or((q.item ->> 'label'::text) ~* '(language|idioma)'::text AND (EXISTS ( SELECT 1
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value)
                     CROSS JOIN LATERAL jsonb_array_elements(
                        CASE
                            WHEN jsonb_typeof(f.value -> 'values'::text) = 'array'::text THEN f.value -> 'values'::text
                            ELSE '[]'::jsonb
                        END) v(value)
                  WHERE (v.value ->> 'label'::text) ~* '^(Spanish|Español)( |$|\()'::text))), false) AS spanish_selectable,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* 'linkedin'::text), false) AS linkedin_required,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* '(privacy|consent|agree|terms|privacidad|consentimiento)'::text), false) AS privacy_ack_required,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* '(resume|curriculum|(^|[^a-z])cv([^a-z]|$))'::text), false) AS resume_required,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* '(phone|teléfono)'::text), false) AS phone_required
           FROM jsonb_array_elements(e.public_schema -> 'questions'::text) WITH ORDINALITY q(item, ord)) qs
     CROSS JOIN LATERAL ( SELECT COALESCE(jsonb_agg("left"(q.value ->> 'label'::text, 150)) FILTER (WHERE (q.value ->> 'required'::text) = 'true'::text), '[]'::jsonb) AS required_location_fields
           FROM jsonb_array_elements(
                CASE
                    WHEN jsonb_typeof(e.public_schema -> 'location_questions'::text) = 'array'::text THEN e.public_schema -> 'location_questions'::text
                    ELSE '[]'::jsonb
                END) q(value)) loc
     LEFT JOIN LATERAL ( SELECT x.location_signal,
            x.work_language_signal,
            x.fee_signal,
            x.special_consent_signal
           FROM sjm_ops.radar_mundial_eligibility_triage_v1 x
          WHERE x.case_key = e.case_key
          ORDER BY x.recorded_at DESC, x.rule_version DESC
         LIMIT 1) t ON true
     LEFT JOIN sjm_ops.application_preparation_handoff_v1 prep ON prep.case_key = e.case_key AND prep.official_url = e.official_url
  WHERE c.project_key = 'commercial'::text AND c.lane = 'radar'::text AND (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND NOT h.duplicate_or_inflight AND NOT (EXISTS ( SELECT 1
           FROM sjm_ops.mando18_permisos m
          WHERE split_part(m.enlace, '#'::text, 1) = e.official_url AND (m.decision = ANY (ARRAY['rechazar'::text, 'posponer'::text])))) AND (sjm_ops.radar_mundial_validity_gate_v1(c.case_key) = ANY (ARRAY['DATE_REVIEW_ONLY'::text, 'NO_DEADLINE_EXTRACTED'::text]))
    AND EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g
                WHERE g.case_key=c.case_key AND g.source_url=c.source_url
                  AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY');

CREATE OR REPLACE VIEW sjm_ops.radar_mundial_eligibility_dispatch_v1
WITH (security_invoker=true) AS
SELECT p.case_key,
    p.official_url,
    p.role_label,
    c.status AS case_status,
    p.stage,
        CASE
            WHEN (EXISTS ( SELECT 1
               FROM sjm_ops.official_application_receipts_v1 r
              WHERE r.case_key = p.case_key OR r.application_url = p.official_url)) OR (EXISTS ( SELECT 1
               FROM sjm_ops.application_submission_claims_v1 r
              WHERE r.case_key = p.case_key OR r.application_url = p.official_url)) THEN 'RECEIPT_OR_CLAIM_REVIEW_NO_RESEND'::text
            WHEN (EXISTS ( SELECT 1
               FROM sjm_ops.mando18_permisos m
              WHERE (split_part(m.enlace, '#'::text, 1) = ANY (ARRAY[p.official_url, c.source_url])) AND (m.decision = ANY (ARRAY['rechazar'::text, 'posponer'::text])))) THEN 'OWNER_HOLD'::text
            WHEN p.official_url IS DISTINCT FROM c.source_url THEN 'VERIFY_EXACT_URL_NO_RESEND'::text
            WHEN c.status = 'query_sent'::text THEN 'MONITOR_PREVIOUS_INQUIRY_NO_RESEND'::text
            WHEN c.status = 'response'::text THEN 'REVIEW_EXISTING_RESPONSE'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND c.due_at < now() THEN 'RECHECK_EXPIRED_DEADLINE'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND (sjm_ops.radar_mundial_validity_gate_v1(c.case_key) <> ALL (ARRAY['DATE_REVIEW_ONLY'::text, 'NO_DEADLINE_EXTRACTED'::text])) THEN 'RECHECK_OFFICIAL_DATES_AND_RULES'::text
WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND NOT EXISTS (SELECT 1 FROM sjm_ops.public_job_site_allowlist a WHERE a.url=c.source_url AND a.enabled) THEN 'OFFICIAL_SOURCE_NOT_ALLOWLISTED'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND NOT EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=c.case_key AND e.official_url=c.source_url AND e.last_observed BETWEEN now()-interval '48 hours' AND now()) THEN 'VERIFY_OFFICIAL_SOURCE'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=c.case_key AND e.official_url=c.source_url AND e.last_observed BETWEEN now()-interval '48 hours' AND now())
              AND NOT EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g WHERE g.case_key=c.case_key AND g.source_url=c.source_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY') THEN 'VERIFY_PUBLIC_FORM_REQUIREMENTS'::text
                        WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND k.case_key IS NOT NULL THEN 'REVIEW_COLLECTED_REQUIREMENTS'::text
            WHEN c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text]) THEN 'VERIFY_REMAINING_ELIGIBILITY'::text
            ELSE 'REVIEW_EXISTING_STATUS_NO_RESEND'::text
        END AS dispatch,
    k.required_count,
    k.observed_at AS requirements_observed_at,
    p.required_action,
    c.next_action,
    false AS authorizes_submission
   FROM sjm_ops.application_pipeline p
     JOIN sjm_ops.cases c ON c.case_key = p.case_key
     LEFT JOIN sjm_ops.radar_mundial_preparation_packet_v1 k ON k.case_key = p.case_key AND k.official_url = p.official_url AND k.official_url = c.source_url
  WHERE p.stage = 'needs_eligibility'::text AND c.case_key ~ '^radar([1-9]|1[0-8]):'::text;

CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_sync_preparation_action_v1()
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
DECLARE n int; f int; w int; x int;
BEGIN
 IF NOT pg_try_advisory_xact_lock(9063601941) THEN RETURN jsonb_build_object('status','busy'); END IF;
 IF coalesce((SELECT pausa FROM sjm_ops.mando18_modo ORDER BY id DESC LIMIT 1),false) THEN RETURN jsonb_build_object('status','paused'); END IF;
 WITH target AS MATERIALIZED (
 SELECT p.case_key,p.official_url,format(E'\nRADAR_API[%s]: %s preguntas obligatorias y %s campos obligatorios de ubicación; Colombia en selector=%s, español en selector=%s (no prueban elegibilidad). LinkedIn=%s, teléfono=%s, CV=%s, privacidad=%s. Consultar radar_mundial_preparation_packet_v1; verificar requisitos efectivos y conservar autorización separada. NO ENVIAR.',k.evidence_digest,k.required_count,jsonb_array_length(k.required_location_fields),k.colombia_selectable,k.spanish_selectable,k.linkedin_required,k.phone_required,k.resume_required,k.privacy_ack_required) AS note
 FROM sjm_ops.application_pipeline p JOIN sjm_ops.radar_mundial_preparation_packet_v1 k ON k.case_key=p.case_key AND k.official_url=p.official_url
 JOIN sjm_ops.radar_mundial_eligibility_dispatch_v1 d ON d.case_key=p.case_key AND d.official_url=p.official_url AND d.dispatch='REVIEW_COLLECTED_REQUIREMENTS'
 WHERE p.stage='needs_eligibility' AND strpos(coalesce(p.required_action,''),'RADAR_API['||k.evidence_digest||']')=0
 ORDER BY p.case_key LIMIT 10 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p SET required_action=regexp_replace(coalesce(p.required_action,''), E'\nRADAR_API(\\[[^\\n]*|_VENCIDO:[^\\n]*)','', 'g')||t.note,updated_at=clock_timestamp()
 FROM target t WHERE p.case_key=t.case_key AND p.official_url=t.official_url AND p.stage='needs_eligibility';
 GET DIAGNOSTICS n=ROW_COUNT;
 WITH latest AS MATERIALIZED (
 SELECT DISTINCT ON(p.case_key) p.case_key,p.official_url,t.content_digest,t.rule_version,t.location_signal,t.work_language_signal,t.fee_signal,t.special_consent_signal,t.profile_signal
 FROM sjm_ops.application_pipeline p
 JOIN sjm_ops.cases c ON c.case_key=p.case_key AND c.source_url=p.official_url
 JOIN sjm_ops.radar_mundial_official_listing_evidence_v1 e ON e.case_key=p.case_key
 JOIN sjm_ops.radar_mundial_source_preflight_v1 g ON g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY'
 JOIN sjm_ops.radar_mundial_eligibility_triage_v1 t ON t.case_key=e.case_key AND t.content_digest=e.content_digest
 WHERE p.stage IN ('needs_eligibility','needs_adapter','identified')
 AND c.project_key='commercial' AND c.lane='radar' AND c.case_key ~ '^radar([1-9]|1[0-8]):'
 AND c.status IN ('identified','eligibility_review','draft') AND (c.due_at IS NULL OR c.due_at>=now())
 AND e.last_observed BETWEEN now()-interval '48 hours' AND now()
 AND (e.official_url=c.source_url OR (
   e.official_url ~ '^https://job-boards[.]eu[.]greenhouse[.]io/agency/jobs/[0-9]+$'
   AND c.source_url ~ '^https://job-boards[.]greenhouse[.]io/agency/jobs/[0-9]+$'
   AND replace(e.official_url,'https://job-boards.eu.greenhouse.io/','https://job-boards.greenhouse.io/')=c.source_url
 ))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.mando18_permisos m WHERE split_part(m.enlace,'#',1) IN (e.official_url,c.source_url) AND m.decision IN ('rechazar','posponer'))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.official_application_receipts_v1 r WHERE r.case_key=c.case_key OR r.application_url IN (c.source_url,e.official_url))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.application_submission_claims_v1 r WHERE r.case_key=c.case_key OR r.application_url IN (c.source_url,e.official_url))
 ORDER BY p.case_key,e.last_observed DESC,t.rule_version DESC,t.content_digest
 ), ready AS MATERIALIZED (
 SELECT q.case_key,q.official_url,format(E'\nRADAR_FILTRO[%s:v%s]: %s %s %s %s %s No confirma elegibilidad ni autoriza enviar.',
 q.content_digest,q.rule_version,
 CASE WHEN q.location_signal='country_restriction_mentioned' THEN 'Restricción geográfica mencionada; verificar incompatibilidad con Colombia.' WHEN q.location_signal='other_or_unspecified' THEN 'Confirmar admisión desde Colombia; “remoto” no basta.' ELSE 'Verificar país permitido en requisitos oficiales.' END,
 CASE WHEN q.work_language_signal='english_requirement_mentioned' THEN 'La oferta menciona inglés; verificar nivel obligatorio.' WHEN q.work_language_signal='spanish_role_mentioned_work_language_unconfirmed' THEN 'El cargo menciona español; confirmar idioma real de trabajo.' ELSE 'El idioma de trabajo no está confirmado.' END,
 CASE WHEN q.fee_signal='fee_mentioned_review_required' THEN 'Se menciona un cobro: comprobarlo; no pagar.' ELSE 'Costo de postulación no confirmado.' END,
 CASE WHEN q.profile_signal='profile_requirement_mentioned' THEN 'Requisitos de formación, experiencia o perfil mencionados: contrastar con el perfil real.' ELSE 'Perfil y requisitos profesionales sin confirmar; pasar a revisión.' END,
 CASE WHEN q.special_consent_signal='special_consent_mentioned' THEN 'Consentimiento especial detectado; revisar por separado, sin aceptarlo.' ELSE 'Revisar condiciones antes de enviar.' END) note
 FROM latest q JOIN sjm_ops.application_pipeline p ON p.case_key=q.case_key AND p.official_url=q.official_url
 WHERE strpos(coalesce(p.required_action,''),'RADAR_FILTRO['||q.content_digest||':v'||q.rule_version||']')=0
 ORDER BY p.updated_at,p.case_key LIMIT 12 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p
 SET required_action=regexp_replace(coalesce(p.required_action,''), E'\nRADAR_FILTRO(\\[[^\\n]*|_VENCIDO:[^\\n]*)','', 'g')||r.note,updated_at=clock_timestamp()
 FROM ready r WHERE p.case_key=r.case_key AND p.official_url=r.official_url AND p.stage IN ('needs_eligibility','needs_adapter','identified');
 GET DIAGNOSTICS f=ROW_COUNT;
 WITH latest_browser AS MATERIALIZED (
 SELECT DISTINCT ON(p.case_key) p.case_key,p.official_url,r.field_count,coalesce(k.phone_required,r.phone_required) phone_required,coalesce(k.resume_required,r.cv_required) cv_required,coalesce(k.privacy_ack_required,r.legal_review_required) legal_review_required,k.linkedin_required,k.case_key IS NOT NULL api_crosschecked
 FROM sjm_ops.application_pipeline p
 JOIN sjm_ops.cases c ON c.case_key=p.case_key AND c.source_url=p.official_url
 JOIN sjm_ops.radar_mundial_public_requirements_v1 r ON r.case_key=p.case_key AND r.official_url=p.official_url
 JOIN sjm_ops.radar_mundial_source_preflight_v1 g ON g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY'
 JOIN sjm_ops.public_job_site_allowlist a ON a.url=p.official_url AND a.enabled
 LEFT JOIN sjm_ops.radar_mundial_preparation_packet_v1 k ON k.case_key=p.case_key AND k.official_url=p.official_url
 WHERE p.stage IN ('needs_eligibility','needs_adapter','identified')
 AND c.project_key='commercial' AND c.lane='radar' AND c.case_key ~ '^radar([1-9]|1[0-8]):'
 AND c.status IN ('identified','eligibility_review','draft') AND (c.due_at IS NULL OR c.due_at>=now())
 AND r.observed_at<=now() AND r.valid_through>now()
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.mando18_permisos m WHERE split_part(m.enlace,'#',1)=c.source_url AND m.decision IN ('rechazar','posponer'))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.official_application_receipts_v1 x WHERE x.case_key=c.case_key OR x.application_url=c.source_url)
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.application_submission_claims_v1 x WHERE x.case_key=c.case_key OR x.application_url=c.source_url)
 ORDER BY p.case_key,r.observed_at DESC,r.browser_job_id DESC
 ), keyed_browser AS MATERIALIZED (
 SELECT b.*,md5(jsonb_build_array(b.official_url,b.field_count,b.phone_required,b.cv_required,b.legal_review_required,b.linkedin_required,b.api_crosschecked)::text) mark
 FROM latest_browser b
 ), browser_ready AS MATERIALIZED (
 SELECT b.case_key,b.official_url,format(E'\nRADAR_FORM[%s]: Formulario oficial inspeccionado: %s campos visibles; teléfono obligatorio: %s; CV obligatorio: %s; revisión de consentimiento: %s; LinkedIn obligatorio: %s.%s No confirma compatibilidad ni autoriza envío.',
 b.mark,coalesce(b.field_count::text,'sin dato'),
 CASE b.phone_required WHEN true THEN 'sí' WHEN false THEN 'no observado' ELSE 'sin dato' END,
 CASE b.cv_required WHEN true THEN 'sí' WHEN false THEN 'no observado' ELSE 'sin dato' END,
 CASE b.legal_review_required WHEN true THEN 'sí' WHEN false THEN 'sin aviso detectado' ELSE 'sin dato' END,
 CASE b.linkedin_required WHEN true THEN 'sí' WHEN false THEN 'no observado' ELSE 'sin dato' END,
 CASE WHEN b.api_crosschecked THEN ' Campos obligatorios contrastados con el esquema oficial.' ELSE '' END) note
 FROM keyed_browser b JOIN sjm_ops.application_pipeline p ON p.case_key=b.case_key AND p.official_url=b.official_url
 WHERE strpos(coalesce(p.required_action,''),'RADAR_FORM['||b.mark||']')=0
 ORDER BY p.updated_at,p.case_key LIMIT 12 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p
 SET required_action=regexp_replace(coalesce(p.required_action,''), E'\nRADAR_FORM(\\[[^\\n]*|_VENCIDO:[^\\n]*)','', 'g')||b.note,updated_at=clock_timestamp()
 FROM browser_ready b WHERE p.case_key=b.case_key AND p.official_url=b.official_url AND p.stage IN ('needs_eligibility','needs_adapter','identified');
 GET DIAGNOSTICS w=ROW_COUNT;
 WITH candidates AS MATERIALIZED (
 SELECT p.case_key,p.official_url,
   strpos(coalesce(p.required_action,''),'RADAR_API[')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_preparation_packet_v1 v WHERE v.case_key=p.case_key AND v.official_url=p.official_url) expire_api,
   strpos(coalesce(p.required_action,''),'RADAR_FORM[')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g WHERE g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY') expire_form,
   strpos(coalesce(p.required_action,''),'RADAR_FILTRO[')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g WHERE g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY') expire_filter
 FROM sjm_ops.application_pipeline p JOIN sjm_ops.cases c ON c.case_key=p.case_key AND c.source_url=p.official_url
 WHERE p.stage IN ('needs_eligibility','needs_adapter','identified') AND c.project_key='commercial' AND c.lane='radar'
 AND c.status IN ('identified','eligibility_review','draft') AND c.case_key ~ '^radar([1-9]|1[0-8]):'
 AND coalesce(p.required_action,'') ~ E'\nRADAR_(API|FORM|FILTRO)\\['
 ), picked AS MATERIALIZED (
 SELECT c.* FROM candidates c JOIN sjm_ops.application_pipeline p ON p.case_key=c.case_key AND p.official_url=c.official_url
 WHERE c.expire_api OR c.expire_form OR c.expire_filter
 ORDER BY p.updated_at,p.case_key LIMIT 24 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p SET required_action=(
   SELECT string_agg(CASE
    WHEN q.expire_api AND line LIKE 'RADAR_API[%' THEN 'RADAR_API_VENCIDO: La evidencia del esquema oficial ya no está vigente. Volver a verificar los campos.'
    WHEN q.expire_form AND line LIKE 'RADAR_FORM[%' THEN 'RADAR_FORM_VENCIDO: No usar como actuales los campos observados. Reinspeccionar el formulario exacto.'
    WHEN q.expire_filter AND line LIKE 'RADAR_FILTRO[%' THEN 'RADAR_FILTRO_VENCIDO: La ficha requiere una lectura nueva antes de evaluar compatibilidad.'
    ELSE line END,E'\n' ORDER BY idx)
   FROM unnest(string_to_array(p.required_action,E'\n')) WITH ORDINALITY x(line,idx)
 ),updated_at=clock_timestamp()
 FROM picked q WHERE p.case_key=q.case_key AND p.official_url=q.official_url
 AND p.stage IN ('needs_eligibility','needs_adapter','identified');
 GET DIAGNOSTICS x=ROW_COUNT;
 RETURN jsonb_build_object('status','ok','updated_actions',n,'triage_handoffs',f,'portal_handoffs',w,'stale_evidence_marked',x,'external_submissions',0,'stage_changes',0);
END $function$;
        AND split_part(split_part(a.api_url,'/v1/boards/',2),'/jobs/',1) =
            split_part(split_part(b.source_url,'.io/',2),'/jobs/',1)
        AND a.returned_url ~ '^https://'
        AND (
          a.returned_url = b.source_url
          OR (
            lower(substring(a.returned_url from '^https://([^/:?#]+)')) IN
              ('job-boards.eu.greenhouse.io','job-boards.greenhouse.io')
            AND lower(substring(b.source_url from '^https://([^/:?#]+)')) IN
              ('job-boards.eu.greenhouse.io','job-boards.greenhouse.io')
            AND regexp_replace(a.returned_url,'^https://[^/]+','') =
                regexp_replace(b.source_url,'^https://[^/]+','')
          )
        )
        AND a.job_id = substring(b.source_url from '/jobs/([0-9]+)')
        AND jsonb_typeof(a.public_schema)='object'
        AND jsonb_typeof(a.public_schema->'questions')='array'
        AND a.question_count > 0
        AND a.question_count = jsonb_array_length(a.public_schema->'questions')
        AND a.required_count IS NOT NULL
        AND a.required_count = (
          SELECT count(*) FROM jsonb_array_elements(a.public_schema->'questions') q(item)
          WHERE q.item->>'required'='true'
        )
        AND NOT EXISTS (
          SELECT 1 FROM jsonb_array_elements(a.public_schema->'questions') q(item)
          WHERE q.item->'fields' IS NOT NULL
            AND jsonb_typeof(q.item->'fields')<>'array'
        )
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
FROM signals;

CREATE OR REPLACE VIEW sjm_ops.radar_mundial_preparation_packet_v1
WITH (security_invoker=true) AS
WITH newest AS (
         SELECT DISTINCT ON (radar_mundial_api_form_evidence_v1.case_key, radar_mundial_api_form_evidence_v1.official_url) radar_mundial_api_form_evidence_v1.request_id,
            radar_mundial_api_form_evidence_v1.case_key,
            radar_mundial_api_form_evidence_v1.official_url,
            radar_mundial_api_form_evidence_v1.api_url,
            radar_mundial_api_form_evidence_v1.job_id,
            radar_mundial_api_form_evidence_v1.requested_at,
            radar_mundial_api_form_evidence_v1.observed_at,
            radar_mundial_api_form_evidence_v1.http_status,
            radar_mundial_api_form_evidence_v1.state,
            radar_mundial_api_form_evidence_v1.returned_url,
            radar_mundial_api_form_evidence_v1.question_count,
            radar_mundial_api_form_evidence_v1.required_count,
            radar_mundial_api_form_evidence_v1.evidence_digest,
            radar_mundial_api_form_evidence_v1.public_schema
           FROM sjm_ops.radar_mundial_api_form_evidence_v1
          WHERE radar_mundial_api_form_evidence_v1.state = 'captured'::text AND radar_mundial_api_form_evidence_v1.http_status = 200 AND radar_mundial_api_form_evidence_v1.observed_at >= (now() - '24:00:00'::interval) AND radar_mundial_api_form_evidence_v1.observed_at <= now()
          ORDER BY radar_mundial_api_form_evidence_v1.case_key, radar_mundial_api_form_evidence_v1.official_url, radar_mundial_api_form_evidence_v1.observed_at DESC, radar_mundial_api_form_evidence_v1.request_id DESC
        )
 SELECT e.case_key,
    e.official_url,
    e.observed_at,
    e.evidence_digest,
    e.required_count,
    e.public_schema ->> 'declared_location'::text AS declared_location,
    e.public_schema ->> 'language_of_listing'::text AS listing_language,
    qs.required_questions,
    qs.colombia_selectable,
    qs.non_us_option,
    qs.spanish_selectable,
    qs.linkedin_required,
    qs.privacy_ack_required,
    qs.resume_required,
    qs.phone_required,
    loc.required_location_fields,
    t.location_signal,
    t.work_language_signal,
    t.fee_signal,
    t.special_consent_signal,
    h.next_step AS executor_next_step,
    'country/language dropdowns are not eligibility evidence; listing language is not work language; no consent or personal data prepared'::text AS limitations,
    false AS authorizes_submission,
    COALESCE(prep.next_preparation_action, 'no_matching_application_preparation'::text) AS application_preparation_action,
    COALESCE(prep.document_draft_status, 'no_document_draft_packet'::text) AS document_draft_status,
    COALESCE(prep.document_draft_count, 0::bigint) AS document_draft_count,
    COALESCE(prep.required_document_count, 0::bigint) AS required_document_count,
    COALESCE(prep.required_document_missing_count, 0::bigint) AS required_document_missing_count,
    COALESCE(prep.optional_document_incomplete_count, 0::bigint) AS optional_document_incomplete_count,
    COALESCE(prep.document_missing_fields, ARRAY[]::text[]) AS document_missing_fields,
    COALESCE(prep.document_draft_packet, '[]'::jsonb) AS document_draft_packet,
    COALESCE(prep.document_draft_ready, false) AS document_draft_ready,
    COALESCE(prep.document_draft_authorizes_submission, false) AS document_draft_authorizes_submission,
    COALESCE(prep.form_required_field_names, ARRAY[]::text[]) AS form_required_field_names,
    COALESCE(prep.form_duplicate_field_rows_suppressed, 0::bigint) AS form_duplicate_field_rows_suppressed,
    false AS full_form_verified,
    false AS authorized_to_submit
   FROM newest e
     JOIN sjm_ops.radar_mundial_submission_handoff_v1 h ON h.case_key = e.case_key AND h.official_url = e.official_url
     JOIN sjm_ops.cases c ON c.case_key = e.case_key AND c.source_url = e.official_url
     CROSS JOIN LATERAL ( SELECT COALESCE(jsonb_agg(jsonb_build_object('label', "left"(q.item ->> 'label'::text, 400), 'fields', ( SELECT COALESCE(jsonb_agg(jsonb_build_object('name', f.value ->> 'name'::text, 'type', f.value ->> 'type'::text)), '[]'::jsonb) AS "coalesce"
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value))) ORDER BY q.ord) FILTER (WHERE (q.item ->> 'required'::text) = 'true'::text), '[]'::jsonb) AS required_questions,
            COALESCE(bool_or((q.item ->> 'label'::text) ~* '(country|país)'::text AND (EXISTS ( SELECT 1
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value)
                     CROSS JOIN LATERAL jsonb_array_elements(
                        CASE
                            WHEN jsonb_typeof(f.value -> 'values'::text) = 'array'::text THEN f.value -> 'values'::text
                            ELSE '[]'::jsonb
                        END) v(value)
                  WHERE lower(v.value ->> 'label'::text) = 'colombia'::text))), false) AS colombia_selectable,
            COALESCE(bool_or((q.item ->> 'label'::text) ~* 'united states'::text AND (EXISTS ( SELECT 1
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value)
                     CROSS JOIN LATERAL jsonb_array_elements(
                        CASE
                            WHEN jsonb_typeof(f.value -> 'values'::text) = 'array'::text THEN f.value -> 'values'::text
                            ELSE '[]'::jsonb
                        END) v(value)
                  WHERE (v.value ->> 'label'::text) ~* 'not located in the United States'::text))), false) AS non_us_option,
            COALESCE(bool_or((q.item ->> 'label'::text) ~* '(language|idioma)'::text AND (EXISTS ( SELECT 1
                   FROM jsonb_array_elements(q.item -> 'fields'::text) f(value)
                     CROSS JOIN LATERAL jsonb_array_elements(
                        CASE
                            WHEN jsonb_typeof(f.value -> 'values'::text) = 'array'::text THEN f.value -> 'values'::text
                            ELSE '[]'::jsonb
                        END) v(value)
                  WHERE (v.value ->> 'label'::text) ~* '^(Spanish|Español)( |$|\()'::text))), false) AS spanish_selectable,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* 'linkedin'::text), false) AS linkedin_required,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* '(privacy|consent|agree|terms|privacidad|consentimiento)'::text), false) AS privacy_ack_required,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* '(resume|curriculum|(^|[^a-z])cv([^a-z]|$))'::text), false) AS resume_required,
            COALESCE(bool_or((q.item ->> 'required'::text) = 'true'::text AND (q.item ->> 'label'::text) ~* '(phone|teléfono)'::text), false) AS phone_required
           FROM jsonb_array_elements(e.public_schema -> 'questions'::text) WITH ORDINALITY q(item, ord)) qs
     CROSS JOIN LATERAL ( SELECT COALESCE(jsonb_agg("left"(q.value ->> 'label'::text, 150)) FILTER (WHERE (q.value ->> 'required'::text) = 'true'::text), '[]'::jsonb) AS required_location_fields
           FROM jsonb_array_elements(
                CASE
                    WHEN jsonb_typeof(e.public_schema -> 'location_questions'::text) = 'array'::text THEN e.public_schema -> 'location_questions'::text
                    ELSE '[]'::jsonb
                END) q(value)) loc
     LEFT JOIN LATERAL ( SELECT x.location_signal,
            x.work_language_signal,
            x.fee_signal,
            x.special_consent_signal
           FROM sjm_ops.radar_mundial_eligibility_triage_v1 x
          WHERE x.case_key = e.case_key
          ORDER BY x.recorded_at DESC, x.rule_version DESC
         LIMIT 1) t ON true
     LEFT JOIN sjm_ops.application_preparation_handoff_v1 prep ON prep.case_key = e.case_key AND prep.official_url = e.official_url
  WHERE c.project_key = 'commercial'::text AND c.lane = 'radar'::text AND (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND NOT h.duplicate_or_inflight AND NOT (EXISTS ( SELECT 1
           FROM sjm_ops.mando18_permisos m
          WHERE split_part(m.enlace, '#'::text, 1) = e.official_url AND (m.decision = ANY (ARRAY['rechazar'::text, 'posponer'::text])))) AND (sjm_ops.radar_mundial_validity_gate_v1(c.case_key) = ANY (ARRAY['DATE_REVIEW_ONLY'::text, 'NO_DEADLINE_EXTRACTED'::text]))
    AND EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g
                WHERE g.case_key=c.case_key AND g.source_url=c.source_url
                  AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY');

CREATE OR REPLACE VIEW sjm_ops.radar_mundial_eligibility_dispatch_v1
WITH (security_invoker=true) AS
SELECT p.case_key,
    p.official_url,
    p.role_label,
    c.status AS case_status,
    p.stage,
        CASE
            WHEN (EXISTS ( SELECT 1
               FROM sjm_ops.official_application_receipts_v1 r
              WHERE r.case_key = p.case_key OR r.application_url = p.official_url)) OR (EXISTS ( SELECT 1
               FROM sjm_ops.application_submission_claims_v1 r
              WHERE r.case_key = p.case_key OR r.application_url = p.official_url)) THEN 'RECEIPT_OR_CLAIM_REVIEW_NO_RESEND'::text
            WHEN (EXISTS ( SELECT 1
               FROM sjm_ops.mando18_permisos m
              WHERE (split_part(m.enlace, '#'::text, 1) = ANY (ARRAY[p.official_url, c.source_url])) AND (m.decision = ANY (ARRAY['rechazar'::text, 'posponer'::text])))) THEN 'OWNER_HOLD'::text
            WHEN p.official_url IS DISTINCT FROM c.source_url THEN 'VERIFY_EXACT_URL_NO_RESEND'::text
            WHEN c.status = 'query_sent'::text THEN 'MONITOR_PREVIOUS_INQUIRY_NO_RESEND'::text
            WHEN c.status = 'response'::text THEN 'REVIEW_EXISTING_RESPONSE'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND c.due_at < now() THEN 'RECHECK_EXPIRED_DEADLINE'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND (sjm_ops.radar_mundial_validity_gate_v1(c.case_key) <> ALL (ARRAY['DATE_REVIEW_ONLY'::text, 'NO_DEADLINE_EXTRACTED'::text])) THEN 'RECHECK_OFFICIAL_DATES_AND_RULES'::text
WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND NOT EXISTS (SELECT 1 FROM sjm_ops.public_job_site_allowlist a WHERE a.url=c.source_url AND a.enabled) THEN 'OFFICIAL_SOURCE_NOT_ALLOWLISTED'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND NOT EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=c.case_key AND e.official_url=c.source_url AND e.last_observed BETWEEN now()-interval '48 hours' AND now()) THEN 'VERIFY_OFFICIAL_SOURCE'::text
            WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=c.case_key AND e.official_url=c.source_url AND e.last_observed BETWEEN now()-interval '48 hours' AND now())
              AND NOT EXISTS (SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g WHERE g.case_key=c.case_key AND g.source_url=c.source_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY') THEN 'VERIFY_PUBLIC_FORM_REQUIREMENTS'::text
                        WHEN (c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text])) AND k.case_key IS NOT NULL THEN 'REVIEW_COLLECTED_REQUIREMENTS'::text
            WHEN c.status = ANY (ARRAY['identified'::text, 'eligibility_review'::text, 'draft'::text]) THEN 'VERIFY_REMAINING_ELIGIBILITY'::text
            ELSE 'REVIEW_EXISTING_STATUS_NO_RESEND'::text
        END AS dispatch,
    k.required_count,
    k.observed_at AS requirements_observed_at,
    p.required_action,
    c.next_action,
    false AS authorizes_submission
   FROM sjm_ops.application_pipeline p
     JOIN sjm_ops.cases c ON c.case_key = p.case_key
     LEFT JOIN sjm_ops.radar_mundial_preparation_packet_v1 k ON k.case_key = p.case_key AND k.official_url = p.official_url AND k.official_url = c.source_url
  WHERE p.stage = 'needs_eligibility'::text AND c.case_key ~ '^radar([1-9]|1[0-8]):'::text;

CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_sync_preparation_action_v1()
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
DECLARE n int; f int; w int; x int;
BEGIN
 IF NOT pg_try_advisory_xact_lock(9063601941) THEN RETURN jsonb_build_object('status','busy'); END IF;
 IF coalesce((SELECT pausa FROM sjm_ops.mando18_modo ORDER BY id DESC LIMIT 1),false) THEN RETURN jsonb_build_object('status','paused'); END IF;
 WITH target AS MATERIALIZED (
 SELECT p.case_key,p.official_url,format(E'\nRADAR_API[%s]: %s preguntas obligatorias y %s campos obligatorios de ubicación; Colombia en selector=%s, español en selector=%s (no prueban elegibilidad). LinkedIn=%s, teléfono=%s, CV=%s, privacidad=%s. Consultar radar_mundial_preparation_packet_v1; verificar requisitos efectivos y conservar autorización separada. NO ENVIAR.',k.evidence_digest,k.required_count,jsonb_array_length(k.required_location_fields),k.colombia_selectable,k.spanish_selectable,k.linkedin_required,k.phone_required,k.resume_required,k.privacy_ack_required) AS note
 FROM sjm_ops.application_pipeline p JOIN sjm_ops.radar_mundial_preparation_packet_v1 k ON k.case_key=p.case_key AND k.official_url=p.official_url
 JOIN sjm_ops.radar_mundial_eligibility_dispatch_v1 d ON d.case_key=p.case_key AND d.official_url=p.official_url AND d.dispatch='REVIEW_COLLECTED_REQUIREMENTS'
 WHERE p.stage='needs_eligibility' AND strpos(coalesce(p.required_action,''),'RADAR_API['||k.evidence_digest||']')=0
 ORDER BY p.case_key LIMIT 10 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p SET required_action=regexp_replace(coalesce(p.required_action,''), E'\nRADAR_API(\\[[^\\n]*|_VENCIDO:[^\\n]*)','', 'g')||t.note,updated_at=clock_timestamp()
 FROM target t WHERE p.case_key=t.case_key AND p.official_url=t.official_url AND p.stage='needs_eligibility';
 GET DIAGNOSTICS n=ROW_COUNT;
 WITH latest AS MATERIALIZED (
 SELECT DISTINCT ON(p.case_key) p.case_key,p.official_url,t.content_digest,t.rule_version,t.location_signal,t.work_language_signal,t.fee_signal,t.special_consent_signal,t.profile_signal
 FROM sjm_ops.application_pipeline p
 JOIN sjm_ops.cases c ON c.case_key=p.case_key AND c.source_url=p.official_url
 JOIN sjm_ops.radar_mundial_official_listing_evidence_v1 e ON e.case_key=p.case_key
 JOIN sjm_ops.radar_mundial_source_preflight_v1 g ON g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY'
 JOIN sjm_ops.radar_mundial_eligibility_triage_v1 t ON t.case_key=e.case_key AND t.content_digest=e.content_digest
 WHERE p.stage IN ('needs_eligibility','needs_adapter','identified')
 AND c.project_key='commercial' AND c.lane='radar' AND c.case_key ~ '^radar([1-9]|1[0-8]):'
 AND c.status IN ('identified','eligibility_review','draft') AND (c.due_at IS NULL OR c.due_at>=now())
 AND e.last_observed BETWEEN now()-interval '48 hours' AND now()
 AND (e.official_url=c.source_url OR (
   e.official_url ~ '^https://job-boards[.]eu[.]greenhouse[.]io/agency/jobs/[0-9]+$'
   AND c.source_url ~ '^https://job-boards[.]greenhouse[.]io/agency/jobs/[0-9]+$'
   AND replace(e.official_url,'https://job-boards.eu.greenhouse.io/','https://job-boards.greenhouse.io/')=c.source_url
 ))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.mando18_permisos m WHERE split_part(m.enlace,'#',1) IN (e.official_url,c.source_url) AND m.decision IN ('rechazar','posponer'))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.official_application_receipts_v1 r WHERE r.case_key=c.case_key OR r.application_url IN (c.source_url,e.official_url))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.application_submission_claims_v1 r WHERE r.case_key=c.case_key OR r.application_url IN (c.source_url,e.official_url))
 ORDER BY p.case_key,e.last_observed DESC,t.rule_version DESC,t.content_digest
 ), ready AS MATERIALIZED (
 SELECT q.case_key,q.official_url,format(E'\nRADAR_FILTRO[%s:v%s]: %s %s %s %s %s No confirma elegibilidad ni autoriza enviar.',
 q.content_digest,q.rule_version,
 CASE WHEN q.location_signal='country_restriction_mentioned' THEN 'Restricción geográfica mencionada; verificar incompatibilidad con Colombia.' WHEN q.location_signal='other_or_unspecified' THEN 'Confirmar admisión desde Colombia; “remoto” no basta.' ELSE 'Verificar país permitido en requisitos oficiales.' END,
 CASE WHEN q.work_language_signal='english_requirement_mentioned' THEN 'La oferta menciona inglés; verificar nivel obligatorio.' WHEN q.work_language_signal='spanish_role_mentioned_work_language_unconfirmed' THEN 'El cargo menciona español; confirmar idioma real de trabajo.' ELSE 'El idioma de trabajo no está confirmado.' END,
 CASE WHEN q.fee_signal='fee_mentioned_review_required' THEN 'Se menciona un cobro: comprobarlo; no pagar.' ELSE 'Costo de postulación no confirmado.' END,
 CASE WHEN q.profile_signal='profile_requirement_mentioned' THEN 'Requisitos de formación, experiencia o perfil mencionados: contrastar con el perfil real.' ELSE 'Perfil y requisitos profesionales sin confirmar; pasar a revisión.' END,
 CASE WHEN q.special_consent_signal='special_consent_mentioned' THEN 'Consentimiento especial detectado; revisar por separado, sin aceptarlo.' ELSE 'Revisar condiciones antes de enviar.' END) note
 FROM latest q JOIN sjm_ops.application_pipeline p ON p.case_key=q.case_key AND p.official_url=q.official_url
 WHERE strpos(coalesce(p.required_action,''),'RADAR_FILTRO['||q.content_digest||':v'||q.rule_version||']')=0
 ORDER BY p.updated_at,p.case_key LIMIT 12 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p
 SET required_action=regexp_replace(coalesce(p.required_action,''), E'\nRADAR_FILTRO(\\[[^\\n]*|_VENCIDO:[^\\n]*)','', 'g')||r.note,updated_at=clock_timestamp()
 FROM ready r WHERE p.case_key=r.case_key AND p.official_url=r.official_url AND p.stage IN ('needs_eligibility','needs_adapter','identified');
 GET DIAGNOSTICS f=ROW_COUNT;
 WITH latest_browser AS MATERIALIZED (
 SELECT DISTINCT ON(p.case_key) p.case_key,p.official_url,r.field_count,coalesce(k.phone_required,r.phone_required) phone_required,coalesce(k.resume_required,r.cv_required) cv_required,coalesce(k.privacy_ack_required,r.legal_review_required) legal_review_required,k.linkedin_required,k.case_key IS NOT NULL api_crosschecked
 FROM sjm_ops.application_pipeline p
 JOIN sjm_ops.cases c ON c.case_key=p.case_key AND c.source_url=p.official_url
 JOIN sjm_ops.radar_mundial_public_requirements_v1 r ON r.case_key=p.case_key AND r.official_url=p.official_url
 JOIN sjm_ops.radar_mundial_source_preflight_v1 g ON g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY'
 JOIN sjm_ops.public_job_site_allowlist a ON a.url=p.official_url AND a.enabled
 LEFT JOIN sjm_ops.radar_mundial_preparation_packet_v1 k ON k.case_key=p.case_key AND k.official_url=p.official_url
 WHERE p.stage IN ('needs_eligibility','needs_adapter','identified')
 AND c.project_key='commercial' AND c.lane='radar' AND c.case_key ~ '^radar([1-9]|1[0-8]):'
 AND c.status IN ('identified','eligibility_review','draft') AND (c.due_at IS NULL OR c.due_at>=now())
 AND r.observed_at<=now() AND r.valid_through>now()
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.mando18_permisos m WHERE split_part(m.enlace,'#',1)=c.source_url AND m.decision IN ('rechazar','posponer'))
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.official_application_receipts_v1 x WHERE x.case_key=c.case_key OR x.application_url=c.source_url)
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.application_submission_claims_v1 x WHERE x.case_key=c.case_key OR x.application_url=c.source_url)
 ORDER BY p.case_key,r.observed_at DESC,r.browser_job_id DESC
 ), keyed_browser AS MATERIALIZED (
 SELECT b.*,md5(jsonb_build_array(b.official_url,b.field_count,b.phone_required,b.cv_required,b.legal_review_required,b.linkedin_required,b.api_crosschecked)::text) mark
 FROM latest_browser b
 ), browser_ready AS MATERIALIZED (
 SELECT b.case_key,b.official_url,format(E'\nRADAR_FORM[%s]: Formulario oficial inspeccionado: %s campos visibles; teléfono obligatorio: %s; CV obligatorio: %s; revisión de consentimiento: %s; LinkedIn obligatorio: %s.%s No confirma compatibilidad ni autoriza envío.',
 b.mark,coalesce(b.field_count::text,'sin dato'),
 CASE b.phone_required WHEN true THEN 'sí' WHEN false THEN 'no observado' ELSE 'sin dato' END,
 CASE b.cv_required WHEN true THEN 'sí' WHEN false THEN 'no observado' ELSE 'sin dato' END,
 CASE b.legal_review_required WHEN true THEN 'sí' WHEN false THEN 'sin aviso detectado' ELSE 'sin dato' END,
 CASE b.linkedin_required WHEN true THEN 'sí' WHEN false THEN 'no observado' ELSE 'sin dato' END,
 CASE WHEN b.api_crosschecked THEN ' Campos obligatorios contrastados con el esquema oficial.' ELSE '' END) note
 FROM keyed_browser b JOIN sjm_ops.application_pipeline p ON p.case_key=b.case_key AND p.official_url=b.official_url
 WHERE strpos(coalesce(p.required_action,''),'RADAR_FORM['||b.mark||']')=0
 ORDER BY p.updated_at,p.case_key LIMIT 12 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p
 SET required_action=regexp_replace(coalesce(p.required_action,''), E'\nRADAR_FORM(\\[[^\\n]*|_VENCIDO:[^\\n]*)','', 'g')||b.note,updated_at=clock_timestamp()
 FROM browser_ready b WHERE p.case_key=b.case_key AND p.official_url=b.official_url AND p.stage IN ('needs_eligibility','needs_adapter','identified');
 GET DIAGNOSTICS w=ROW_COUNT;
 WITH candidates AS MATERIALIZED (
 SELECT p.case_key,p.official_url,
   strpos(coalesce(p.required_action,''),'RADAR_API[')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_preparation_packet_v1 v WHERE v.case_key=p.case_key AND v.official_url=p.official_url) expire_api,
   strpos(coalesce(p.required_action,''),'RADAR_FORM[')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g WHERE g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY') expire_form,
   strpos(coalesce(p.required_action,''),'RADAR_FILTRO[')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_source_preflight_v1 g WHERE g.case_key=p.case_key AND g.source_url=p.official_url AND g.gate_status='SOURCE_READY_FOR_FILTER_ONLY') expire_filter
 FROM sjm_ops.application_pipeline p JOIN sjm_ops.cases c ON c.case_key=p.case_key AND c.source_url=p.official_url
 WHERE p.stage IN ('needs_eligibility','needs_adapter','identified') AND c.project_key='commercial' AND c.lane='radar'
 AND c.status IN ('identified','eligibility_review','draft') AND c.case_key ~ '^radar([1-9]|1[0-8]):'
 AND coalesce(p.required_action,'') ~ E'\nRADAR_(API|FORM|FILTRO)\\['
 ), picked AS MATERIALIZED (
 SELECT c.* FROM candidates c JOIN sjm_ops.application_pipeline p ON p.case_key=c.case_key AND p.official_url=c.official_url
 WHERE c.expire_api OR c.expire_form OR c.expire_filter
 ORDER BY p.updated_at,p.case_key LIMIT 24 FOR UPDATE OF p SKIP LOCKED
 )
 UPDATE sjm_ops.application_pipeline p SET required_action=(
   SELECT string_agg(CASE
    WHEN q.expire_api AND line LIKE 'RADAR_API[%' THEN 'RADAR_API_VENCIDO: La evidencia del esquema oficial ya no está vigente. Volver a verificar los campos.'
    WHEN q.expire_form AND line LIKE 'RADAR_FORM[%' THEN 'RADAR_FORM_VENCIDO: No usar como actuales los campos observados. Reinspeccionar el formulario exacto.'
    WHEN q.expire_filter AND line LIKE 'RADAR_FILTRO[%' THEN 'RADAR_FILTRO_VENCIDO: La ficha requiere una lectura nueva antes de evaluar compatibilidad.'
    ELSE line END,E'\n' ORDER BY idx)
   FROM unnest(string_to_array(p.required_action,E'\n')) WITH ORDINALITY x(line,idx)
 ),updated_at=clock_timestamp()
 FROM picked q WHERE p.case_key=q.case_key AND p.official_url=q.official_url
 AND p.stage IN ('needs_eligibility','needs_adapter','identified');
 GET DIAGNOSTICS x=ROW_COUNT;
 RETURN jsonb_build_object('status','ok','updated_actions',n,'triage_handoffs',f,'portal_handoffs',w,'stale_evidence_marked',x,'external_submissions',0,'stage_changes',0);
END $function$;