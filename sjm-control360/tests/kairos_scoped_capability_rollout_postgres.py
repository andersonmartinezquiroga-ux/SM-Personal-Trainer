#!/usr/bin/env python3
"""Apply/test the additive KAIRÓS rollout and its rollback on disposable PostgreSQL 17."""
from __future__ import annotations

import hashlib
import json
import pathlib
import traceback
import uuid
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg.rows import dict_row

ROOT = pathlib.Path(__file__).resolve().parents[2]
CANDIDATE = ROOT / "sjm-control360/sql/candidates/20261210_kairos_scoped_capability_rollout.sql"
ROLLBACK = ROOT / "sjm-control360/sql/rollback/20261210_kairos_scoped_capability_rollout_rollback.sql"
REPORT = ROOT / "sjm-control360/evidence/kairos-scoped-capability-rollout.json"
DB = "sjm_kairos_scoped_rollout"
ROLES = ("authenticated", "anon")

USERS = {
    "owner": uuid.UUID("11000000-0000-4000-8000-000000000001"),
    "alerts": uuid.UUID("22000000-0000-4000-8000-000000000002"),
    "radar_viewer": uuid.UUID("33000000-0000-4000-8000-000000000003"),
    "radar_operator": uuid.UUID("44000000-0000-4000-8000-000000000004"),
    "none": uuid.UUID("55000000-0000-4000-8000-000000000005"),
    "expired": uuid.UUID("66000000-0000-4000-8000-000000000006"),
    "revoked": uuid.UUID("77000000-0000-4000-8000-000000000007"),
    "unconfirmed": uuid.UUID("88000000-0000-4000-8000-000000000008"),
    "anonymous": uuid.UUID("99000000-0000-4000-8000-000000000009"),
}
SESSIONS = {
    key: uuid.UUID(int=(0xA1000000000040008000000000000000 + i))
    for i, key in enumerate(USERS, start=1)
}

checks: list[dict] = []
failure = None
admin = conn = None
roles_created: list[str] = []
database_created = False
database_dropped = False

def check(name: str, passed: bool, detail=None):
    checks.append({"name": name, "passed": bool(passed), "detail": detail})
    if not passed:
        raise AssertionError(f"{name}: {detail}")

def call_as(user_key: str, sql: str, params=(), *, session_override=None,
            claim_overrides=None, user_metadata=None):
    with psycopg.connect(dbname=DB, autocommit=True, row_factory=dict_row) as c:
        with c.transaction():
            c.execute("SET LOCAL ROLE authenticated")
            uid = str(USERS[user_key])
            sid = str(session_override or SESSIONS[user_key])
            claims = {
                "sub": uid,
                "role": "authenticated",
                "session_id": sid,
                "is_anonymous": False,
            }
            if claim_overrides:
                claims.update(claim_overrides)
            if user_metadata is not None:
                claims["user_metadata"] = user_metadata
            c.execute("SELECT pg_catalog.set_config('request.jwt.claim.sub',%s,true)", (uid,))
            c.execute("SELECT pg_catalog.set_config('request.jwt.claims',%s,true)", (json.dumps(claims),))
            row = c.execute(sql, params).fetchone()
            return None if row is None else next(iter(row.values()))

def expect_denied(user_key: str, sql: str, params=(), **kwargs):
    try:
        call_as(user_key, sql, params, **kwargs)
        return False
    except psycopg.Error:
        return True

