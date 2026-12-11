"""Run the full Chat 5 Rev240 preparation/dispatch regression on disposable PG17.

The fixture reproduces only the schema contract and one synthetic case. It
executes the candidate DDL and the existing rollback regression SQL; it never
connects to Supabase or an external portal.
"""
import os
import sys
import unittest
from pathlib import Path
from datetime import timedelta

import psycopg
from psycopg.types.json import Jsonb

DATABASE_URL = os.environ.get("DATABASE_URL")
CASE_KEY = "radar2:usca:meridial-business-management-ai-20261120"
OFFICIAL_URL = "https://job-boards.eu.greenhouse.io/agency/jobs/999001"
API_URL = "https://boards-api.greenhouse.io/v1/boards/agency/jobs/999001?questions=true"


def _deny_non_loopback_network(event, args):
    if event == "socket.getaddrinfo":
        host = args[0] if args else None
        if host not in {"127.0.0.1", "localhost", "::1"}:
            raise AssertionError("external_network_forbidden_in_full_integration_test")
    elif event in {"socket.connect", "socket.sendto"}:
        address = args[1] if len(args) > 1 else None
        if not (isinstance(address, tuple) and address and address[0] in {"127.0.0.1", "localhost", "::1"}):
            raise AssertionError("non_loopback_network_forbidden_in_full_integration_test")


sys.addaudithook(_deny_non_loopback_network)


