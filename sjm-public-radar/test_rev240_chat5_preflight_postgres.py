"""Ephemeral PostgreSQL 17 tests for the Rev240 Chat 5 source-preflight gate.

This test executes only the source-preflight view DDL extracted from the
isolated candidate migration. All records are synthetic; no Supabase, portal,
browser, email, or external network is used.
"""
import os
import sys
import unittest
from pathlib import Path
from datetime import timedelta

import psycopg
from psycopg.types.json import Jsonb

DATABASE_URL = os.environ.get("DATABASE_URL")
CASE_KEY = "radar2:test:chat5-preflight-synthetic-001"
OFFICIAL_URL = "https://job-boards.eu.greenhouse.io/agency/jobs/999001"
API_URL = "https://boards-api.greenhouse.io/v1/boards/agency/jobs/999001?questions=true"
RETURNED_URL = OFFICIAL_URL


def _deny_non_loopback_network(event, args):
    if event == "socket.getaddrinfo":
        host = args[0] if args else None
        if host not in {"127.0.0.1", "localhost", "::1"}:
            raise AssertionError("external_network_forbidden_in_chat5_preflight_tests")
    elif event in {"socket.connect", "socket.sendto"}:
        address = args[1] if len(args) > 1 else None
        if not (isinstance(address, tuple) and address and address[0] in {"127.0.0.1", "localhost", "::1"}):
            raise AssertionError("non_loopback_network_forbidden_in_chat5_preflight_tests")


sys.addaudithook(_deny_non_loopback_network)