def create_legacy_fixture(c):
    c.execute("CREATE SCHEMA extensions")
    c.execute("CREATE EXTENSION pgcrypto WITH SCHEMA extensions")
    c.execute("CREATE SCHEMA auth AUTHORIZATION postgres")
    c.execute("CREATE SCHEMA sjm_ops AUTHORIZATION postgres")
    c.execute("REVOKE ALL ON SCHEMA sjm_ops FROM PUBLIC,anon,authenticated")
    c.execute("""
      CREATE TABLE auth.users(
        id uuid PRIMARY KEY,
        email varchar(255),
        email_confirmed_at timestamptz,
        is_anonymous boolean NOT NULL DEFAULT false,
        banned_until timestamptz,
        deleted_at timestamptz
      )
    """)
    c.execute("""
      CREATE TABLE auth.sessions(
        id uuid PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES auth.users(id),
        not_after timestamptz
      )
    """)
    c.execute("""
      CREATE FUNCTION auth.uid() RETURNS uuid
      LANGUAGE sql STABLE SET search_path TO ''
      AS $function$
        SELECT NULLIF(pg_catalog.current_setting('request.jwt.claim.sub',true),'')::uuid
      $function$
    """)
    c.execute("""
      CREATE FUNCTION auth.jwt() RETURNS jsonb
      LANGUAGE sql STABLE SET search_path TO ''
      AS $function$
        SELECT COALESCE(
          NULLIF(pg_catalog.current_setting('request.jwt.claims',true),'')::jsonb,
          '{}'::jsonb
        )
      $function$
    """)
    c.execute("GRANT USAGE ON SCHEMA auth TO authenticated")
    c.execute("GRANT EXECUTE ON FUNCTION auth.uid() TO authenticated")
    c.execute("GRANT EXECUTE ON FUNCTION auth.jwt() TO authenticated")
    c.execute("GRANT USAGE ON SCHEMA public TO anon,authenticated")

    c.execute("""
      CREATE TABLE sjm_ops.kairos_mentor_allowed_v1(
        email_sha256 text PRIMARY KEY CHECK(length(email_sha256)=64),
        created_at timestamptz NOT NULL DEFAULT pg_catalog.now()
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.kairos_ui_seen_v1(
        titular uuid NOT NULL,
        evento text NOT NULL,
        fecha timestamptz DEFAULT pg_catalog.now(),
        PRIMARY KEY(titular,evento)
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.c360_news_reviewed_message_v1(
        gmail_id text PRIMARY KEY,
        event_key text NOT NULL,
        classification text NOT NULL CHECK(classification IN
          ('irrelevant','non_material','material','priority','duplicate')),
        reviewed_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
        evidence_note text NOT NULL,
        alert_state text NOT NULL DEFAULT 'not_required' CHECK(alert_state IN
          ('not_required','pending','reported','owner_seen','resolved','expired')),
        kairos_empresa text,
        kairos_resultado text,
        kairos_accion text,
        kairos_fecha timestamptz,
        kairos_vence timestamptz
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.mando18(
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        radar integer NOT NULL CHECK(radar BETWEEN 1 AND 18),
        tarea text NOT NULL CHECK(tarea IN
          ('siga','pendientes','seguimiento','depurar','reparar','buscar')),
        creado timestamptz DEFAULT pg_catalog.now(),
        evidencia text,
        finalizado timestamptz
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.mando18_modo(
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        pausa boolean NOT NULL,
        titular uuid NOT NULL,
        fecha timestamptz NOT NULL DEFAULT pg_catalog.now()
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.mando18_permisos(
        caso text, nombre text, cargo text, detalle text, enlace text,
        version text, decision text, fecha timestamptz
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.radar_fixture(
        radar_id smallint PRIMARY KEY,
        mission text NOT NULL,
        execution_state text NOT NULL,
        revision bigint NOT NULL,
        created_at timestamptz NOT NULL,
        summary jsonb NOT NULL,
        blockers text NOT NULL,
        next_action text NOT NULL
      )
    """)
    c.execute("""
      CREATE VIEW sjm_ops.c360_radar_resume_latest_v1 AS
      SELECT radar_id,mission,execution_state,revision,created_at,
             summary,blockers,next_action
      FROM sjm_ops.radar_fixture
    """)
    c.execute("""
      CREATE TABLE public.sjm_kairos_phone_devices_v1(
        device_id uuid PRIMARY KEY,
        owner_id uuid NOT NULL,
        enabled boolean NOT NULL
      )
    """)

    for table in (
      "kairos_mentor_allowed_v1","kairos_ui_seen_v1","c360_news_reviewed_message_v1"
    ):
        c.execute(f"ALTER TABLE sjm_ops.{table} ENABLE ROW LEVEL SECURITY")
        c.execute(f"REVOKE ALL ON TABLE sjm_ops.{table} FROM PUBLIC,anon,authenticated")

    # Synthetic legacy functions preserve the live single-owner allowlist gate.
    c.execute("""
      CREATE FUNCTION public.sjm_c360_mobile_read_v1()
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE u uuid:=auth.uid(); sid text:=auth.jwt()->>'session_id';
      BEGIN
        IF u IS NULL OR COALESCE(auth.jwt()->>'role','')<>'authenticated'
          OR sid IS NULL
          OR NOT EXISTS(SELECT 1 FROM auth.sessions s WHERE s.user_id=u AND s.id::text=sid
                         AND (s.not_after IS NULL OR s.not_after>pg_catalog.now()))
          OR NOT EXISTS(SELECT 1 FROM auth.users x JOIN sjm_ops.kairos_mentor_allowed_v1 a
             ON a.email_sha256=pg_catalog.encode(
               extensions.digest(pg_catalog.lower(pg_catalog.btrim(x.email)),'sha256'),'hex')
             WHERE x.id=u AND x.email_confirmed_at IS NOT NULL)
        THEN RAISE EXCEPTION 'Legacy owner required' USING ERRCODE='42501'; END IF;
        RETURN pg_catalog.jsonb_build_object('scope','legacy_owner');
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_c360_good_news_v1()
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      BEGIN
        PERFORM public.sjm_c360_mobile_read_v1();
        RETURN pg_catalog.jsonb_build_object('legacy_owner',true);
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_kairos_owner_siga_v1(p_command text)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      BEGIN
        PERFORM public.sjm_c360_mobile_read_v1();
        RETURN pg_catalog.jsonb_build_object('ok',true,'command',p_command);
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_kairos_ui_alert_v1(visto text DEFAULT NULL)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      BEGIN
        PERFORM public.sjm_c360_mobile_read_v1();
        RETURN '[]'::jsonb;
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_mando18(t text,n integer)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE v jsonb;
      BEGIN
        v:=public.sjm_c360_mobile_read_v1();
        RETURN v||pg_catalog.jsonb_build_object('global_queue',true,'radar',n,'task',t);
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_mando18_v2(t text,n integer)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      BEGIN
        RETURN public.sjm_mando18(t,n);
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_mando18_v3(t text,n integer,v text DEFAULT NULL)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      BEGIN
        RETURN public.sjm_mando18_v2(t,n);
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_c360_owner_panel_snapshot_v1()
      RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path TO 'pg_catalog'
      AS $function$
      BEGIN
        RETURN public.sjm_c360_mobile_read_v1();
      END;
      $function$
    """)
    for signature in (
      "public.sjm_c360_mobile_read_v1()",
      "public.sjm_c360_good_news_v1()",
      "public.sjm_kairos_owner_siga_v1(text)",
      "public.sjm_kairos_ui_alert_v1(text)",
      "public.sjm_mando18(text,integer)",
      "public.sjm_mando18_v2(text,integer)",
      "public.sjm_mando18_v3(text,integer,text)",
      "public.sjm_c360_owner_panel_snapshot_v1()",
    ):
        c.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,anon")
        c.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO authenticated")

    now=datetime.now(timezone.utc)
    emails={
      "owner":"owner@example.invalid",
      "alerts":"alerts@example.invalid",
      "radar_viewer":"radar-viewer@example.invalid",
      "radar_operator":"radar-operator@example.invalid",
      "none":"no-access@example.invalid",
      "expired":"expired@example.invalid",
      "revoked":"revoked@example.invalid",
      "unconfirmed":"unconfirmed@example.invalid",
      "anonymous":"anonymous@example.invalid",
    }
    for key,email in emails.items():
        confirmed=None if key=="unconfirmed" else now
        anonymous=(key=="anonymous")
        c.execute("""
          INSERT INTO auth.users(id,email,email_confirmed_at,is_anonymous)
          VALUES(%s,%s,%s,%s)
        """,(USERS[key],email,confirmed,anonymous))
        c.execute("""
          INSERT INTO auth.sessions(id,user_id,not_after)
          VALUES(%s,%s,%s)
        """,(SESSIONS[key],USERS[key],now+timedelta(days=1)))

    digest=hashlib.sha256(emails["owner"].strip().lower().encode()).hexdigest()
    c.execute("INSERT INTO sjm_ops.kairos_mentor_allowed_v1(email_sha256) VALUES(%s)",(digest,))
    c.execute("""
      INSERT INTO public.sjm_kairos_phone_devices_v1(device_id,owner_id,enabled)
      VALUES(%s,%s,true)
    """,(uuid.UUID("abcdefab-cdef-4abc-8def-abcdefabcdef"),USERS["owner"]))

    c.execute("""
      INSERT INTO sjm_ops.radar_fixture VALUES
       (7,'Radar siete','active',7,%s,'{"synthetic":true}'::jsonb,'none','review fixture'),
       (8,'Radar ocho','active',8,%s,'{"synthetic":true}'::jsonb,'none','review fixture')
    """,(now,now))
    c.execute("""
      INSERT INTO sjm_ops.mando18(radar,tarea) VALUES(7,'buscar'),(8,'depurar')
    """)
    c.execute("""
      INSERT INTO sjm_ops.c360_news_reviewed_message_v1
        (gmail_id,event_key,classification,evidence_note,alert_state,kairos_empresa,kairos_vence)
      VALUES
        ('aabbcc001','priority:active','priority','synthetic','pending','Synthetic company',%s),
        ('aabbcc002','priority:legacy-seen','priority','synthetic','owner_seen','Synthetic company',%s),
        ('aabbcc003','priority:expired','priority','synthetic','pending','Synthetic company',%s),
        ('aabbcc004','not-priority','irrelevant','synthetic','pending','Synthetic company',%s)
    """,(now+timedelta(days=1),now+timedelta(days=1),now-timedelta(hours=1),now+timedelta(days=1)))