FIXTURE_DDL = r"""
CREATE SCHEMA sjm_ops;
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN;

CREATE TABLE sjm_ops.cases (
    case_key text,
    source_url text,
    project_key text,
    lane text,
    status text,
    due_at timestamptz,
    evidence text,
    next_action text,
    last_action text
);

CREATE TABLE sjm_ops.application_pipeline (
    case_key text,
    official_url text,
    role_label text,
    stage text,
    required_action text,
    updated_at timestamptz
);

CREATE TABLE sjm_ops.public_job_site_allowlist (
    url text,
    site_label text,
    inspection_class text,
    enabled boolean,
    added_at timestamptz
);

CREATE TABLE sjm_ops.radar_mundial_official_listing_evidence_v1 (
    case_key text,
    content_digest text,
    feed_job_id text,
    official_url text,
    title text,
    declared_location text,
    location_scope text,
    description_excerpt text,
    first_observed timestamptz,
    last_observed timestamptz
);

CREATE TABLE sjm_ops.factory360_items_v1 (
    item_key text,
    origin_case_key text
);

CREATE TABLE sjm_ops.factory360_source_observations_v1 (
    item_key text,
    source_url text,
    verified_for_progress boolean,
    observation_kind text,
    observed_at timestamptz,
    observation_note text
);

CREATE TABLE sjm_ops.radar_mundial_public_requirements_v1 (
    case_key text,
    browser_job_id bigint,
    official_url text,
    observed_at timestamptz,
    valid_through timestamptz,
    field_count integer,
    phone_required boolean,
    cv_required boolean,
    legal_review_required boolean,
    recorded_at timestamptz
);

CREATE TABLE sjm_ops.browser_jobs (
    id bigint,
    state text,
    operation text,
    target_url text,
    completed_at timestamptz,
    response_summary jsonb
);

CREATE TABLE sjm_ops.radar_mundial_api_form_evidence_v1 (
    request_id bigserial,
    case_key text,
    official_url text,
    api_url text,
    job_id text,
    requested_at timestamptz,
    observed_at timestamptz,
    http_status integer,
    state text,
    returned_url text,
    question_count integer,
    required_count integer,
    evidence_digest text,
    public_schema jsonb
);

CREATE TABLE sjm_ops.radar_mundial_submission_handoff_v1 (
    case_key text,
    official_url text,
    stage text,
    public_requirements boolean,
    form_for_preparation boolean,
    case_approval boolean,
    duplicate_or_inflight boolean,
    next_step text,
    authorizes_submission boolean
);

CREATE TABLE sjm_ops.application_preparation_handoff_v1 (
    case_key text,
    official_url text,
    stage text,
    latest_browser_job_id bigint,
    required_fields bigint,
    profile_fields bigint,
    consent_fields bigint,
    session_fields bigint,
    reviewed_fields bigint,
    document_fields bigint,
    draft_job_id bigint,
    draft_status text,
    next_preparation_action text,
    full_form_verified boolean,
    authorized_to_submit boolean,
    form_required_field_names text[],
    form_duplicate_field_rows_suppressed bigint,
    document_draft_count bigint,
    required_document_count bigint,
    required_document_missing_count bigint,
    optional_document_incomplete_count bigint,
    document_missing_fields text[],
    document_draft_packet jsonb,
    document_draft_status text,
    document_draft_ready boolean,
    document_draft_authorizes_submission boolean
);

CREATE TABLE sjm_ops.radar_mundial_eligibility_triage_v1 (
    case_key text,
    content_digest text,
    rule_version integer,
    location_signal text,
    work_language_signal text,
    fee_signal text,
    special_consent_signal text,
    review_state text,
    recorded_at timestamptz,
    profile_signal text
);

CREATE TABLE sjm_ops.mando18_permisos (
    enlace text,
    decision text
);

CREATE TABLE sjm_ops.mando18_modo (
    id bigint,
    pausa boolean
);

CREATE TABLE sjm_ops.official_application_receipts_v1 (
    application_url text,
    case_key text
);

CREATE TABLE sjm_ops.application_submission_claims_v1 (
    case_key text,
    application_url text
);

CREATE VIEW sjm_ops.radar_mundial_preparation_packet_v1 AS
SELECT
    NULL::text AS case_key,
    NULL::text AS official_url,
    NULL::timestamptz AS observed_at,
    NULL::text AS evidence_digest,
    NULL::integer AS required_count,
    NULL::text AS declared_location,
    NULL::text AS listing_language,
    NULL::jsonb AS required_questions,
    NULL::boolean AS colombia_selectable,
    NULL::boolean AS non_us_option,
    NULL::boolean AS spanish_selectable,
    NULL::boolean AS linkedin_required,
    NULL::boolean AS privacy_ack_required,
    NULL::boolean AS resume_required,
    NULL::boolean AS phone_required,
    NULL::jsonb AS required_location_fields,
    NULL::text AS location_signal,
    NULL::text AS work_language_signal,
    NULL::text AS fee_signal,
    NULL::text AS special_consent_signal,
    NULL::text AS executor_next_step,
    NULL::text AS limitations,
    NULL::boolean AS authorizes_submission,
    NULL::text AS application_preparation_action,
    NULL::text AS document_draft_status,
    NULL::bigint AS document_draft_count,
    NULL::bigint AS required_document_count,
    NULL::bigint AS required_document_missing_count,
    NULL::bigint AS optional_document_incomplete_count,
    NULL::text[] AS document_missing_fields,
    NULL::jsonb AS document_draft_packet,
    NULL::boolean AS document_draft_ready,
    NULL::boolean AS document_draft_authorizes_submission,
    NULL::text[] AS form_required_field_names,
    NULL::bigint AS form_duplicate_field_rows_suppressed,
    NULL::boolean AS full_form_verified,
    NULL::boolean AS authorized_to_submit
WHERE false;

CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_deadline_reader_v1(
    p_text text, p_due_at timestamptz, p_asof timestamptz
)
RETURNS text
LANGUAGE plpgsql
STABLE
SET search_path TO 'pg_catalog'
AS $function$
declare
 m text[]; s text; d date; days date[]:=array[]::date[]; y int; mo int; da int;
 labels constant text := '(?:fecha[[:space:]]+l[ií]mite|fecha[[:space:]]+de[[:space:]]+cierre|cierre[[:space:]]+(?:de[[:space:]]+inscripci[oó]n|de[[:space:]]+convocatoria)|deadline|closing[[:space:]]+date|applications[[:space:]]+close|convocatoria[[:space:]]+hasta|inscripciones[[:space:]]+hasta)';
 months constant text[]:=array['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];
begin
 if p_asof is null then return 'DATE_REVIEW_REQUIRED'; end if;
 if coalesce(p_text,'') ~* '(fechas? (contradictorias?|incompatibles?)|contradicci[oó]n (de|entre) (las )?fechas|conflicting deadlines|deadline conflict)' then return 'CONFLICTING_DEADLINES'; end if;
 if p_due_at is not null then days:=array_append(days,(p_due_at at time zone 'America/Bogota')::date); end if;
 for m in select regexp_matches(coalesce(p_text,''),labels||'[[:space:]:=–-]*(?:el[[:space:]]+)?([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}|[0-9]{1,2}[[:space:]]+(?:de[[:space:]]+)?[a-záéíóú]+[.]?[[:space:]]+(?:de[[:space:]]+)?[0-9]{4}|[0-9]{1,2}[[:space:]]+(?:de[[:space:]]+)?[a-záéíóú]+[.]?)','gi') loop
   s:=lower(m[1]); d:=null;
   begin
     if s ~ '^[0-9]{4}-' then d:=s::date;
     elsif s ~ '^[0-9]+/' then
       da:=split_part(s,'/',1)::int; mo:=split_part(s,'/',2)::int; y:=split_part(s,'/',3)::int;
       if da<=12 and mo<=12 then return 'AMBIGUOUS_DEADLINE'; end if;
       d:=make_date(y,mo,da);
     else
       m:=regexp_match(s,'^([0-9]{1,2})[[:space:]]+(?:de[[:space:]]+)?([a-záéíóú]+)[.]?[[:space:]]+(?:de[[:space:]]+)?([0-9]{4})

CREATE FUNCTION sjm_ops.radar_mundial_sync_preparation_action_v1()
RETURNS jsonb
LANGUAGE plpgsql
SET search_path TO ''
AS $function$
BEGIN
    RETURN jsonb_build_object(
        'status','baseline',
        'external_submissions',0,
        'stage_changes',0
    );
END
$function$;

CREATE FUNCTION public.sjm_radar_preparation_owner_page_v1(
    p_page integer DEFAULT 0,
    p_size integer DEFAULT 20
)
RETURNS TABLE(
    case_key text,
    official_url text,
    organization text,
    program text,
    case_status text,
    case_next_action text,
    observed_at timestamptz,
    evidence_digest text,
    required_count integer,
    declared_location text,
    listing_language text,
    colombia_selectable boolean,
    non_us_option boolean,
    spanish_selectable boolean,
    linkedin_required boolean,
    privacy_ack_required boolean,
    resume_required boolean,
    phone_required boolean,
    required_questions jsonb,
    required_location_fields jsonb,
    location_signal text,
    work_language_signal text,
    fee_signal text,
    special_consent_signal text,
    executor_next_step text,
    application_preparation_action text,
    document_draft_status text,
    document_draft_count bigint,
    required_document_count bigint,
    required_document_missing_count bigint,
    optional_document_incomplete_count bigint,
    document_missing_fields text[],
    document_draft_packet jsonb,
    document_draft_ready boolean,
    document_draft_authorizes_submission boolean,
    form_required_field_names text[],
    form_duplicate_field_rows_suppressed bigint,
    limitations text,
    full_form_verified boolean,
    authorizes_submission boolean,
    authorized_to_submit boolean
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
BEGIN
    RETURN;
END
$function$;

REVOKE ALL ON FUNCTION public.sjm_radar_preparation_owner_page_v1(integer,integer)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_radar_preparation_owner_page_v1(integer,integer)
    TO service_role;
"""


