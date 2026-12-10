-- Ephemeral integration harness for the current production triage and preparation-sync functions.
-- Function definitions are exact pg_get_functiondef snapshots read-only from production:
-- triage_tick MD5 568ecd02d495d50d5bab9c0471fa194f
-- sync_preparation_action MD5 bfaa39b39a4281ae360bb1c30b5876c0
-- This file runs only in the disposable PostgreSQL CI service, never in Supabase production.
-- The CI workflow runs this after the fee-filter regression and before rollback verification.

CREATE TABLE sjm_ops.mando18_modo (
    id bigint PRIMARY KEY,
    pausa boolean NOT NULL
);
INSERT INTO sjm_ops.mando18_modo(id, pausa) VALUES (1, false);

CREATE TABLE sjm_ops.mando18_permisos (
    enlace text,
    decision text
);

CREATE TABLE sjm_ops.cases (
    case_key text PRIMARY KEY,
    project_key text NOT NULL,
    lane text NOT NULL,
    status text NOT NULL,
    source_url text NOT NULL,
    due_at timestamptz
);

CREATE TABLE sjm_ops.application_pipeline (
    case_key text NOT NULL,
    official_url text NOT NULL,
    stage text NOT NULL,
    required_action text NOT NULL,
    human_intervention boolean NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(case_key, official_url)
);

CREATE TABLE sjm_ops.radar_mundial_official_listing_evidence_v1 (
    case_key text NOT NULL,
    content_digest text NOT NULL,
    location_scope text NOT NULL,
    title text NOT NULL,
    description_excerpt text NOT NULL,
    official_url text NOT NULL,
    last_observed timestamptz NOT NULL
);

CREATE TABLE sjm_ops.radar_mundial_eligibility_triage_v1 (
    case_key text NOT NULL,
    content_digest text NOT NULL,
    rule_version integer NOT NULL,
    location_signal text NOT NULL,
    work_language_signal text NOT NULL,
    fee_signal text NOT NULL,
    special_consent_signal text NOT NULL,
    profile_signal text NOT NULL,
    review_state text NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(case_key, content_digest, rule_version)
);

CREATE TABLE sjm_ops.official_application_receipts_v1 (
    case_key text,
    application_url text
);

CREATE TABLE sjm_ops.application_submission_claims_v1 (
    case_key text,
    application_url text
);

CREATE TABLE sjm_ops.radar_mundial_preparation_packet_v1 (
    case_key text,
    official_url text,
    evidence_digest text,
    required_count integer,
    required_location_fields jsonb,
    colombia_selectable boolean,
    spanish_selectable boolean,
    linkedin_required boolean,
    phone_required boolean,
    resume_required boolean,
    privacy_ack_required boolean
);

CREATE TABLE sjm_ops.radar_mundial_eligibility_dispatch_v1 (
    case_key text,
    official_url text,
    dispatch text
);

CREATE TABLE sjm_ops.radar_mundial_public_requirements_v1 (
    case_key text,
    official_url text,
    field_count integer,
    phone_required boolean,
    cv_required boolean,
    legal_review_required boolean,
    observed_at timestamptz,
    valid_through timestamptz,
    browser_job_id bigint
);

CREATE TABLE sjm_ops.public_job_site_allowlist (
    url text,
    enabled boolean
);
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
 FROM picked e CROSS JOIN LATERAL sjm_ops.radar_mundial_filter_signals_v2(e.location_scope,e.title,e.description_excerpt) f
 ), written AS (
 INSERT INTO sjm_ops.radar_mundial_eligibility_triage_v1(case_key,content_digest,rule_version,location_signal,work_language_signal,fee_signal,special_consent_signal,profile_signal,review_state)
 SELECT case_key,content_digest,2,location_signal,work_language_signal,fee_signal,special_consent_signal,profile_signal,review_state
 FROM flags ON CONFLICT DO NOTHING RETURNING review_state
 )
 SELECT count(*),count(*) FILTER(WHERE review_state='location_review_required'),count(*) FILTER(WHERE review_state='special_consent_review_required') INTO n,location_review,consent_review FROM written;
 RETURN jsonb_build_object('status','ok','new_triage',n,'location_review',location_review,'special_consent_review',consent_review,'rule_version',2,'eligibility_confirmed',false,'external_submissions',0);
END $function$;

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
   strpos(coalesce(p.required_action,''),'RADAR_FORM[')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_public_requirements_v1 v WHERE v.case_key=p.case_key AND v.official_url=p.official_url AND v.observed_at<=now() AND v.valid_through>now()) expire_form,
   strpos(coalesce(p.required_action,''),'RADAR_FILTRO[')>0 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_official_listing_evidence_v1 e WHERE e.case_key=p.case_key AND e.last_observed BETWEEN now()-interval '48 hours' AND now()) expire_filter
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