def owner_legacy_hash(c):
    return c.execute("""
      SELECT md5(p.prosrc) AS body_hash,p.proconfig,p.proacl::text AS acl
      FROM pg_catalog.pg_proc p
      WHERE p.oid=ANY(ARRAY[
        'public.sjm_c360_mobile_read_v1()'::regprocedure,
        'public.sjm_c360_good_news_v1()'::regprocedure,
        'public.sjm_kairos_owner_siga_v1(text)'::regprocedure,
        'public.sjm_kairos_ui_alert_v1(text)'::regprocedure,
        'public.sjm_mando18(text,integer)'::regprocedure,
        'public.sjm_mando18_v2(text,integer)'::regprocedure,
        'public.sjm_mando18_v3(text,integer,text)'::regprocedure,
        'public.sjm_c360_owner_panel_snapshot_v1()'::regprocedure
      ])
      ORDER BY p.oid
    """).fetchall()

try:
    admin=psycopg.connect(dbname="postgres",autocommit=True,row_factory=dict_row)
    existing=admin.execute("""
      SELECT rolname FROM pg_catalog.pg_roles WHERE rolname=ANY(%s)
    """,(list(ROLES),)).fetchall()
    check("ephemeral API roles absent before fixture setup",not existing,existing)
    for role in ROLES:
        admin.execute(f"CREATE ROLE {role} NOLOGIN")
        roles_created.append(role)

    admin.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
    admin.execute(f"CREATE DATABASE {DB} TEMPLATE template0")
    database_created=True
    conn=psycopg.connect(dbname=DB,autocommit=True,row_factory=dict_row)
    create_legacy_fixture(conn)

    check("fixture runs PostgreSQL 17",
          conn.execute("SELECT current_setting('server_version_num')::int/10000 AS v").fetchone()["v"]==17)
    check("fixture has exactly one legacy allowlisted owner and one matching enabled device",
          conn.execute("""
            SELECT
              (SELECT count(*) FROM sjm_ops.kairos_mentor_allowed_v1)=1
              AND (SELECT count(DISTINCT owner_id) FROM public.sjm_kairos_phone_devices_v1 WHERE enabled)=1
              AND EXISTS(
                SELECT 1 FROM auth.users u
                JOIN sjm_ops.kairos_mentor_allowed_v1 a
                 ON a.email_sha256=pg_catalog.encode(extensions.digest(
                   pg_catalog.lower(pg_catalog.btrim(u.email)),'sha256'),'hex')
                JOIN public.sjm_kairos_phone_devices_v1 d ON d.owner_id=u.id AND d.enabled
                WHERE u.email_confirmed_at IS NOT NULL
              ) AS ok
          """).fetchone()["ok"])
    legacy_before=owner_legacy_hash(conn)

    check("candidate SQL exists",CANDIDATE.is_file(),str(CANDIDATE))
    check("rollback SQL exists",ROLLBACK.is_file(),str(ROLLBACK))
    candidate_sql=CANDIDATE.read_text(encoding="utf-8")
    rollback_sql=ROLLBACK.read_text(encoding="utf-8")
    conn.execute(candidate_sql)

    owner_caps=conn.execute("""
      SELECT count(*) AS n FROM sjm_ops.kairos_principal_capabilities_v1
      WHERE user_id=%s AND revoked_at IS NULL AND expires_at IS NULL
    """,(USERS["owner"],)).fetchone()["n"]
    check("migration seeds exactly 64 non-expiring owner capabilities",owner_caps==64,owner_caps)

    owner_access=call_as("owner","SELECT public.sjm_kairos_my_access_v1()")
    check("self-access endpoint reports only the authenticated owner's 64 capabilities and 18 radar scopes",
      owner_access["authorized"] is True and owner_access["is_owner"] is True
      and len(owner_access["capabilities"])==64 and len(owner_access["radars"])==18,
      {"is_owner":owner_access["is_owner"],"capabilities":len(owner_access["capabilities"]),
       "radars":owner_access["radars"]})
    check("account without capabilities cannot discover an authorized profile",
      expect_denied("none","SELECT public.sjm_kairos_my_access_v1()"))

    tables=conn.execute("""
      SELECT count(*) AS n FROM pg_catalog.pg_class c
      WHERE c.oid IN (
        'sjm_ops.kairos_principal_capabilities_v1'::regclass,
        'sjm_ops.kairos_access_audit_v1'::regclass,
        'sjm_ops.kairos_queue_requests_v1'::regclass
      ) AND c.relrowsecurity AND c.relowner='postgres'::pg_catalog.regrole
        AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid=c.oid)
    """).fetchone()["n"]
    check("all three new private tables are postgres-owned with RLS and no policies",tables==3,tables)

    alerts_grant=call_as("owner",
      "SELECT public.sjm_kairos_access_admin_email_v1(%s,'alerts_viewer',NULL,'grant',NULL)",
      ("alerts@example.invalid",))
    check("owner can grant alerts_viewer by confirmed email with default 90-day expiry",
      alerts_grant["changed_count"]==2
      and alerts_grant["expires_at"] is not None
      and datetime.fromisoformat(alerts_grant["expires_at"].replace("Z","+00:00"))<=datetime.now(timezone.utc)+timedelta(days=90),
      alerts_grant)

    alerts_access=call_as("alerts","SELECT public.sjm_kairos_my_access_v1()")
    check("limited account can discover only its own alert capability",
      alerts_access["authorized"] is True and alerts_access["is_owner"] is False
      and alerts_access["can_read_alerts"] is True and alerts_access["radars"]==[],
      alerts_access)
    alert_rows=call_as("alerts","SELECT public.sjm_kairos_ui_alert_v2(NULL)")
    check("alerts_viewer reads only the priority alert feed",
      len(alert_rows)==2 and all(x["id"] not in ("aabbcc003","aabbcc004") for x in alert_rows),alert_rows)
    ack_rows=call_as("alerts","SELECT public.sjm_kairos_ui_alert_v2(%s)",("aabbcc001",))
    owner_rows=call_as("owner","SELECT public.sjm_kairos_ui_alert_v2(NULL)")
    active_for_owner=next(x for x in owner_rows if x["id"]=="aabbcc001")
    shared_state=conn.execute("""
      SELECT alert_state FROM sjm_ops.c360_news_reviewed_message_v1 WHERE gmail_id='aabbcc001'
    """).fetchone()["alert_state"]
    check("alert acknowledgement is per-user and never mutates shared alert_state",
      next(x for x in ack_rows if x["id"]=="aabbcc001")["visto"] is True
      and active_for_owner["visto"] is False
      and shared_state=="pending",
      {"acknowledged_user":next(x for x in ack_rows if x["id"]=="aabbcc001"),
       "owner_view":active_for_owner,"shared_state":shared_state})
    check("expired alert cannot be newly acknowledged",
      expect_denied("alerts","SELECT public.sjm_kairos_ui_alert_v2(%s)",("aabbcc003",)))
    check("legacy global alert RPC remains owner-only and unchanged",
      expect_denied("alerts","SELECT public.sjm_kairos_ui_alert_v1(NULL)")
      and call_as("owner","SELECT public.sjm_kairos_ui_alert_v1(NULL)") is not None)

    viewer_grant=call_as("owner",
      "SELECT public.sjm_kairos_access_admin_v1(%s,'radar_viewer',7::smallint,'grant',NULL)",
      (USERS["radar_viewer"],))
    radar7=call_as("radar_viewer","SELECT public.sjm_kairos_radar_read_v1(7::smallint)")
    check("radar_viewer reads only its assigned radar 7",
      viewer_grant["changed_count"]==1 and radar7["radar_id"]==7 and radar7["mission"]=="Radar siete",
      radar7)
    check("radar_viewer is denied radar 8 and queue access",
      expect_denied("radar_viewer","SELECT public.sjm_kairos_radar_read_v1(8::smallint)")
      and expect_denied("radar_viewer","SELECT public.sjm_kairos_queue_read_v1(7::smallint)"))

    operator_grant=call_as("owner",
      "SELECT public.sjm_kairos_access_admin_v1(%s,'radar_operator',7::smallint,'grant',NULL)",
      (USERS["radar_operator"],))
    queue7=call_as("radar_operator","SELECT public.sjm_kairos_queue_read_v1(7::smallint)")
    check("radar_operator reads only the assigned radar queue",
      operator_grant["changed_count"]==3 and len(queue7)==1 and queue7[0]["task"]=="buscar",
      queue7)
    check("radar_operator cannot read another radar or scope zero",
      expect_denied("radar_operator","SELECT public.sjm_kairos_queue_read_v1(8::smallint)")
      and expect_denied("radar_operator","SELECT public.sjm_kairos_queue_read_v1(0::smallint)"))

    queue_before=conn.execute("SELECT count(*) AS n FROM sjm_ops.mando18").fetchone()["n"]
    request=call_as("radar_operator",
      "SELECT public.sjm_kairos_queue_request_v1(7::smallint,'buscar')")
    request_row=conn.execute("""
      SELECT requester_id,radar_id,task,state FROM sjm_ops.kairos_queue_requests_v1
      WHERE request_id=%s
    """,(request["request_id"],)).fetchone()
    queue_after=conn.execute("SELECT count(*) AS n FROM sjm_ops.mando18").fetchone()["n"]
    check("operator request is attributed to the authenticated user and pending review",
      request_row=={"requester_id":USERS["radar_operator"],"radar_id":7,
                    "task":"buscar","state":"pending_review"},request_row)
    check("operator request never dispatches or mutates the legacy global queue",
      request["dispatched"] is False and queue_before==queue_after,
      {"before":queue_before,"after":queue_after,"response":request})
    check("operator cannot request radar 8, radar 0, SIGA or NULL task",
      expect_denied("radar_operator","SELECT public.sjm_kairos_queue_request_v1(8::smallint,'buscar')")
      and expect_denied("radar_operator","SELECT public.sjm_kairos_queue_request_v1(0::smallint,'buscar')")
      and expect_denied("radar_operator","SELECT public.sjm_kairos_queue_request_v1(7::smallint,'siga')")
      and expect_denied("radar_operator","SELECT public.sjm_kairos_queue_request_v1(7::smallint,NULL)"))

    check("limited users cannot approve or reject requests or list the owner review queue",
      expect_denied("radar_operator",
        "SELECT public.sjm_kairos_queue_review_v1(%s,'approve')",(request["request_id"],))
      and expect_denied("radar_operator",
        "SELECT public.sjm_kairos_queue_requests_read_v1('pending_review')"))
    pending_requests=call_as("owner",
      "SELECT public.sjm_kairos_queue_requests_read_v1('pending_review')")
    check("owner can list pending requests with requester identity and exact radar scope",
      len(pending_requests)==1 and pending_requests[0]["request_id"]==request["request_id"]
      and pending_requests[0]["requester_id"]==str(USERS["radar_operator"])
      and pending_requests[0]["radar_id"]==7,
      pending_requests)
    reviewed=call_as("owner",
      "SELECT public.sjm_kairos_queue_review_v1(%s,'approve')",(request["request_id"],))
    check("owner review only marks manual-dispatch eligibility",
      reviewed["state"]=="approved_for_manual_dispatch" and reviewed["dispatched"] is False
      and conn.execute("SELECT count(*) AS n FROM sjm_ops.mando18").fetchone()["n"]==queue_before,
      reviewed)

    check("new profiles cannot call legacy global dashboard, queue or control RPCs",
      expect_denied("alerts","SELECT public.sjm_c360_mobile_read_v1()")
      and expect_denied("radar_operator","SELECT public.sjm_mando18('buscar',0)")
      and expect_denied("radar_operator","SELECT public.sjm_mando18_v2('leer',0)")
      and expect_denied("radar_operator","SELECT public.sjm_mando18_v3('pausar',0,NULL)")
      and expect_denied("radar_operator","SELECT public.sjm_kairos_owner_siga_v1('SIGA')")
      and expect_denied("alerts","SELECT public.sjm_c360_good_news_v1()")
      and expect_denied("radar_operator","SELECT public.sjm_c360_owner_panel_snapshot_v1()"))
    check("legacy global RPCs still work for the original owner",
      call_as("owner","SELECT public.sjm_c360_mobile_read_v1()")["scope"]=="legacy_owner"
      and call_as("owner","SELECT public.sjm_mando18('leer',0)")["global_queue"] is True)

    check("access admin cannot grant system_owner or privileged profiles",
      expect_denied("owner",
        "SELECT public.sjm_kairos_access_admin_v1(%s,'system_owner',NULL,'grant',NULL)",
        (USERS["none"],)))
    check("access admin rejects self-management and unconfirmed target",
      expect_denied("owner",
        "SELECT public.sjm_kairos_access_admin_v1(%s,'alerts_viewer',NULL,'grant',NULL)",
        (USERS["owner"],))
      and expect_denied("owner",
        "SELECT public.sjm_kairos_access_admin_v1(%s,'alerts_viewer',NULL,'grant',NULL)",
        (USERS["unconfirmed"],)))
    check("access admin rejects overlong delegated expiry and non-owner changes",
      expect_denied("owner",
        "SELECT public.sjm_kairos_access_admin_v1(%s,'alerts_viewer',NULL,'grant',%s)",
        (USERS["none"],datetime.now(timezone.utc)+timedelta(days=91)))
      and expect_denied("radar_operator",
        "SELECT public.sjm_kairos_access_admin_v1(%s,'alerts_viewer',NULL,'grant',NULL)",
        (USERS["none"],)))
    check("email delegation rejects unknown targets and non-owner callers",
      expect_denied("owner",
        "SELECT public.sjm_kairos_access_admin_email_v1(%s,'alerts_viewer',NULL,'grant',NULL)",
        ("unknown@example.invalid",))
      and expect_denied("radar_operator",
        "SELECT public.sjm_kairos_access_admin_email_v1(%s,'alerts_viewer',NULL,'grant',NULL)",
        ("none@example.invalid",)))

    # Add intentionally invalid grant rows as postgres to verify fail-closed checks.
    now=datetime.now(timezone.utc)
    for key,revoked_at,expires_at in (
      ("expired",None,now-timedelta(days=1)),
      ("revoked",now,None),
      ("unconfirmed",None,None),
      ("anonymous",None,None),
    ):
      conn.execute("""
        INSERT INTO sjm_ops.kairos_principal_capabilities_v1(
          user_id,capability,radar_scope,granted_by,granted_at,expires_at,revoked_at
        ) VALUES(%s,'radars.read',7,%s,%s,%s,%s)
      """,(USERS[key],USERS["owner"],now-timedelta(days=3),expires_at,revoked_at))

    check("expired, revoked, unconfirmed and anonymous principals fail closed",
      expect_denied("expired","SELECT public.sjm_kairos_radar_read_v1(7::smallint)")
      and expect_denied("revoked","SELECT public.sjm_kairos_radar_read_v1(7::smallint)")
      and expect_denied("unconfirmed","SELECT public.sjm_kairos_radar_read_v1(7::smallint)")
      and expect_denied("anonymous","SELECT public.sjm_kairos_radar_read_v1(7::smallint)"))
    check("missing or mismatched session is rejected",
      expect_denied("radar_viewer","SELECT public.sjm_kairos_radar_read_v1(7::smallint)",
                    session_override=uuid.uuid4()))
    check("client user_metadata role spoof cannot elevate privileges",
      expect_denied("none","SELECT public.sjm_kairos_ui_alert_v2(NULL)",
                    user_metadata={"role":"system_owner"})
      and expect_denied("none","SELECT public.sjm_mando18('pausar',0)",
                        user_metadata={"role":"system_owner"}))

    acl=conn.execute("""
      SELECT
        pg_catalog.has_schema_privilege('authenticated','sjm_ops','USAGE') AS auth_schema,
        pg_catalog.has_schema_privilege('anon','sjm_ops','USAGE') AS anon_schema,
        pg_catalog.has_function_privilege('authenticated','sjm_ops.kairos_authorize_v1(text,smallint)','EXECUTE') AS auth_helper,
        pg_catalog.has_function_privilege('anon','public.sjm_kairos_ui_alert_v2(text)','EXECUTE') AS anon_alert,
        pg_catalog.has_function_privilege('authenticated','public.sjm_kairos_ui_alert_v2(text)','EXECUTE') AS auth_alert,
        pg_catalog.has_function_privilege('anon','public.sjm_kairos_my_access_v1()','EXECUTE') AS anon_access,
        pg_catalog.has_function_privilege('authenticated','public.sjm_kairos_my_access_v1()','EXECUTE') AS auth_access,
        pg_catalog.has_function_privilege('anon','public.sjm_kairos_queue_requests_read_v1(text)','EXECUTE') AS anon_review_list,
        pg_catalog.has_function_privilege('anon','public.sjm_kairos_access_admin_email_v1(text,text,smallint,text,timestamptz)','EXECUTE') AS anon_email_admin,
        pg_catalog.has_table_privilege('authenticated','sjm_ops.kairos_principal_capabilities_v1','SELECT') AS auth_caps_table
    """).fetchone()
    check("private helper and capability table are not directly accessible",
      acl["auth_schema"] is False and acl["anon_schema"] is False
      and acl["auth_helper"] is False and acl["auth_caps_table"] is False
      and expect_denied("radar_operator",
        "SELECT count(*) FROM sjm_ops.kairos_principal_capabilities_v1"),acl)
    check("new scoped and administration RPCs are authenticated-only, not anon",
      acl["anon_alert"] is False and acl["auth_alert"] is True
      and acl["anon_access"] is False and acl["auth_access"] is True
      and acl["anon_review_list"] is False and acl["anon_email_admin"] is False,acl)

    legacy_after=owner_legacy_hash(conn)
    check("all eight legacy owner RPC bodies, search paths and ACLs remain unchanged",
      legacy_before==legacy_after,{"before":legacy_before,"after":legacy_after})

    # Prove revocation works before rollback, then prove the rollback removes the
    # new API surface while retaining private history and the legacy owner path.
    revoked=call_as("owner",
      "SELECT public.sjm_kairos_access_admin_v1(%s,'radar_operator',7::smallint,'revoke',NULL)",
      (USERS["radar_operator"],))
    check("owner revocation immediately removes scoped radar and queue access",
      revoked["changed_count"]==3
      and expect_denied("radar_operator","SELECT public.sjm_kairos_radar_read_v1(7::smallint)")
      and expect_denied("radar_operator","SELECT public.sjm_kairos_queue_request_v1(7::smallint,'buscar')"),
      revoked)

    audit_before=conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_access_audit_v1").fetchone()["n"]
    request_before=conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_queue_requests_v1").fetchone()["n"]
    conn.execute(rollback_sql)
    check("rollback removes all new public RPCs and private helper",
      all(conn.execute("SELECT pg_catalog.to_regprocedure(%s) IS NULL AS missing",(sig,)).fetchone()["missing"]
          for sig in (
            "public.sjm_kairos_ui_alert_v2(text)",
            "public.sjm_kairos_radar_read_v1(smallint)",
            "public.sjm_kairos_queue_read_v1(smallint)",
            "public.sjm_kairos_queue_request_v1(smallint,text)",
            "public.sjm_kairos_queue_review_v1(uuid,text)",
            "public.sjm_kairos_access_admin_v1(uuid,text,smallint,text,timestamptz)",
            "public.sjm_kairos_my_access_v1()",
            "public.sjm_kairos_queue_requests_read_v1(text)",
            "public.sjm_kairos_access_admin_email_v1(text,text,smallint,text,timestamptz)",
            "sjm_ops.kairos_authorize_v1(text,smallint)"
          )))
    active_non_owner=conn.execute("""
      SELECT count(*) AS n FROM sjm_ops.kairos_principal_capabilities_v1
      WHERE user_id<>%s AND revoked_at IS NULL
    """,(USERS["owner"],)).fetchone()["n"]
    check("rollback revokes all non-owner capabilities",active_non_owner==0,active_non_owner)
    audit_after=conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_access_audit_v1").fetchone()["n"]
    request_after=conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_queue_requests_v1").fetchone()["n"]
    check("rollback preserves access audit and request history",
      audit_after>audit_before and request_after==request_before,
      {"audit_before":audit_before,"audit_after":audit_after,
       "requests_before":request_before,"requests_after":request_after})
    check("legacy owner dashboard remains usable after rollback",
      call_as("owner","SELECT public.sjm_c360_mobile_read_v1()")["scope"]=="legacy_owner")
    check("legacy global endpoints remain unchanged after rollback",
      legacy_before==owner_legacy_hash(conn))

    # Reapplication must reuse the preserved private tables without reactivating
    # any previously delegated non-owner principal.
    conn.execute(candidate_sql)
    reapply_owner_caps=conn.execute("""
      SELECT count(*) AS n FROM sjm_ops.kairos_principal_capabilities_v1
      WHERE user_id=%s AND revoked_at IS NULL AND expires_at IS NULL
    """,(USERS["owner"],)).fetchone()["n"]
    reapply_non_owner=conn.execute("""
      SELECT count(*) AS n FROM sjm_ops.kairos_principal_capabilities_v1
      WHERE user_id<>%s AND revoked_at IS NULL
    """,(USERS["owner"],)).fetchone()["n"]
    check("candidate can be reapplied after rollback using retained tables",
      reapply_owner_caps==64 and reapply_non_owner==0,
      {"owner_caps":reapply_owner_caps,"active_non_owner_caps":reapply_non_owner})
    check("reapplied scoped RPCs expose the original owner's self-access only",
      call_as("owner","SELECT public.sjm_kairos_ui_alert_v2(NULL)") is not None
      and call_as("owner","SELECT public.sjm_kairos_my_access_v1()")["is_owner"] is True
      and expect_denied("alerts","SELECT public.sjm_kairos_ui_alert_v2(NULL)")
      and expect_denied("alerts","SELECT public.sjm_kairos_my_access_v1()"))