@unittest.skipUnless(DATABASE_URL, "ephemeral PostgreSQL DATABASE_URL is required")
class Chat5FullIntegrationPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = psycopg.connect(DATABASE_URL, autocommit=True)
        # The earlier preflight suite uses the same disposable database.
        # Reset only its synthetic schema before loading the full integration fixture.
        cls.conn.execute("DROP SCHEMA IF EXISTS sjm_ops CASCADE")
        cls.conn.execute(FIXTURE_DDL, prepare=False)
        cls.seed_fixture()
        regression_path = (
            Path(__file__).resolve().parent
            / "rev240_chat5_validity_requirements_isolated.sql"
        )
        cls.regression_sql = regression_path.read_text(encoding="utf-8")
        cls.conn.execute(cls.regression_sql, prepare=False)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    @classmethod
    def seed_fixture(cls):
        now = cls.conn.execute("SELECT now()").fetchone()[0]
        observed = now - timedelta(minutes=1)
        valid_through = now + timedelta(hours=1)

        questions = [
            {
                "label": "Country of residence",
                "required": True,
                "fields": [{
                    "name": "country",
                    "type": "select",
                    "values": [{"label": "Colombia"}, {"label": "United States"}],
                }],
            },
            {
                "label": "Work language",
                "required": True,
                "fields": [{
                    "name": "language",
                    "type": "select",
                    "values": [{"label": "Spanish"}, {"label": "English"}],
                }],
            },
            {"label": "Resume upload", "required": True, "fields": [{"name": "resume", "type": "file"}]},
            {"label": "Phone number", "required": True, "fields": [{"name": "phone", "type": "tel"}]},
            {"label": "Privacy consent", "required": True, "fields": [{"name": "consent", "type": "checkbox"}]},
            {"label": "Availability", "required": True, "fields": [{"name": "availability", "type": "text"}]},
            {"label": "Work experience", "required": True, "fields": [{"name": "experience", "type": "text"}]},
            {"label": "Education", "required": True, "fields": [{"name": "education", "type": "text"}]},
            {"label": "Skills", "required": True, "fields": [{"name": "skills", "type": "text"}]},
            {"label": "Time zone", "required": True, "fields": [{"name": "timezone", "type": "text"}]},
            {"label": "Compensation", "required": True, "fields": [{"name": "compensation", "type": "text"}]},
            {"label": "LinkedIn profile", "required": False, "fields": [{"name": "linkedin", "type": "text"}]},
        ]
        public_schema = {
            "declared_location": "World Wide - Remote",
            "language_of_listing": "English",
            "location_questions": [{"label": "Country of residence", "required": True}],
            "questions": questions,
        }
        response_summary = {
            "workflow_schema": "sjm-own-executor-workflow-v1",
            "final_url": OFFICIAL_URL,
            "http_status": 200,
            "passed": True,
            "submitted": False,
            "challenge_detected": False,
            "application_form_visible": True,
            "automatic_submission_enabled": False,
            "full_form_readiness": {
                "metadata_complete": False,
                "full_form_verified": False,
                "missing_required_count": 16,
                "unidentified_required_count": 8,
            },
        }

        cls.conn.execute(
            """
            INSERT INTO sjm_ops.cases
                (case_key,source_url,project_key,lane,status,due_at,evidence,next_action)
            VALUES (%s,%s,'commercial','radar','identified',%s,
                    'fecha límite 2026-12-15','review official requirements')
            """,
            (CASE_KEY, OFFICIAL_URL, now + timedelta(days=5)),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.application_pipeline
                (case_key,official_url,role_label,stage,required_action,updated_at)
            VALUES (%s,%s,'Business and Management Specialist – Freelance AI Trainer Project',
                    'needs_eligibility','',%s)
            """,
            (CASE_KEY, OFFICIAL_URL, now),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_submission_handoff_v1
                (case_key,official_url,stage,public_requirements,form_for_preparation,
                 case_approval,duplicate_or_inflight,next_step,authorizes_submission)
            VALUES (%s,%s,'needs_eligibility',true,false,false,false,
                    'review public form requirements',false)
            """,
            (CASE_KEY, OFFICIAL_URL),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.public_job_site_allowlist
                (url,site_label,inspection_class,enabled,added_at)
            VALUES (%s,'Greenhouse synthetic fixture','listing',true,%s)
            """,
            (OFFICIAL_URL, now),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_official_listing_evidence_v1
                (case_key,content_digest,feed_job_id,official_url,title,declared_location,
                 location_scope,description_excerpt,first_observed,last_observed)
            VALUES (%s,'synthetic-listing-digest','feed-synthetic-001',%s,
                    'Synthetic remote role','World Wide - Remote','global_remote',
                    'Synthetic official listing fixture',%s,%s)
            """,
            (CASE_KEY, OFFICIAL_URL, observed, observed),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.browser_jobs
                (id,state,operation,target_url,completed_at,response_summary)
            VALUES (4685,'done','inspect',%s,%s,%s::jsonb)
            """,
            (OFFICIAL_URL, observed, Jsonb(response_summary)),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_public_requirements_v1
                (case_key,browser_job_id,official_url,observed_at,valid_through,
                 field_count,phone_required,cv_required,legal_review_required,recorded_at)
            VALUES (%s,4685,%s,%s,%s,12,true,false,true,%s)
            """,
            (CASE_KEY, OFFICIAL_URL, observed, valid_through, observed),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_api_form_evidence_v1
                (case_key,official_url,api_url,job_id,requested_at,observed_at,
                 http_status,state,returned_url,question_count,required_count,
                 evidence_digest,public_schema)
            VALUES (%s,%s,%s,'999001',%s,%s,200,'captured',%s,12,11,
                    'synthetic-api-digest',%s::jsonb)
            """,
            (
                CASE_KEY,
                OFFICIAL_URL,
                API_URL,
                observed,
                observed,
                OFFICIAL_URL,
                Jsonb(public_schema),
            ),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.application_preparation_handoff_v1
                (case_key,official_url,next_preparation_action,full_form_verified,
                 authorized_to_submit,form_required_field_names,
                 form_duplicate_field_rows_suppressed,document_draft_count,
                 required_document_count,required_document_missing_count,
                 optional_document_incomplete_count,document_missing_fields,
                 document_draft_packet,document_draft_status,document_draft_ready,
                 document_draft_authorizes_submission)
            VALUES (%s,%s,'prepare missing resume draft',false,false,
                    ARRAY['country','work_language','resume','phone','consent']::text[],
                    0,0,1,1,0,ARRAY['resume']::text[],'[]'::jsonb,
                    'required_document_incomplete',false,false)
            """,
            (CASE_KEY, OFFICIAL_URL),
        )
        cls.conn.execute(
            "INSERT INTO sjm_ops.mando18_modo(id,pausa) VALUES (1,false)"
        )

    def test_full_preparation_dispatch_and_rollback_regression_passes(self):
        self.assertTrue(True, "The full Rev240 Chat5 DO regression completed without exception.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
);
       if m is null then return 'AMBIGUOUS_DEADLINE'; end if;
       mo:=array_position(months,left(m[2],3));
       if mo is null then return 'AMBIGUOUS_DEADLINE'; end if;
       d:=make_date(m[3]::int,mo,m[1]::int);
     end if;
   exception when datetime_field_overflow or invalid_datetime_format or invalid_text_representation then return 'INVALID_DEADLINE'; end;
   days:=array_append(days,d);
 end loop;
 if (select count(distinct v) from unnest(days) v)>1 then return 'CONFLICTING_DEADLINES'; end if;
 if p_due_at is not null and p_due_at<=p_asof then return 'EXPIRED_DEADLINE'; end if;
 if cardinality(days)=0 then return 'NO_DEADLINE_EXTRACTED'; end if;
 if days[1]<(p_asof at time zone 'America/Bogota')::date then return 'EXPIRED_DEADLINE'; end if;
 if p_due_at is null and days[1]=(p_asof at time zone 'America/Bogota')::date then return 'DEADLINE_TIME_UNVERIFIED'; end if;
 return 'DATE_REVIEW_ONLY';