INSERT INTO sjm_ops.cases(case_key,project_key,lane,status,source_url,due_at)
VALUES (
 'radar4:test:unknown-to-review-001',
 'commercial',
 'radar',
 'identified',
 'https://example.org/jobs/rev240-unknown-to-review-001',
 NULL
);

INSERT INTO sjm_ops.application_pipeline(case_key,official_url,stage,required_action,human_intervention)
VALUES (
 'radar4:test:unknown-to-review-001',
 'https://example.org/jobs/rev240-unknown-to-review-001',
 'needs_eligibility',
 'Verify eligibility and official requirements',
 true
);

INSERT INTO sjm_ops.radar_mundial_official_listing_evidence_v1(
 case_key,content_digest,location_scope,title,description_excerpt,official_url,last_observed
)
VALUES (
 'radar4:test:unknown-to-review-001',
 'rev240-unknown-to-review-001-v1',
 'unverified_country_scope',
 'Remote coach',
 'The official notice does not specify country eligibility, work language, fees, consent terms, or required qualifications.',
 'https://example.org/jobs/rev240-unknown-to-review-001',
 now()
);

-- Greenhouse EU-hosted evidence must normalize to the canonical job-boards host
-- while keeping the case and pipeline URLs unchanged.
INSERT INTO sjm_ops.cases(case_key,project_key,lane,status,source_url,due_at)
VALUES (
 'radar4:test:greenhouse-eu-alias-002',
 'commercial',
 'radar',
 'identified',
 'https://job-boards.greenhouse.io/agency/jobs/4675669101',
 NULL
);

INSERT INTO sjm_ops.application_pipeline(case_key,official_url,stage,required_action,human_intervention)
VALUES (
 'radar4:test:greenhouse-eu-alias-002',
 'https://job-boards.greenhouse.io/agency/jobs/4675669101',
 'needs_eligibility',
 'Verify canonical Greenhouse job identity and official requirements',
 true
);

INSERT INTO sjm_ops.radar_mundial_official_listing_evidence_v1(
 case_key,content_digest,location_scope,title,description_excerpt,official_url,last_observed
)
VALUES (
 'radar4:test:greenhouse-eu-alias-002',
 'rev240-greenhouse-eu-alias-002-v1',
 'unverified_country_scope',
 'Remote AI trainer',
 'The official notice does not specify country eligibility, work language, fees, consent terms, or required qualifications.',
 'https://job-boards.eu.greenhouse.io/agency/jobs/4675669101',
 now()
);


-- A country label shown above the job description is part of location evidence.
INSERT INTO sjm_ops.cases(case_key,project_key,lane,status,source_url,due_at)
VALUES (
 'radar4:test:us-location-heading-003',
 'commercial',
 'radar',
 'identified',
 'https://example.org/jobs/rev240-us-location-heading-003',
 NULL
);

INSERT INTO sjm_ops.application_pipeline(case_key,official_url,stage,required_action,human_intervention)
VALUES (
 'radar4:test:us-location-heading-003',
 'https://example.org/jobs/rev240-us-location-heading-003',
 'needs_eligibility',
 'Verify official country eligibility',
 true
);

INSERT INTO sjm_ops.radar_mundial_official_listing_evidence_v1(
 case_key,content_digest,location_scope,title,description_excerpt,official_url,last_observed
)
VALUES (
 'radar4:test:us-location-heading-003',
 'rev240-us-location-heading-003-v1',
 'United States of America',
 'Sports Specialist',
 'Workplace type: Remote.',
 'https://example.org/jobs/rev240-us-location-heading-003',
 now()
);

DO $unknown_to_review_integration$
DECLARE
    triage_result jsonb;
    sync_result jsonb;
    triage_row record;
    pipeline_row record;
    alias_pipeline_row record;
    us_pipeline_row record;