except Exception as exc:
    failure={"type":type(exc).__name__,"message":str(exc),"traceback":traceback.format_exc()}
finally:
    if conn is not None:
        try: conn.close()
        except Exception: pass
    if admin is not None:
        try:
            if database_created:
                admin.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
                database_dropped=True
            for role in reversed(roles_created):
                admin.execute(f"DROP ROLE IF EXISTS {role}")
        except Exception as exc:
            failure=failure or {"type":type(exc).__name__,"message":str(exc),"cleanup_traceback":traceback.format_exc()}
        try: admin.close()
        except Exception: pass

    REPORT.parent.mkdir(parents=True,exist_ok=True)
    report={
      "status":"passed" if failure is None and all(x["passed"] for x in checks) else "failed",
      "postgres_major":17,
      "passed":sum(1 for x in checks if x["passed"]),
      "failed":sum(1 for x in checks if not x["passed"]),
      "assertions":checks,
      "failure":failure,
      "ephemeral_database_dropped":database_dropped,
      "production_changed":False,
      "migration_applied_only_to_disposable_database":True,
      "rollback_tested":True,
      "model_only":True,
    }
    REPORT.write_text(json.dumps(report,indent=2,ensure_ascii=False,default=str)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2,ensure_ascii=False,default=str))
if failure is not None or any(not x["passed"] for x in checks):
    raise SystemExit(1)