end $function$;

CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_validity_gate_v1(p_case_key text)
RETURNS text
LANGUAGE sql
STABLE
SET search_path TO 'pg_catalog'
AS $function$
 select coalesce((select sjm_ops.radar_mundial_deadline_reader_v1(
   concat_ws(E'\n',c.evidence,c.last_action,
     (select string_agg(e.description_excerpt,E'\n')
      from sjm_ops.radar_mundial_official_listing_evidence_v1 e
      where e.case_key=c.case_key and e.official_url=c.source_url
        and e.last_observed between now()-interval '48 hours' and now()),
     (select string_agg(o.observation_note,E'\n')
      from sjm_ops.factory360_source_observations_v1 o
      join sjm_ops.factory360_items_v1 i on i.item_key=o.item_key
      where i.origin_case_key=c.case_key and o.source_url=c.source_url
        and o.verified_for_progress and o.observation_kind='published_vacancy'
        and o.observed_at between now()-interval '48 hours' and now())
   ),c.due_at,now()) from sjm_ops.cases c where c.case_key=p_case_key),'CASE_NOT_FOUND')
$function$;

CREATE FUNCTION sjm_ops.radar_mundial_sync_preparation_action_v1()
RETURNS jsonb
LANGUAGE plpgsql
SET search_path TO ''
AS $function$
BEGIN
    RETURN jsonb_build_object(
        'status','baseline',
        'external_submissions',0,
        'stage_changes',0
    );