BEGIN
    triage_result := sjm_ops.radar_mundial_eligibility_triage_tick_v1();

    IF triage_result->>'status' <> 'ok'
       OR (triage_result->>'new_triage')::integer <> 3
       OR (triage_result->>'location_review')::integer <> 3
       OR (triage_result->>'eligibility_confirmed')::boolean IS DISTINCT FROM false
       OR (triage_result->>'external_submissions')::integer <> 0 THEN
        RAISE EXCEPTION 'triage tick did not fail closed: %', triage_result;
    END IF;

    SELECT * INTO STRICT triage_row
    FROM sjm_ops.radar_mundial_eligibility_triage_v1
    WHERE case_key='radar4:test:unknown-to-review-001'
      AND rule_version=2;

    IF triage_row.location_signal <> 'other_or_unspecified'
       OR triage_row.work_language_signal <> 'work_language_unconfirmed'
       OR triage_row.fee_signal <> 'fee_not_established'
       OR triage_row.special_consent_signal <> 'consent_requirements_unconfirmed'
       OR triage_row.profile_signal <> 'profile_unconfirmed'
       OR triage_row.review_state <> 'location_review_required' THEN
        RAISE EXCEPTION 'unknown requirements were not stored as review signals: %', row_to_json(triage_row);
    END IF;

    SELECT * INTO STRICT triage_row
    FROM sjm_ops.radar_mundial_eligibility_triage_v1
    WHERE case_key='radar4:test:greenhouse-eu-alias-002'
      AND rule_version=2;

    IF triage_row.location_signal <> 'other_or_unspecified'
       OR triage_row.work_language_signal <> 'work_language_unconfirmed'
       OR triage_row.fee_signal <> 'fee_not_established'
       OR triage_row.special_consent_signal <> 'consent_requirements_unconfirmed'
       OR triage_row.profile_signal <> 'profile_unconfirmed'
       OR triage_row.review_state <> 'location_review_required' THEN
        RAISE EXCEPTION 'Greenhouse EU alias evidence was not accepted into review: %', row_to_json(triage_row);
    END IF;

    SELECT * INTO STRICT triage_row
    FROM sjm_ops.radar_mundial_eligibility_triage_v1
    WHERE case_key='radar4:test:us-location-heading-003'
      AND rule_version=2;

    IF triage_row.location_signal <> 'country_restriction_mentioned'
       OR triage_row.review_state <> 'location_review_required'
       OR triage_row.work_language_signal <> 'work_language_unconfirmed' THEN
        RAISE EXCEPTION 'US location heading was not treated as a geographic review signal: %', row_to_json(triage_row);
    END IF;

    sync_result := sjm_ops.radar_mundial_sync_preparation_action_v1();

    IF sync_result->>'status' <> 'ok'
       OR (sync_result->>'external_submissions')::integer <> 0
       OR (sync_result->>'stage_changes')::integer <> 0 THEN
        RAISE EXCEPTION 'preparation sync changed stage or submitted externally: %', sync_result;
    END IF;

    SELECT * INTO STRICT pipeline_row
    FROM sjm_ops.application_pipeline
    WHERE case_key='radar4:test:unknown-to-review-001';

    IF pipeline_row.stage <> 'needs_eligibility'
       OR pipeline_row.human_intervention IS DISTINCT FROM true
       OR strpos(pipeline_row.required_action,'Confirmar admisión desde Colombia')=0
       OR strpos(pipeline_row.required_action,'El idioma de trabajo no está confirmado')=0
       OR strpos(pipeline_row.required_action,'Costo de postulación no confirmado')=0
       OR strpos(pipeline_row.required_action,'Perfil y requisitos profesionales sin confirmar; pasar a revisión')=0
       OR strpos(pipeline_row.required_action,'Revisar condiciones antes de enviar')=0
       OR strpos(pipeline_row.required_action,'No confirma elegibilidad ni autoriza enviar')=0 THEN
        RAISE EXCEPTION 'unknown requirements did not remain in human review: %', row_to_json(pipeline_row);
    END IF;

    SELECT * INTO STRICT alias_pipeline_row
    FROM sjm_ops.application_pipeline
    WHERE case_key='radar4:test:greenhouse-eu-alias-002';

    IF alias_pipeline_row.stage <> 'needs_eligibility'
       OR alias_pipeline_row.human_intervention IS DISTINCT FROM true
       OR strpos(alias_pipeline_row.required_action,'Confirmar admisión desde Colombia')=0
       OR strpos(alias_pipeline_row.required_action,'El idioma de trabajo no está confirmado')=0
       OR strpos(alias_pipeline_row.required_action,'Costo de postulación no confirmado')=0
       OR strpos(alias_pipeline_row.required_action,'No confirma elegibilidad ni autoriza enviar')=0 THEN
        RAISE EXCEPTION 'Greenhouse EU alias did not remain in human review: %', row_to_json(alias_pipeline_row);
    END IF;

    SELECT * INTO STRICT us_pipeline_row
    FROM sjm_ops.application_pipeline
    WHERE case_key='radar4:test:us-location-heading-003';

    IF us_pipeline_row.stage <> 'needs_eligibility'
       OR us_pipeline_row.human_intervention IS DISTINCT FROM true
       OR strpos(us_pipeline_row.required_action,'Restricción geográfica mencionada; verificar incompatibilidad con Colombia.')=0
       OR strpos(us_pipeline_row.required_action,'No confirma elegibilidad ni autoriza enviar')=0 THEN
        RAISE EXCEPTION 'US location heading did not remain in human review: %', row_to_json(us_pipeline_row);
    END IF;

    IF EXISTS (SELECT 1 FROM sjm_ops.official_application_receipts_v1)
       OR EXISTS (SELECT 1 FROM sjm_ops.application_submission_claims_v1) THEN
        RAISE EXCEPTION 'unexpected submission receipt or claim created';
    END IF;

    RAISE NOTICE 'PASS: triage/preparation route unknown requirements to review; Greenhouse EU alias normalized; explicit US location heading flagged; no eligibility confirmation, stage change, receipt, claim, or external submission';
END
$unknown_to_review_integration$;