@unittest.skipUnless(DATABASE_URL, "ephemeral PostgreSQL DATABASE_URL is required")
class Chat5PreflightPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = psycopg.connect(DATABASE_URL, autocommit=True)
        cls.conn.execute("""
            CREATE SCHEMA sjm_ops;

            CREATE TABLE sjm_ops.cases (
                case_key text PRIMARY KEY,
                source_url text NOT NULL,
                project_key text NOT NULL,
                lane text NOT NULL,
                due_at timestamptz,
                evidence text,
                last_action text
            );

            CREATE TABLE sjm_ops.public_job_site_allowlist (
                url text PRIMARY KEY,
                enabled boolean NOT NULL
            );

            CREATE TABLE sjm_ops.radar_mundial_official_listing_evidence_v1 (
                case_key text NOT NULL,
                official_url text NOT NULL,
                description_excerpt text,
                last_observed timestamptz NOT NULL
            );

            CREATE TABLE sjm_ops.radar_mundial_public_requirements_v1 (
                case_key text NOT NULL,
                browser_job_id bigint NOT NULL,
                official_url text NOT NULL,
                observed_at timestamptz NOT NULL,
                valid_through timestamptz NOT NULL
            );

            CREATE TABLE sjm_ops.browser_jobs (
                id bigint PRIMARY KEY,
                state text NOT NULL,
                operation text NOT NULL,
                target_url text NOT NULL,
                completed_at timestamptz NOT NULL,
                response_summary jsonb NOT NULL
            );

            CREATE TABLE sjm_ops.radar_mundial_api_form_evidence_v1 (
                request_id bigserial PRIMARY KEY,
                case_key text NOT NULL,
                official_url text NOT NULL,
                api_url text NOT NULL,
                job_id text NOT NULL,
                observed_at timestamptz NOT NULL,
                state text NOT NULL,
                http_status integer NOT NULL,
                evidence_digest text NOT NULL,
                returned_url text NOT NULL,
                question_count integer NOT NULL,
                required_count integer NOT NULL,
                public_schema jsonb NOT NULL
            );
            CREATE TABLE sjm_ops.factory360_items_v1 (
                item_key text PRIMARY KEY,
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
            Path(__file__).resolve().parent
            / "migrations"
            / "20261210_rev240_chat5_validity_requirements.sql"
        )
        migration_sql = migration_path.read_text(encoding="utf-8")
        start = migration_sql.index(
            "CREATE OR REPLACE VIEW sjm_ops.radar_mundial_source_preflight_v1"
        )
        end_marker = (
            ";\n\nCREATE OR REPLACE VIEW "
            "sjm_ops.radar_mundial_preparation_packet_v1"
        )
        end = migration_sql.index(end_marker, start) + 1
        cls.preflight_ddl = migration_sql[start:end]
        cls.conn.execute(cls.preflight_ddl, prepare=False)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def setUp(self):
        self.conn.execute("TRUNCATE sjm_ops.cases CASCADE")
        self.conn.execute("TRUNCATE sjm_ops.public_job_site_allowlist CASCADE")
        self.conn.execute("TRUNCATE sjm_ops.radar_mundial_official_listing_evidence_v1")
        self.conn.execute("TRUNCATE sjm_ops.radar_mundial_public_requirements_v1")
        self.conn.execute("TRUNCATE sjm_ops.browser_jobs CASCADE")
        self.conn.execute("TRUNCATE sjm_ops.radar_mundial_api_form_evidence_v1 RESTART IDENTITY")

        now = self.conn.execute("SELECT now()").fetchone()[0]
        observed = now - timedelta(minutes=1)
        valid_through = now + timedelta(hours=1)
        summary = {
            "workflow_schema": "sjm-own-executor-workflow-v1",
            "final_url": OFFICIAL_URL,
            "http_status": 200,
            "passed": True,
            "submitted": False,
            "challenge_detected": False,
            "application_form_visible": True,
            "automatic_submission_enabled": False,
            "full_form_readiness": {
                "metadata_complete": True,
                "full_form_verified": True,
                "missing_required_count": 0,
                "unidentified_required_count": 0,
            },
        }
        schema = {
            "questions": [
                {"label": "Full name", "required": True},
                {"label": "LinkedIn profile", "required": False},
            ]
        }

        self.conn.execute(
            """
            INSERT INTO sjm_ops.cases
                (case_key,source_url,project_key,lane,due_at,evidence)
            VALUES (%s,%s,'commercial','radar',%s,'synthetic current deadline')
            """,
            (CASE_KEY, OFFICIAL_URL, now + timedelta(days=5)),
        )
        self.conn.execute(
            "INSERT INTO sjm_ops.public_job_site_allowlist(url,enabled) VALUES (%s,true)",
            (OFFICIAL_URL,),
        )
        self.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_official_listing_evidence_v1
                (case_key,official_url,last_observed)
            VALUES (%s,%s,%s)
            """,
            (CASE_KEY, OFFICIAL_URL, observed),
        )
        self.conn.execute(
            """
            INSERT INTO sjm_ops.browser_jobs
                (id,state,operation,target_url,completed_at,response_summary)
            VALUES (4685,'done','inspect',%s,%s,%s::jsonb)
            """,
            (OFFICIAL_URL, observed, Jsonb(summary)),
        )
        self.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_public_requirements_v1
                (case_key,browser_job_id,official_url,observed_at,valid_through)
            VALUES (%s,4685,%s,%s,%s)
            """,
            (CASE_KEY, OFFICIAL_URL, observed, valid_through),
        )
        self.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_api_form_evidence_v1
                (case_key,official_url,api_url,job_id,observed_at,state,
                 http_status,evidence_digest,returned_url,question_count,
                 required_count,public_schema)
            VALUES (%s,%s,%s,'999001',%s,'captured',200,'synthetic-digest',
                    %s,2,1,%s::jsonb)
            """,
            (
                CASE_KEY,
                OFFICIAL_URL,
                API_URL,
                observed,
                RETURNED_URL,
                Jsonb(schema),
            ),
        )

    def gate(self):
        return self.conn.execute(
            """
            SELECT gate_status,filter_only,authorizes_submission
            FROM sjm_ops.radar_mundial_source_preflight_v1
            WHERE case_key=%s
            """,
            (CASE_KEY,),
        ).fetchone()

    def test_complete_source_passes_filter_only_without_authorizing_submission(self):
        self.assertEqual(self.gate(), ("SOURCE_READY_FOR_FILTER_ONLY", True, False))

    def test_incomplete_browser_metadata_blocks_preparation_gate(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.browser_jobs
            SET response_summary=jsonb_set(
                response_summary,
                '{full_form_readiness}',
                '{"metadata_complete":false,"full_form_verified":false,
                  "missing_required_count":1,"unidentified_required_count":1}'::jsonb
            )
            WHERE id=4685
            """
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_api_job_id_mismatch_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET job_id='999002'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_required_count_mismatch_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET required_count=2"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_stale_official_listing_fails_closed(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.radar_mundial_official_listing_evidence_v1
            SET last_observed=now()-interval '49 hours'
            """
        )
        self.assertEqual(self.gate(), ("OFFICIAL_LISTING_MISSING_OR_STALE", True, False))

    def test_stale_browser_requirements_fail_closed(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.radar_mundial_public_requirements_v1
            SET valid_through=now()-interval '1 minute'
            """
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_unallowlisted_official_site_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.public_job_site_allowlist SET enabled=false"
        )
        self.assertEqual(self.gate(), ("OFFICIAL_SITE_NOT_ALLOWLISTED", True, False))

    def test_browser_final_url_mismatch_fails_closed(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.browser_jobs
            SET response_summary=jsonb_set(
                response_summary,'{final_url}',
                to_jsonb('https://job-boards.eu.greenhouse.io/agency/jobs/999002'::text)
            )
            WHERE id=4685
            """
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_browser_submitted_true_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.browser_jobs SET response_summary=jsonb_set(response_summary,'{submitted}','true'::jsonb) WHERE id=4685"
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_browser_challenge_detected_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.browser_jobs SET response_summary=jsonb_set(response_summary,'{challenge_detected}','true'::jsonb) WHERE id=4685"
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_browser_automatic_submission_enabled_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.browser_jobs SET response_summary=jsonb_set(response_summary,'{automatic_submission_enabled}','true'::jsonb) WHERE id=4685"
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_browser_job_not_done_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.browser_jobs SET state='failed' WHERE id=4685"
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_browser_operation_not_inspect_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.browser_jobs SET operation='submit' WHERE id=4685"
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_api_question_count_mismatch_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET question_count=3"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_returned_url_path_mismatch_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET returned_url='https://job-boards.eu.greenhouse.io/agency/jobs/999002'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_returned_url_foreign_host_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET returned_url='https://evil.example/agency/jobs/999001'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_returned_url_greenhouse_host_alias_is_allowed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET returned_url='https://job-boards.greenhouse.io/agency/jobs/999001'"
        )
        self.assertEqual(self.gate(), ("SOURCE_READY_FOR_FILTER_ONLY", True, False))

    def test_api_endpoint_foreign_host_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET api_url='https://evil.example/v1/boards/agency/jobs/999001?questions=true'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_endpoint_board_slug_mismatch_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET api_url='https://boards-api.greenhouse.io/v1/boards/other/jobs/999001?questions=true'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_endpoint_host_suffix_spoof_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET api_url='https://boards-api.greenhouse.io.evil.example/v1/boards/agency/jobs/999001?questions=true'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_returned_url_host_suffix_spoof_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET returned_url='https://job-boards.eu.greenhouse.io.evil.example/agency/jobs/999001'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_malformed_fields_array_fails_closed(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.radar_mundial_api_form_evidence_v1
            SET public_schema=jsonb_set(
                public_schema,'{questions,0,fields}','"not-an-array"'::jsonb,true
            )
            """
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_stale_evidence_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET observed_at=now()-interval '25 hours'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_timeout_without_returned_url_fails_closed(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.radar_mundial_api_form_evidence_v1
            SET state='timeout', http_status=NULL, observed_at=NULL,
                returned_url=NULL, evidence_digest=NULL,
                question_count=NULL, required_count=NULL
            """
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_missing_digest_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET evidence_digest=''"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_insecure_url_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET api_url='http://boards-api.greenhouse.io/v1/boards/agency/jobs/999001?questions=true'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_official_listing_expired_labeled_date_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_official_listing_evidence_v1 SET description_excerpt='Deadline: 2020-01-15'"
        )
        self.assertEqual(self.gate(), ("EXPIRED_DEADLINE", True, False))

    def test_official_listing_future_labeled_date_passes_filter_only(self):
        self.conn.execute(
            "UPDATE sjm_ops.cases SET due_at='2027-01-15 23:59:00-05'"
        )
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_official_listing_evidence_v1 SET description_excerpt='Deadline: 2027-01-15'"
        )
        self.assertEqual(self.gate(), ("SOURCE_READY_FOR_FILTER_ONLY", True, False))

    def test_official_listing_ambiguous_numeric_date_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_official_listing_evidence_v1 SET description_excerpt='Deadline: 04/05/2027'"
        )
        self.assertEqual(self.gate(), ("AMBIGUOUS_DEADLINE", True, False))

    def test_due_at_and_official_labeled_date_conflict_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_official_listing_evidence_v1 SET description_excerpt='Deadline: 2027-01-15'"
        )
        self.assertEqual(self.gate(), ("CONFLICTING_DEADLINES", True, False))

    def test_official_listing_invalid_calendar_date_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_official_listing_evidence_v1 SET description_excerpt='Deadline: 2027-02-30'"
        )
        self.assertEqual(self.gate(), ("INVALID_DEADLINE", True, False))

    def test_expired_deadline_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.cases SET due_at=now()-interval '1 day'"
        )
        self.assertEqual(self.gate(), ("EXPIRED_DEADLINE", True, False))

    def test_contradictory_deadlines_fail_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.cases SET evidence='fecha límite 2026-12-20; fecha de cierre 22 de diciembre de 2026'"
        )
        self.assertEqual(self.gate(), ("CONFLICTING_DEADLINES", True, False))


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

        """, prepare=False)

        migration_path = (
            Path(__file__).resolve().parent
            / "migrations"
            / "20261210_rev240_chat5_validity_requirements.sql"
        )
        migration_sql = migration_path.read_text(encoding="utf-8")
        start = migration_sql.index(
            "CREATE OR REPLACE VIEW sjm_ops.radar_mundial_source_preflight_v1"
        )
        end_marker = (
            ";\n\nCREATE OR REPLACE VIEW "
            "sjm_ops.radar_mundial_preparation_packet_v1"
        )
        end = migration_sql.index(end_marker, start) + 1
        cls.preflight_ddl = migration_sql[start:end]
        cls.conn.execute(cls.preflight_ddl, prepare=False)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def setUp(self):
        self.conn.execute("TRUNCATE sjm_ops.cases CASCADE")
        self.conn.execute("TRUNCATE sjm_ops.public_job_site_allowlist CASCADE")
        self.conn.execute("TRUNCATE sjm_ops.radar_mundial_official_listing_evidence_v1")
        self.conn.execute("TRUNCATE sjm_ops.radar_mundial_public_requirements_v1")
        self.conn.execute("TRUNCATE sjm_ops.browser_jobs CASCADE")
        self.conn.execute("TRUNCATE sjm_ops.radar_mundial_api_form_evidence_v1 RESTART IDENTITY")

        now = self.conn.execute("SELECT now()").fetchone()[0]
        observed = now - timedelta(minutes=1)
        valid_through = now + timedelta(hours=1)
        summary = {
            "workflow_schema": "sjm-own-executor-workflow-v1",
            "final_url": OFFICIAL_URL,
            "http_status": 200,
            "passed": True,
            "submitted": False,
            "challenge_detected": False,
            "application_form_visible": True,
            "automatic_submission_enabled": False,
            "full_form_readiness": {
                "metadata_complete": True,
                "full_form_verified": True,
                "missing_required_count": 0,
                "unidentified_required_count": 0,
            },
        }
        schema = {
            "questions": [
                {"label": "Full name", "required": True},
                {"label": "LinkedIn profile", "required": False},
            ]
        }

        self.conn.execute(
            """
            INSERT INTO sjm_ops.cases
                (case_key,source_url,project_key,lane,due_at,evidence)
            VALUES (%s,%s,'commercial','radar',%s,'synthetic current deadline')
            """,
            (CASE_KEY, OFFICIAL_URL, now + timedelta(days=5)),
        )
        self.conn.execute(
            "INSERT INTO sjm_ops.public_job_site_allowlist(url,enabled) VALUES (%s,true)",
            (OFFICIAL_URL,),
        )
        self.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_official_listing_evidence_v1
                (case_key,official_url,last_observed)
            VALUES (%s,%s,%s)
            """,
            (CASE_KEY, OFFICIAL_URL, observed),
        )
        self.conn.execute(
            """
            INSERT INTO sjm_ops.browser_jobs
                (id,state,operation,target_url,completed_at,response_summary)
            VALUES (4685,'done','inspect',%s,%s,%s::jsonb)
            """,
            (OFFICIAL_URL, observed, Jsonb(summary)),
        )
        self.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_public_requirements_v1
                (case_key,browser_job_id,official_url,observed_at,valid_through)
            VALUES (%s,4685,%s,%s,%s)
            """,
            (CASE_KEY, OFFICIAL_URL, observed, valid_through),
        )
        self.conn.execute(
            """
            INSERT INTO sjm_ops.radar_mundial_api_form_evidence_v1
                (case_key,official_url,api_url,job_id,observed_at,state,
                 http_status,evidence_digest,returned_url,question_count,
                 required_count,public_schema)
            VALUES (%s,%s,%s,'999001',%s,'captured',200,'synthetic-digest',
                    %s,2,1,%s::jsonb)
            """,
            (
                CASE_KEY,
                OFFICIAL_URL,
                API_URL,
                observed,
                RETURNED_URL,
                Jsonb(schema),
            ),
        )

    def gate(self):
        return self.conn.execute(
            """
            SELECT gate_status,filter_only,authorizes_submission
            FROM sjm_ops.radar_mundial_source_preflight_v1
            WHERE case_key=%s
            """,
            (CASE_KEY,),
        ).fetchone()

    def test_complete_source_passes_filter_only_without_authorizing_submission(self):
        self.assertEqual(self.gate(), ("SOURCE_READY_FOR_FILTER_ONLY", True, False))

    def test_incomplete_browser_metadata_blocks_preparation_gate(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.browser_jobs
            SET response_summary=jsonb_set(
                response_summary,
                '{full_form_readiness}',
                '{"metadata_complete":false,"full_form_verified":false,
                  "missing_required_count":1,"unidentified_required_count":1}'::jsonb
            )
            WHERE id=4685
            """
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_api_job_id_mismatch_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET job_id='999002'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_required_count_mismatch_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET required_count=2"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_stale_official_listing_fails_closed(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.radar_mundial_official_listing_evidence_v1
            SET last_observed=now()-interval '49 hours'
            """
        )
        self.assertEqual(self.gate(), ("OFFICIAL_LISTING_MISSING_OR_STALE", True, False))

    def test_stale_browser_requirements_fail_closed(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.radar_mundial_public_requirements_v1
            SET valid_through=now()-interval '1 minute'
            """
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_unallowlisted_official_site_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.public_job_site_allowlist SET enabled=false"
        )
        self.assertEqual(self.gate(), ("OFFICIAL_SITE_NOT_ALLOWLISTED", True, False))

    def test_browser_final_url_mismatch_fails_closed(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.browser_jobs
            SET response_summary=jsonb_set(
                response_summary,'{final_url}',
                to_jsonb('https://job-boards.eu.greenhouse.io/agency/jobs/999002'::text)
            )
            WHERE id=4685
            """
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_browser_submitted_true_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.browser_jobs SET response_summary=jsonb_set(response_summary,'{submitted}','true'::jsonb) WHERE id=4685"
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_browser_challenge_detected_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.browser_jobs SET response_summary=jsonb_set(response_summary,'{challenge_detected}','true'::jsonb) WHERE id=4685"
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_browser_automatic_submission_enabled_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.browser_jobs SET response_summary=jsonb_set(response_summary,'{automatic_submission_enabled}','true'::jsonb) WHERE id=4685"
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_browser_job_not_done_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.browser_jobs SET state='failed' WHERE id=4685"
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_browser_operation_not_inspect_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.browser_jobs SET operation='submit' WHERE id=4685"
        )
        self.assertEqual(self.gate(), ("PUBLIC_FORM_REQUIREMENTS_MISSING_OR_STALE", True, False))

    def test_api_question_count_mismatch_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET question_count=3"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_returned_url_path_mismatch_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET returned_url='https://job-boards.eu.greenhouse.io/agency/jobs/999002'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_returned_url_foreign_host_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET returned_url='https://evil.example/agency/jobs/999001'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_returned_url_greenhouse_host_alias_is_allowed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET returned_url='https://job-boards.greenhouse.io/agency/jobs/999001'"
        )
        self.assertEqual(self.gate(), ("SOURCE_READY_FOR_FILTER_ONLY", True, False))

    def test_api_endpoint_foreign_host_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET api_url='https://evil.example/v1/boards/agency/jobs/999001?questions=true'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_endpoint_board_slug_mismatch_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET api_url='https://boards-api.greenhouse.io/v1/boards/other/jobs/999001?questions=true'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_endpoint_host_suffix_spoof_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET api_url='https://boards-api.greenhouse.io.evil.example/v1/boards/agency/jobs/999001?questions=true'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_returned_url_host_suffix_spoof_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET returned_url='https://job-boards.eu.greenhouse.io.evil.example/agency/jobs/999001'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_malformed_fields_array_fails_closed(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.radar_mundial_api_form_evidence_v1
            SET public_schema=jsonb_set(
                public_schema,'{questions,0,fields}','"not-an-array"'::jsonb,true
            )
            """
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_stale_evidence_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET observed_at=now()-interval '25 hours'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_timeout_without_returned_url_fails_closed(self):
        self.conn.execute(
            """
            UPDATE sjm_ops.radar_mundial_api_form_evidence_v1
            SET state='timeout', http_status=NULL, observed_at=NULL,
                returned_url=NULL, evidence_digest=NULL,
                question_count=NULL, required_count=NULL
            """
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_missing_digest_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET evidence_digest=''"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_api_insecure_url_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.radar_mundial_api_form_evidence_v1 SET api_url='http://boards-api.greenhouse.io/v1/boards/agency/jobs/999001?questions=true'"
        )
        self.assertEqual(self.gate(), ("API_FORM_SCHEMA_MISSING_OR_STALE", True, False))

    def test_expired_deadline_fails_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.cases SET due_at=now()-interval '1 day'"
        )
        self.assertEqual(self.gate(), ("EXPIRED_DEADLINE", True, False))

    def test_contradictory_deadlines_fail_closed(self):
        self.conn.execute(
            "UPDATE sjm_ops.cases SET evidence='CONFLICTING_DATES synthetic fixture'"
        )
        self.assertEqual(self.gate(), ("CONFLICTING_DEADLINES", True, False))


if __name__ == "__main__":
    unittest.main(verbosity=2)