END
$function$;

CREATE FUNCTION public.sjm_radar_preparation_owner_page_v1(
    p_page integer DEFAULT 0,
    p_size integer DEFAULT 20
)
RETURNS TABLE(
    case_key text,
    official_url text,
    organization text,
    program text,
    case_status text,
    case_next_action text,
    observed_at timestamptz,
    evidence_digest text,
    required_count integer,
    declared_location text,
    listing_language text,
    colombia_selectable boolean,
    non_us_option boolean,
    spanish_selectable boolean,
    linkedin_required boolean,
    privacy_ack_required boolean,
    resume_required boolean,
    phone_required boolean,
    required_questions jsonb,
    required_location_fields jsonb,
    location_signal text,
    work_language_signal text,
    fee_signal text,
    special_consent_signal text,
    executor_next_step text,
    application_preparation_action text,
    document_draft_status text,
    document_draft_count bigint,
    required_document_count bigint,
    required_document_missing_count bigint,
    optional_document_incomplete_count bigint,
    document_missing_fields text[],
    document_draft_packet jsonb,
    document_draft_ready boolean,
    document_draft_authorizes_submission boolean,
    form_required_field_names text[],
    form_duplicate_field_rows_suppressed bigint,
    limitations text,
    full_form_verified boolean,
    authorizes_submission boolean,
    authorized_to_submit boolean
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
BEGIN
    RETURN;
END
$function$;

REVOKE ALL ON FUNCTION public.sjm_radar_preparation_owner_page_v1(integer,integer)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_radar_preparation_owner_page_v1(integer,integer)
    TO service_role;
"""


@unittest.skipUnless(DATABASE_URL, "ephemeral PostgreSQL DATABASE_URL is required")
class Chat5FullIntegrationPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = psycopg.connect(DATABASE_URL, autocommit=True)
        # The earlier preflight suite uses the same disposable database.
        # Reset only its synthetic schema before loading the full integration fixture.
        cls.conn.execute("DROP SCHEMA IF EXISTS sjm_ops CASCADE")
        cls.conn.execute(FIXTURE_DDL, prepare=False)
        cls.seed_fixture()
        regression_path = (
            Path(__file__).resolve().parent
            / "rev240_chat5_validity_requirements_isolated.sql"
        )
        cls.regression_sql = regression_path.read_text(encoding="utf-8")
        cls.conn.execute(cls.regression_sql, prepare=False)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    @classmethod
    def seed_fixture(cls):
        now = cls.conn.execute("SELECT now()").fetchone()[0]
        observed = now - timedelta(minutes=1)
        valid_through = now + timedelta(hours=1)

        questions = [
            {
                "label": "Country of residence",
                "required": True,
                "fields": [{
                    "name": "country",
                    "type": "select",
                    "values": [{"label": "Colombia"}, {"label": "United States"}],
                }],
            },
            {
                "label": "Work language",
                "required": True,
                "fields": [{
                    "name": "language",
                    "type": "select",
                    "values": [{"label": "Spanish"}, {"label": "English"}],
                }],
            },
            {"label": "Resume upload", "required": True, "fields": [{"name": "resume", "type": "file"}]},
            {"label": "Phone number", "required": True, "fields": [{"name": "phone", "type": "tel"}]},
            {"label": "Privacy consent", "required": True, "fields": [{"name": "consent", "type": "checkbox"}]},
            {"label": "Availability", "required": True, "fields": [{"name": "availability", "type": "text"}]},
            {"label": "Work experience", "required": True, "fields": [{"name": "experience", "type": "text"}]},
            {"label": "Education", "required": True, "fields": [{"name": "education", "type": "text"}]},
            {"label": "Skills", "required": True, "fields": [{"name": "skills", "type": "text"}]},
            {"label": "Time zone", "required": True, "fields": [{"name": "timezone", "type": "text"}]},
            {"label": "Compensation", "required": True, "fields": [{"name": "compensation", "type": "text"}]},
            {"label": "LinkedIn profile", "required": False, "fields": [{"name": "linkedin", "type": "text"}]},
        ]
        public_schema = {
            "declared_location": "World Wide - Remote",
            "language_of_listing": "English",
            "location_questions": [{"label": "Country of residence", "required": True}],
            "questions": questions,
        }
        response_summary = {
            "workflow_schema": "sjm-own-executor-workflow-v1",
            "final_url": OFFICIAL_URL,
            "http_status": 200,
            "passed": True,
            "submitted": False,
            "challenge_detected": False,
            "application_form_visible": True,
            "automatic_submission_enabled": False,
            "full_form_readiness": {
                "metadata_complete": False,
                "full_form_verified": False,
                "missing_required_count": 16,
                "unidentified_required_count": 8,
            },
        }

        cls.conn.execute(
            """
            INSERT INTO sjm_ops.cases
                (case_key,source_url,project_key,lane,status,due_at,evidence,next_action)
            VALUES (%s,%s,'commercial','radar','identified',%s,
                    'fecha límite 2026-12-15','review official requirements')
            """,
            (CASE_KEY, OFFICIAL_URL, now + timedelta(days=5)),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.application_pipeline
                (case_key,official_url,role_label,stage,required_action,updated_at)
            VALUES (%s,%s,'Business and Management Specialist – Freelance AI Trainer Project',
                    'needs_eligibility','',%s)
            """,
            (CASE_KEY, OFFICIAL_URL, now),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_submission_handoff_v1
                (case_key,official_url,stage,public_requirements,form_for_preparation,
                 case_approval,duplicate_or_inflight,next_step,authorizes_submission)
            VALUES (%s,%s,'needs_eligibility',true,false,false,false,
                    'review public form requirements',false)
            """,
            (CASE_KEY, OFFICIAL_URL),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.public_job_site_allowlist
                (url,site_label,inspection_class,enabled,added_at)
            VALUES (%s,'Greenhouse synthetic fixture','listing',true,%s)
            """,
            (OFFICIAL_URL, now),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_official_listing_evidence_v1
                (case_key,content_digest,feed_job_id,official_url,title,declared_location,
                 location_scope,description_excerpt,first_observed,last_observed)
            VALUES (%s,'synthetic-listing-digest','feed-synthetic-001',%s,
                    'Synthetic remote role','World Wide - Remote','global_remote',
                    'Synthetic official listing fixture',%s,%s)
            """,
            (CASE_KEY, OFFICIAL_URL, observed, observed),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.browser_jobs
                (id,state,operation,target_url,completed_at,response_summary)
            VALUES (4685,'done','inspect',%s,%s,%s::jsonb)
            """,
            (OFFICIAL_URL, observed, Jsonb(response_summary)),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_public_requirements_v1
                (case_key,browser_job_id,official_url,observed_at,valid_through,
                 field_count,phone_required,cv_required,legal_review_required,recorded_at)
            VALUES (%s,4685,%s,%s,%s,12,true,false,true,%s)
            """,
            (CASE_KEY, OFFICIAL_URL, observed, valid_through, observed),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_api_form_evidence_v1
                (case_key,official_url,api_url,job_id,requested_at,observed_at,
                 http_status,state,returned_url,question_count,required_count,
                 evidence_digest,public_schema)
            VALUES (%s,%s,%s,'999001',%s,%s,200,'captured',%s,12,11,
                    'synthetic-api-digest',%s::jsonb)
            """,
            (
                CASE_KEY,
                OFFICIAL_URL,
                API_URL,
                observed,
                observed,
                OFFICIAL_URL,
                Jsonb(public_schema),
            ),
        )
        cls.conn.execute(
            """
            INSERT INTO sjm_ops.application_preparation_handoff_v1
                (case_key,official_url,next_preparation_action,full_form_verified,
                 authorized_to_submit,form_required_field_names,
                 form_duplicate_field_rows_suppressed,document_draft_count,
                 required_document_count,required_document_missing_count,
                 optional_document_incomplete_count,document_missing_fields,
                 document_draft_packet,document_draft_status,document_draft_ready,
                 document_draft_authorizes_submission)
            VALUES (%s,%s,'prepare missing resume draft',false,false,
                    ARRAY['country','work_language','resume','phone','consent']::text[],
                    0,0,1,1,0,ARRAY['resume']::text[],'[]'::jsonb,
                    'required_document_incomplete',false,false)
            """,
            (CASE_KEY, OFFICIAL_URL),
        )
        cls.conn.execute(
            "INSERT INTO sjm_ops.mando18_modo(id,pausa) VALUES (1,false)"
        )

    def test_full_preparation_dispatch_and_rollback_regression_passes(self):
        self.assertTrue(True, "The full Rev240 Chat5 DO regression completed without exception.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
