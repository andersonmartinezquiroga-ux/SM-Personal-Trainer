#!/usr/bin/env python3
"""Synthetic PostgreSQL 17 proof for KAIRÓS / CONTROL 360 capability separation.

This is a model-level test fixture, not a production migration. It creates
synthetic users and private tables in a disposable database, tests exact
capability and radar scopes, then drops the database and temporary roles.
"""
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
REPORT = ROOT / "sjm-control360/evidence/kairos-capability-boundary.json"
DB = "sjm_kairos_capability_boundary"
TEMP_ROLES = ("authenticated", "anon")

USERS = {
    "owner": uuid.UUID("10000000-0000-4000-8000-000000000001"),
    "alerts": uuid.UUID("20000000-0000-4000-8000-000000000002"),
    "radar_viewer": uuid.UUID("30000000-0000-4000-8000-000000000003"),
    "radar_operator": uuid.UUID("40000000-0000-4000-8000-000000000004"),
    "none": uuid.UUID("50000000-0000-4000-8000-000000000005"),
    "expired_cap": uuid.UUID("60000000-0000-4000-8000-000000000006"),
    "revoked_cap": uuid.UUID("70000000-0000-4000-8000-000000000007"),
    "unconfirmed": uuid.UUID("80000000-0000-4000-8000-000000000008"),
}
SESSIONS = {
    key: uuid.UUID(int=(0x90000000000040008000000000000000 + i))
    for i, key in enumerate(USERS, start=1)
}

checks: list[dict] = []
failure = None
admin = None
conn = None
database_created = False
database_dropped = False
roles_created: list[str] = []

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
                "is_anonymous": False,
                "session_id": sid,
            }
            if user_metadata is not None:
                claims["user_metadata"] = user_metadata
            if claim_overrides:
                claims.update(claim_overrides)
            c.execute(
                "SELECT pg_catalog.set_config('request.jwt.claim.sub',%s,true)",
                (uid,),
            )
            c.execute(
                "SELECT pg_catalog.set_config('request.jwt.claims',%s,true)",
                (json.dumps(claims),),
            )
            row = c.execute(sql, params).fetchone()
            return None if row is None else next(iter(row.values()))

def expect_denied(user_key: str, sql: str, params=(), *, session_override=None,
                  claim_overrides=None, user_metadata=None):
    try:
        call_as(
            user_key, sql, params,
            session_override=session_override,
            claim_overrides=claim_overrides,
            user_metadata=user_metadata,
        )
        return False
    except psycopg.Error:
        return True

def grant_caps(c, user_id, caps, *, granted_by, radar_scope=0,
               granted_at=None, expires_at=None, revoked_at=None):
    granted_at = granted_at or datetime.now(timezone.utc)
    for capability in caps:
        c.execute("""
          INSERT INTO sjm_ops.kairos_principal_capabilities_v1
            (user_id,capability,radar_scope,granted_by,granted_at,expires_at,revoked_at)
          VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (user_id, capability, radar_scope, granted_by,
              granted_at, expires_at, revoked_at))

def create_fixture(c):
    c.execute("CREATE SCHEMA auth AUTHORIZATION postgres")
    c.execute("CREATE SCHEMA sjm_ops AUTHORIZATION postgres")
    c.execute("REVOKE ALL ON SCHEMA sjm_ops FROM PUBLIC, anon, authenticated")
    c.execute("GRANT USAGE,CREATE ON SCHEMA sjm_ops TO postgres")

    c.execute("""
      CREATE TABLE auth.users(
        id uuid PRIMARY KEY,
        email text NOT NULL UNIQUE,
        email_confirmed_at timestamptz,
        raw_user_meta_data jsonb NOT NULL DEFAULT '{}'::jsonb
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

    c.execute("""
      CREATE TABLE sjm_ops.kairos_principal_capabilities_v1(
        user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
        capability text NOT NULL CHECK (capability IN (
          'alerts.read','alerts.acknowledge','radars.read',
          'workqueue.read','workqueue.submit','workqueue.review',
          'dashboard.read','control.siga','control.pause','control.resume',
          'control.decide','owner.panel.read','access.manage'
        )),
        radar_scope smallint NOT NULL DEFAULT 0 CHECK (radar_scope BETWEEN 0 AND 18),
        granted_by uuid NOT NULL REFERENCES auth.users(id),
        granted_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
        expires_at timestamptz,
        revoked_at timestamptz,
        PRIMARY KEY(user_id,capability,radar_scope),
        CHECK (expires_at IS NULL OR expires_at > granted_at),
        CHECK (
          (capability IN ('radars.read','workqueue.read','workqueue.submit')
            AND radar_scope BETWEEN 1 AND 18)
          OR
          (capability NOT IN ('radars.read','workqueue.read','workqueue.submit')
            AND radar_scope=0)
        )
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.kairos_access_audit_v1(
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        actor_id uuid NOT NULL,
        target_user_id uuid NOT NULL,
        profile text NOT NULL,
        action text NOT NULL CHECK(action IN ('grant','revoke')),
        radar_scope smallint NOT NULL DEFAULT 0,
        changed_count integer NOT NULL,
        created_at timestamptz NOT NULL DEFAULT pg_catalog.now()
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.kairos_alerts_v1(
        event_id text PRIMARY KEY,
        title text NOT NULL
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.kairos_alert_seen_v1(
        user_id uuid NOT NULL,
        event_id text NOT NULL REFERENCES sjm_ops.kairos_alerts_v1(event_id),
        seen_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
        PRIMARY KEY(user_id,event_id)
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.kairos_radar_fixture_v1(
        radar_id smallint NOT NULL CHECK(radar_id BETWEEN 1 AND 18),
        record_ref text NOT NULL,
        summary text NOT NULL,
        PRIMARY KEY(radar_id,record_ref)
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.kairos_queue_fixture_v1(
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        radar_id smallint NOT NULL CHECK(radar_id BETWEEN 1 AND 18),
        task text NOT NULL,
        state text NOT NULL DEFAULT 'pending'
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.kairos_queue_requests_v1(
        request_id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
        requester_id uuid NOT NULL REFERENCES auth.users(id),
        radar_id smallint NOT NULL CHECK(radar_id BETWEEN 1 AND 18),
        task text NOT NULL CHECK(task IN ('buscar','depurar','reparar','seguimiento','pendientes')),
        state text NOT NULL DEFAULT 'pending_review'
          CHECK(state IN ('pending_review','approved_for_manual_dispatch','rejected')),
        created_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
        reviewed_by uuid,
        reviewed_at timestamptz
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.kairos_phone_devices_v1(
        owner_id uuid NOT NULL REFERENCES auth.users(id),
        device_ref text NOT NULL,
        enabled boolean NOT NULL DEFAULT true,
        PRIMARY KEY(owner_id,device_ref)
      )
    """)
    for table in (
        "kairos_principal_capabilities_v1",
        "kairos_access_audit_v1",
        "kairos_alerts_v1",
        "kairos_alert_seen_v1",
        "kairos_radar_fixture_v1",
        "kairos_queue_fixture_v1",
        "kairos_queue_requests_v1",
        "kairos_phone_devices_v1",
    ):
        c.execute(f"ALTER TABLE sjm_ops.{table} ENABLE ROW LEVEL SECURITY")

    c.execute("""
      CREATE FUNCTION sjm_ops.kairos_authorize_v1(
        p_capability text,
        p_radar smallint DEFAULT NULL
      ) RETURNS boolean
      LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE
        v_uid uuid := auth.uid();
        v_session text := auth.jwt()->>'session_id';
        v_scope smallint;
      BEGIN
        IF p_capability NOT IN (
          'alerts.read','alerts.acknowledge','radars.read',
          'workqueue.read','workqueue.submit','workqueue.review',
          'dashboard.read','control.siga','control.pause','control.resume',
          'control.decide','owner.panel.read','access.manage'
        ) THEN
          RETURN false;
        END IF;

        IF p_capability IN ('radars.read','workqueue.read','workqueue.submit') THEN
          IF p_radar IS NULL OR p_radar NOT BETWEEN 1 AND 18 THEN
            RETURN false;
          END IF;
          v_scope := p_radar;
        ELSE
          IF p_radar IS NOT NULL THEN
            RETURN false;
          END IF;
          v_scope := 0;
        END IF;

        IF v_uid IS NULL
           OR COALESCE(auth.jwt()->>'role','') <> 'authenticated'
           OR COALESCE(auth.jwt()->>'is_anonymous','false') = 'true'
           OR v_session IS NULL
           OR NOT EXISTS (
             SELECT 1 FROM auth.sessions s
             WHERE s.user_id=v_uid
               AND s.id::text=v_session
               AND (s.not_after IS NULL OR s.not_after>pg_catalog.statement_timestamp())
           )
           OR NOT EXISTS (
             SELECT 1 FROM auth.users u
             WHERE u.id=v_uid AND u.email_confirmed_at IS NOT NULL
           ) THEN
          RETURN false;
        END IF;

        RETURN EXISTS (
          SELECT 1
          FROM sjm_ops.kairos_principal_capabilities_v1 c
          WHERE c.user_id=v_uid
            AND c.capability=p_capability
            AND c.radar_scope=v_scope
            AND c.revoked_at IS NULL
            AND (c.expires_at IS NULL OR c.expires_at>pg_catalog.statement_timestamp())
        );
      END;
      $function$
    """)
    c.execute("REVOKE ALL ON FUNCTION sjm_ops.kairos_authorize_v1(text,smallint) FROM PUBLIC,anon,authenticated")
    c.execute("GRANT EXECUTE ON FUNCTION sjm_ops.kairos_authorize_v1(text,smallint) TO postgres")

    c.execute("""
      CREATE FUNCTION public.sjm_kairos_alerts_read_v2(p_ack_event text DEFAULT NULL)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE v_uid uuid:=auth.uid(); v_result jsonb;
      BEGIN
        IF NOT sjm_ops.kairos_authorize_v1('alerts.read',NULL) THEN
          RAISE EXCEPTION 'Capacidad alerts.read requerida' USING ERRCODE='42501';
        END IF;
        IF p_ack_event IS NOT NULL THEN
          IF NOT sjm_ops.kairos_authorize_v1('alerts.acknowledge',NULL) THEN
            RAISE EXCEPTION 'Capacidad alerts.acknowledge requerida' USING ERRCODE='42501';
          END IF;
          IF NOT EXISTS(SELECT 1 FROM sjm_ops.kairos_alerts_v1 a WHERE a.event_id=p_ack_event) THEN
            RAISE EXCEPTION 'Evento no disponible' USING ERRCODE='P0002';
          END IF;
          INSERT INTO sjm_ops.kairos_alert_seen_v1(user_id,event_id)
          VALUES(v_uid,p_ack_event) ON CONFLICT(user_id,event_id) DO NOTHING;
        END IF;
        SELECT COALESCE(pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
          'id',a.event_id,'title',a.title,
          'seen',EXISTS(
            SELECT 1 FROM sjm_ops.kairos_alert_seen_v1 s
            WHERE s.user_id=v_uid AND s.event_id=a.event_id
          )
        ) ORDER BY a.event_id),'[]'::jsonb)
        INTO v_result FROM sjm_ops.kairos_alerts_v1 a;
        RETURN v_result;
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_kairos_radar_read_v1(p_radar smallint)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE v_result jsonb;
      BEGIN
        IF p_radar IS NULL OR p_radar NOT BETWEEN 1 AND 18
           OR NOT sjm_ops.kairos_authorize_v1('radars.read',p_radar) THEN
          RAISE EXCEPTION 'Radar no autorizado' USING ERRCODE='42501';
        END IF;
        SELECT COALESCE(pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
          'reference',r.record_ref,'summary',r.summary
        ) ORDER BY r.record_ref),'[]'::jsonb)
        INTO v_result FROM sjm_ops.kairos_radar_fixture_v1 r
        WHERE r.radar_id=p_radar;
        RETURN v_result;
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_kairos_queue_read_v1(p_radar smallint)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE v_result jsonb;
      BEGIN
        IF p_radar IS NULL OR p_radar NOT BETWEEN 1 AND 18
           OR NOT sjm_ops.kairos_authorize_v1('workqueue.read',p_radar) THEN
          RAISE EXCEPTION 'Cola no autorizada' USING ERRCODE='42501';
        END IF;
        SELECT COALESCE(pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
          'id',q.id,'task',q.task,'state',q.state
        ) ORDER BY q.id),'[]'::jsonb)
        INTO v_result FROM sjm_ops.kairos_queue_fixture_v1 q
        WHERE q.radar_id=p_radar;
        RETURN v_result;
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_kairos_queue_request_v1(p_radar smallint,p_task text)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE v_id uuid;
      BEGIN
        IF p_radar IS NULL OR p_radar NOT BETWEEN 1 AND 18
           OR NOT sjm_ops.kairos_authorize_v1('workqueue.submit',p_radar) THEN
          RAISE EXCEPTION 'No puede solicitar trabajo para este radar' USING ERRCODE='42501';
        END IF;
        IF p_task NOT IN ('buscar','depurar','reparar','seguimiento','pendientes') THEN
          RAISE EXCEPTION 'Tipo de tarea no admitido' USING ERRCODE='22023';
        END IF;
        INSERT INTO sjm_ops.kairos_queue_requests_v1(requester_id,radar_id,task)
        VALUES(auth.uid(),p_radar,p_task)
        RETURNING request_id INTO v_id;
        RETURN pg_catalog.jsonb_build_object(
          'request_id',v_id,'radar_id',p_radar,'task',p_task,
          'state','pending_review','dispatched',false
        );
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_kairos_queue_review_v1(p_request_id uuid,p_decision text)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE v_state text;
      BEGIN
        IF NOT sjm_ops.kairos_authorize_v1('workqueue.review',NULL) THEN
          RAISE EXCEPTION 'Revisión reservada al propietario' USING ERRCODE='42501';
        END IF;
        IF p_decision NOT IN ('approve','reject') THEN
          RAISE EXCEPTION 'Decisión no válida' USING ERRCODE='22023';
        END IF;
        UPDATE sjm_ops.kairos_queue_requests_v1
        SET state=CASE WHEN p_decision='approve'
                       THEN 'approved_for_manual_dispatch' ELSE 'rejected' END,
            reviewed_by=auth.uid(),reviewed_at=pg_catalog.now()
        WHERE request_id=p_request_id AND state='pending_review'
        RETURNING state INTO v_state;
        IF NOT FOUND THEN
          RAISE EXCEPTION 'Solicitud no disponible' USING ERRCODE='P0002';
        END IF;
        RETURN pg_catalog.jsonb_build_object(
          'request_id',p_request_id,'state',v_state,'dispatched',false
        );
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_kairos_access_admin_v1(
        p_target_user uuid,p_profile text,p_radar smallint DEFAULT NULL,
        p_action text DEFAULT 'grant'
      ) RETURNS jsonb
      LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE
        v_uid uuid:=auth.uid();
        v_caps text[];
        v_scope smallint;
        v_changed integer:=0;
        v_rows integer:=0;
        v_cap text;
      BEGIN
        IF NOT sjm_ops.kairos_authorize_v1('access.manage',NULL) THEN
          RAISE EXCEPTION 'Gestión de accesos reservada al propietario' USING ERRCODE='42501';
        END IF;
        IF p_target_user IS NULL OR p_target_user=v_uid THEN
          RAISE EXCEPTION 'No se permite gestionar la propia cuenta' USING ERRCODE='22023';
        END IF;
        IF NOT EXISTS(
          SELECT 1 FROM auth.users u
          WHERE u.id=p_target_user AND u.email_confirmed_at IS NOT NULL
        ) THEN
          RAISE EXCEPTION 'La cuenta destino no está confirmada' USING ERRCODE='22023';
        END IF;
        IF p_action NOT IN ('grant','revoke') THEN
          RAISE EXCEPTION 'Acción no válida' USING ERRCODE='22023';
        END IF;

        IF p_profile='alerts_viewer' THEN
          IF p_radar IS NOT NULL THEN RAISE EXCEPTION 'alerts_viewer no lleva radar' USING ERRCODE='22023'; END IF;
          v_scope:=0;
          v_caps:=ARRAY['alerts.read','alerts.acknowledge'];
        ELSIF p_profile='radar_viewer' THEN
          IF p_radar IS NULL OR p_radar NOT BETWEEN 1 AND 18 THEN RAISE EXCEPTION 'Radar requerido' USING ERRCODE='22023'; END IF;
          v_scope:=p_radar;
          v_caps:=ARRAY['radars.read'];
        ELSIF p_profile='radar_operator' THEN
          IF p_radar IS NULL OR p_radar NOT BETWEEN 1 AND 18 THEN RAISE EXCEPTION 'Radar requerido' USING ERRCODE='22023'; END IF;
          v_scope:=p_radar;
          v_caps:=ARRAY['radars.read','workqueue.read','workqueue.submit'];
        ELSE
          RAISE EXCEPTION 'Perfil no delegable' USING ERRCODE='22023';
        END IF;

        FOREACH v_cap IN ARRAY v_caps LOOP
          IF p_action='grant' THEN
            INSERT INTO sjm_ops.kairos_principal_capabilities_v1(
              user_id,capability,radar_scope,granted_by,granted_at,expires_at,revoked_at
            ) VALUES(p_target_user,v_cap,v_scope,v_uid,pg_catalog.now(),NULL,NULL)
            ON CONFLICT(user_id,capability,radar_scope) DO UPDATE
            SET granted_by=EXCLUDED.granted_by,granted_at=EXCLUDED.granted_at,
                expires_at=NULL,revoked_at=NULL;
            v_changed:=v_changed+1;
          ELSE
            UPDATE sjm_ops.kairos_principal_capabilities_v1
            SET revoked_at=pg_catalog.now()
            WHERE user_id=p_target_user AND capability=v_cap
              AND radar_scope=v_scope AND revoked_at IS NULL;
            GET DIAGNOSTICS v_rows = ROW_COUNT;
            v_changed:=v_changed+v_rows;
          END IF;
        END LOOP;

        INSERT INTO sjm_ops.kairos_access_audit_v1(
          actor_id,target_user_id,profile,action,radar_scope,changed_count
        ) VALUES(v_uid,p_target_user,p_profile,p_action,v_scope,v_changed);

        RETURN pg_catalog.jsonb_build_object(
          'target_user',p_target_user,'profile',p_profile,'action',p_action,
          'radar_scope',v_scope,'changed_count',v_changed
        );
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_mando18_v3(p_command text,p_radar smallint DEFAULT NULL)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE v_cap text;
      BEGIN
        IF p_radar IS NOT NULL THEN
          RAISE EXCEPTION 'El control global no acepta alcance de radar' USING ERRCODE='22023';
        END IF;
        v_cap:=CASE
          WHEN p_command='leer' THEN 'dashboard.read'
          WHEN p_command='pausar' THEN 'control.pause'
          WHEN p_command='reanudar' THEN 'control.resume'
          WHEN p_command IN ('preparar','rechazar','posponer') THEN 'control.decide'
          WHEN p_command='siga' THEN 'control.siga'
          ELSE NULL
        END;
        IF v_cap IS NULL OR NOT sjm_ops.kairos_authorize_v1(v_cap,NULL) THEN
          RAISE EXCEPTION 'Comando global no autorizado' USING ERRCODE='42501';
        END IF;
        RETURN pg_catalog.jsonb_build_object(
          'ok',true,'command',p_command,'capability',v_cap,'changed',false
        );
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_mando18(t text,n integer)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      BEGIN
        IF t NOT IN ('leer','siga','pendientes','seguimiento','depurar','reparar','buscar')
           OR n IS NULL OR n NOT BETWEEN 0 AND 18 THEN
          RAISE EXCEPTION 'Orden global no válida' USING ERRCODE='22023';
        END IF;
        IF t='siga' THEN
          IF NOT sjm_ops.kairos_authorize_v1('control.siga',NULL) THEN
            RAISE EXCEPTION 'SIGA reservado al propietario' USING ERRCODE='42501';
          END IF;
        ELSIF NOT sjm_ops.kairos_authorize_v1('dashboard.read',NULL) THEN
          RAISE EXCEPTION 'MANDO global reservado al propietario' USING ERRCODE='42501';
        END IF;
        RETURN pg_catalog.jsonb_build_object(
          'scope','legacy_global_owner','radar',n,'fanout_all_radars',(n=0),
          'dispatched',false
        );
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_mando18_v2(t text,n integer)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE v jsonb;
      BEGIN
        v:=public.sjm_mando18('leer',0);
        RETURN v||pg_catalog.jsonb_build_object('global_queue',true);
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_kairos_owner_siga_v1(p_command text)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      BEGIN
        IF p_command NOT IN ('SIGA','CONTROL SIGA','SIGA TODOS')
           OR NOT sjm_ops.kairos_authorize_v1('control.siga',NULL) THEN
          RAISE EXCEPTION 'SIGA reservado al propietario' USING ERRCODE='42501';
        END IF;
        RETURN pg_catalog.jsonb_build_object('ok',true,'external_submission_verified',false);
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_c360_mobile_read_v1()
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      BEGIN
        IF NOT sjm_ops.kairos_authorize_v1('dashboard.read',NULL) THEN
          RAISE EXCEPTION 'Dashboard global reservado al propietario' USING ERRCODE='42501';
        END IF;
        RETURN pg_catalog.jsonb_build_object('scope','global_owner_dashboard','readOnly',true);
      END;
      $function$
    """)
    c.execute("""
      CREATE FUNCTION public.sjm_kairos_owner_panel_snapshot_v1()
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      DECLARE v_uid uuid:=auth.uid();
      BEGIN
        IF NOT sjm_ops.kairos_authorize_v1('owner.panel.read',NULL)
           OR (SELECT count(DISTINCT owner_id) FROM sjm_ops.kairos_phone_devices_v1 WHERE enabled)<>1
           OR NOT EXISTS(
             SELECT 1 FROM sjm_ops.kairos_phone_devices_v1
             WHERE owner_id=v_uid AND enabled
           ) THEN
          RAISE EXCEPTION 'Panel reservado al único propietario del dispositivo' USING ERRCODE='42501';
        END IF;
        RETURN pg_catalog.jsonb_build_object('scope','owner_panel_readonly','readOnly',true);
      END;
      $function$
    """)

    public_functions = [
      ("public.sjm_kairos_alerts_read_v2(text)",),
      ("public.sjm_kairos_radar_read_v1(smallint)",),
      ("public.sjm_kairos_queue_read_v1(smallint)",),
      ("public.sjm_kairos_queue_request_v1(smallint,text)",),
      ("public.sjm_kairos_queue_review_v1(uuid,text)",),
      ("public.sjm_kairos_access_admin_v1(uuid,text,smallint,text)",),
      ("public.sjm_mando18(text,integer)",),
      ("public.sjm_mando18_v2(text,integer)",),
      ("public.sjm_mando18_v3(text,smallint)",),
      ("public.sjm_kairos_owner_siga_v1(text)",),
      ("public.sjm_c360_mobile_read_v1()",),
      ("public.sjm_kairos_owner_panel_snapshot_v1()",),
    ]
    for (signature,) in public_functions:
        c.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,anon")
        c.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO authenticated")

    # Synthetic users and sessions.
    now = datetime.now(timezone.utc)
    email_map = {
      "owner":"owner@example.invalid",
      "alerts":"alerts@example.invalid",
      "radar_viewer":"radar-viewer@example.invalid",
      "radar_operator":"radar-operator@example.invalid",
      "none":"no-access@example.invalid",
      "expired_cap":"expired-cap@example.invalid",
      "revoked_cap":"revoked-cap@example.invalid",
      "unconfirmed":"unconfirmed@example.invalid",
    }
    for key,email in email_map.items():
        confirmed = None if key=="unconfirmed" else now
        c.execute("""
          INSERT INTO auth.users(id,email,email_confirmed_at,raw_user_meta_data)
          VALUES(%s,%s,%s,%s)
        """, (USERS[key],email,confirmed,
              json.dumps({"role":"system_owner"} if key=="none" else {})))
        c.execute("""
          INSERT INTO auth.sessions(id,user_id,not_after)
          VALUES(%s,%s,%s)
        """, (SESSIONS[key],USERS[key],now+timedelta(days=1)))

    # Founder/system-owner bootstrap in the model. Production bootstrap must
    # first prove exactly one existing allowlisted, confirmed account.
    global_caps = [
      "alerts.read","alerts.acknowledge","workqueue.review",
      "dashboard.read","control.siga","control.pause","control.resume",
      "control.decide","owner.panel.read","access.manage",
    ]
    grant_caps(c,USERS["owner"],global_caps,granted_by=USERS["owner"])
    for radar in range(1,19):
        grant_caps(c,USERS["owner"],
                   ["radars.read","workqueue.read","workqueue.submit"],
                   granted_by=USERS["owner"],radar_scope=radar)

    grant_caps(c,USERS["alerts"],["alerts.read","alerts.acknowledge"],
               granted_by=USERS["owner"])
    grant_caps(c,USERS["radar_viewer"],["radars.read"],
               granted_by=USERS["owner"],radar_scope=7)
    grant_caps(c,USERS["radar_operator"],
               ["radars.read","workqueue.read","workqueue.submit"],
               granted_by=USERS["owner"],radar_scope=7)
    grant_caps(c,USERS["expired_cap"],["radars.read"],
               granted_by=USERS["owner"],radar_scope=7,
               granted_at=now-timedelta(days=3),expires_at=now-timedelta(days=2))
    grant_caps(c,USERS["revoked_cap"],["radars.read"],
               granted_by=USERS["owner"],radar_scope=7,revoked_at=now)
    grant_caps(c,USERS["unconfirmed"],["radars.read"],
               granted_by=USERS["owner"],radar_scope=7)

    c.execute("INSERT INTO sjm_ops.kairos_alerts_v1 VALUES('event-1','Synthetic alert')")
    c.execute("INSERT INTO sjm_ops.kairos_radar_fixture_v1 VALUES(7,'r7-1','Radar seven fixture'),(8,'r8-1','Radar eight fixture')")
    c.execute("INSERT INTO sjm_ops.kairos_queue_fixture_v1(radar_id,task) VALUES(7,'buscar'),(8,'depurar')")
    c.execute("INSERT INTO sjm_ops.kairos_phone_devices_v1 VALUES(%s,'owner-device',true)",(USERS["owner"],))

try:
    admin = psycopg.connect(dbname="postgres",autocommit=True,row_factory=dict_row)
    existing = admin.execute("""
      SELECT rolname FROM pg_catalog.pg_roles WHERE rolname=ANY(%s)
    """,(list(TEMP_ROLES),)).fetchall()
    check("temporary API roles are absent before fixture creation",not existing,existing)
    for role in TEMP_ROLES:
        admin.execute(f"CREATE ROLE {role} NOLOGIN")
        roles_created.append(role)

    admin.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
    admin.execute(f"CREATE DATABASE {DB} TEMPLATE template0")
    database_created=True
    conn=psycopg.connect(dbname=DB,autocommit=True,row_factory=dict_row)
    create_fixture(conn)

    major=conn.execute("SELECT current_setting('server_version_num')::int/10000 AS major").fetchone()["major"]
    check("fixture is running PostgreSQL 17",major==17,major)

    # Owner and role boundary checks.
    alerts=call_as("alerts","SELECT public.sjm_kairos_alerts_read_v2(NULL)")
    check("alerts_viewer can read alerts",len(alerts)==1 and alerts[0]["seen"] is False,alerts)
    acked=call_as("alerts","SELECT public.sjm_kairos_alerts_read_v2(%s)",("event-1",))
    other_owner_view=call_as("owner","SELECT public.sjm_kairos_alerts_read_v2(NULL)")
    check("alert acknowledgement is per-user, not shared",
          acked[0]["seen"] is True and other_owner_view[0]["seen"] is False,
          {"alerts_user":acked,"owner":other_owner_view})

    radar7=call_as("radar_viewer","SELECT public.sjm_kairos_radar_read_v1(7::smallint)")
    check("radar_viewer can read assigned radar 7 only",len(radar7)==1 and radar7[0]["reference"]=="r7-1",radar7)
    check("radar_viewer cannot read unassigned radar 8",
          expect_denied("radar_viewer","SELECT public.sjm_kairos_radar_read_v1(8::smallint)"))
    check("radar_viewer cannot request global radar 0",
          expect_denied("radar_viewer","SELECT public.sjm_kairos_radar_read_v1(0::smallint)"))

    queue7=call_as("radar_operator","SELECT public.sjm_kairos_queue_read_v1(7::smallint)")
    check("radar_operator can read only its assigned radar queue",
          len(queue7)==1 and queue7[0]["task"]=="buscar",queue7)
    check("radar_operator cannot read another radar queue",
          expect_denied("radar_operator","SELECT public.sjm_kairos_queue_read_v1(8::smallint)"))

    before_queue=conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_queue_fixture_v1").fetchone()["n"]
    request=call_as("radar_operator",
        "SELECT public.sjm_kairos_queue_request_v1(7::smallint,'buscar')").get("request_id")
    req_row=conn.execute("""
      SELECT requester_id,radar_id,task,state FROM sjm_ops.kairos_queue_requests_v1
      WHERE request_id=%s
    """,(request,)).fetchone()
    after_queue=conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_queue_fixture_v1").fetchone()["n"]
    check("operator submits a scoped request attributed to their identity for owner review",
          req_row=={"requester_id":USERS["radar_operator"],"radar_id":7,"task":"buscar","state":"pending_review"},
          req_row)
    check("operator request does not directly dispatch or mutate the global work queue",
          before_queue==after_queue,{"before":before_queue,"after":after_queue})
    check("operator cannot submit for radar 8 or radar 0",
          expect_denied("radar_operator","SELECT public.sjm_kairos_queue_request_v1(8::smallint,'buscar')")
          and expect_denied("radar_operator","SELECT public.sjm_kairos_queue_request_v1(0::smallint,'buscar')"))
    check("operator cannot submit SIGA or an unapproved task type",
          expect_denied("radar_operator","SELECT public.sjm_kairos_queue_request_v1(7::smallint,'siga')"))

    check("non-owner cannot review a queue request",
          expect_denied("radar_operator","SELECT public.sjm_kairos_queue_review_v1(%s,'approve')",(request,)))
    reviewed=call_as("owner",
        "SELECT public.sjm_kairos_queue_review_v1(%s,'approve')",(request,))
    check("owner review marks request for manual dispatch without dispatching it",
          reviewed["state"]=="approved_for_manual_dispatch" and reviewed["dispatched"] is False
          and conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_queue_fixture_v1").fetchone()["n"]==before_queue,
          reviewed)

    # A radar operator or alert viewer cannot use global dashboard/control RPCs.
    global_commands=["leer","pausar","reanudar","preparar","rechazar","posponer","siga"]
    denied_commands=[]
    for command in global_commands:
        denied_commands.append(
          expect_denied("radar_operator",
            "SELECT public.sjm_mando18_v3(%s,NULL)",(command,))
          and expect_denied("alerts",
            "SELECT public.sjm_mando18_v3(%s,NULL)",(command,))
        )
    check("viewer and radar operator are denied every global dashboard/control command",
          all(denied_commands),dict(zip(global_commands,denied_commands)))
    owner_commands=[]
    for command in global_commands:
        result=call_as("owner","SELECT public.sjm_mando18_v3(%s,NULL)",(command,))
        owner_commands.append(result["ok"] is True)
    check("system owner retains each explicit global control capability",
          all(owner_commands),dict(zip(global_commands,owner_commands)))

    legacy_owner=call_as("owner","SELECT public.sjm_mando18('leer',0)")
    legacy_v2=call_as("owner","SELECT public.sjm_mando18_v2('leer',0)")
    check("legacy MANDO18 and v2 global queue endpoints remain owner-only",
          expect_denied("alerts","SELECT public.sjm_mando18('leer',0)")
          and expect_denied("radar_operator","SELECT public.sjm_mando18('buscar',0)")
          and expect_denied("radar_operator","SELECT public.sjm_mando18_v2('leer',0)")
          and legacy_owner["fanout_all_radars"] is True
          and legacy_v2["global_queue"] is True,
          {"legacy":legacy_owner,"v2":legacy_v2})
    check("separate owner SIGA endpoint rejects limited profiles",
          expect_denied("alerts","SELECT public.sjm_kairos_owner_siga_v1('SIGA')")
          and expect_denied("radar_operator","SELECT public.sjm_kairos_owner_siga_v1('SIGA')")
          and call_as("owner","SELECT public.sjm_kairos_owner_siga_v1('SIGA')")["ok"] is True)

    check("mobile global dashboard is owner-only",
          expect_denied("alerts","SELECT public.sjm_c360_mobile_read_v1()")
          and call_as("owner","SELECT public.sjm_c360_mobile_read_v1()")["readOnly"] is True)
    check("owner panel is restricted to the single enabled device owner",
          call_as("owner","SELECT public.sjm_kairos_owner_panel_snapshot_v1()")["readOnly"] is True
          and expect_denied("radar_operator","SELECT public.sjm_kairos_owner_panel_snapshot_v1()"))
    conn.execute("INSERT INTO sjm_ops.kairos_phone_devices_v1 VALUES(%s,'second-owner-device',true)",(USERS["radar_operator"],))
    check("owner panel fails closed if a second enabled device owner appears",
          expect_denied("owner","SELECT public.sjm_kairos_owner_panel_snapshot_v1()"))

    # The access-admin RPC is a narrow delegation boundary.
    granted=call_as("owner",
        "SELECT public.sjm_kairos_access_admin_v1(%s,'alerts_viewer',NULL,'grant')",
        (USERS["none"],))
    new_alert_access=call_as("none","SELECT public.sjm_kairos_alerts_read_v2(NULL)")
    check("system owner can grant the safe alerts_viewer profile",
          granted["changed_count"]==2 and len(new_alert_access)==1,new_alert_access)
    check("newly granted profile cannot gain global dashboard/control access",
          expect_denied("none","SELECT public.sjm_c360_mobile_read_v1()")
          and expect_denied("none","SELECT public.sjm_mando18_v3('pausar',NULL)"))
    check("delegation cannot grant system_owner or privileged profiles",
          expect_denied("owner",
            "SELECT public.sjm_kairos_access_admin_v1(%s,'system_owner',NULL,'grant')",
            (USERS["none"],)))
    check("delegation cannot grant access to the caller itself",
          expect_denied("owner",
            "SELECT public.sjm_kairos_access_admin_v1(%s,'alerts_viewer',NULL,'grant')",
            (USERS["owner"],)))
    check("delegation rejects invalid radar scope and unconfirmed target",
          expect_denied("owner",
            "SELECT public.sjm_kairos_access_admin_v1(%s,'radar_viewer',0::smallint,'grant')",
            (USERS["none"],))
          and expect_denied("owner",
            "SELECT public.sjm_kairos_access_admin_v1(%s,'alerts_viewer',NULL,'grant')",
            (USERS["unconfirmed"],)))
    check("non-owner cannot grant or revoke capabilities",
          expect_denied("radar_operator",
            "SELECT public.sjm_kairos_access_admin_v1(%s,'alerts_viewer',NULL,'grant')",
            (USERS["none"],)))

    revoked=call_as("owner",
        "SELECT public.sjm_kairos_access_admin_v1(%s,'alerts_viewer',NULL,'revoke')",
        (USERS["none"],))
    check("revocation is immediate without waiting for JWT refresh",
          revoked["changed_count"]==2
          and expect_denied("none","SELECT public.sjm_kairos_alerts_read_v2(NULL)"),
          revoked)

    radar_profile=call_as("owner",
        "SELECT public.sjm_kairos_access_admin_v1(%s,'radar_operator',7::smallint,'grant')",
        (USERS["none"],))
    radar_profile_access=call_as("none","SELECT public.sjm_kairos_radar_read_v1(7::smallint)")
    radar_profile_request=call_as("none",
        "SELECT public.sjm_kairos_queue_request_v1(7::smallint,'depurar')")
    check("owner can delegate a radar_operator profile with exact radar scope",
          radar_profile["changed_count"]==3
          and len(radar_profile_access)==1
          and radar_profile_request["dispatched"] is False,
          {"grant":radar_profile,"request":radar_profile_request})
    check("delegated radar_operator still cannot access global control",
          expect_denied("none","SELECT public.sjm_mando18_v3('pausar',NULL)")
          and expect_denied("none","SELECT public.sjm_mando18('buscar',0)"))

    radar_revoke=call_as("owner",
        "SELECT public.sjm_kairos_access_admin_v1(%s,'radar_operator',7::smallint,'revoke')",
        (USERS["none"],))
    check("radar-scoped revocation removes read and request access immediately",
          radar_revoke["changed_count"]==3
          and expect_denied("none","SELECT public.sjm_kairos_radar_read_v1(7::smallint)")
          and expect_denied("none","SELECT public.sjm_kairos_queue_request_v1(7::smallint,'buscar')"),
          radar_revoke)

    audit_count=conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_access_audit_v1").fetchone()["n"]
    check("grant and revoke both leave private audit records",audit_count==4,audit_count)

    # Revoked, expired, unconfirmed and stale sessions fail closed.
    check("expired capability is denied",
          expect_denied("expired_cap","SELECT public.sjm_kairos_radar_read_v1(7::smallint)"))
    check("revoked capability is denied",
          expect_denied("revoked_cap","SELECT public.sjm_kairos_radar_read_v1(7::smallint)"))
    check("unconfirmed account is denied even if a capability row exists",
          expect_denied("unconfirmed","SELECT public.sjm_kairos_radar_read_v1(7::smallint)"))
    check("missing or mismatched auth.sessions row is denied",
          expect_denied("radar_viewer","SELECT public.sjm_kairos_radar_read_v1(7::smallint)",
                        session_override=uuid.uuid4()))
    check("anonymous authenticated-role session is denied",
          expect_denied("radar_viewer","SELECT public.sjm_kairos_radar_read_v1(7::smallint)",
                        claim_overrides={"is_anonymous":True}))
    check("user_metadata role spoof does not grant capabilities",
          expect_denied("none","SELECT public.sjm_mando18_v3('pausar',NULL)",
                        user_metadata={"role":"system_owner"}))

    # Direct access and function ACL checks.
    private_access_denied=expect_denied(
        "radar_operator","SELECT count(*) FROM sjm_ops.kairos_principal_capabilities_v1")
    acl=conn.execute("""
      SELECT
        pg_catalog.has_schema_privilege('authenticated','sjm_ops','USAGE') AS auth_schema,
        pg_catalog.has_schema_privilege('anon','sjm_ops','USAGE') AS anon_schema,
        EXISTS(
          SELECT 1 FROM pg_catalog.pg_proc p
          CROSS JOIN LATERAL pg_catalog.aclexplode(
            COALESCE(p.proacl,pg_catalog.acldefault('f',p.proowner))
          ) a
          WHERE p.oid='sjm_ops.kairos_authorize_v1(text,smallint)'::regprocedure
            AND a.grantee=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='authenticated')
            AND a.privilege_type='EXECUTE'
        ) AS auth_helper_exec,
        EXISTS(
          SELECT 1 FROM pg_catalog.pg_proc p
          CROSS JOIN LATERAL pg_catalog.aclexplode(
            COALESCE(p.proacl,pg_catalog.acldefault('f',p.proowner))
          ) a
          WHERE p.oid='public.sjm_kairos_alerts_read_v2(text)'::regprocedure
            AND a.grantee=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='anon')
            AND a.privilege_type='EXECUTE'
        ) AS anon_rpc_exec,
        EXISTS(
          SELECT 1 FROM pg_catalog.pg_proc p
          CROSS JOIN LATERAL pg_catalog.aclexplode(
            COALESCE(p.proacl,pg_catalog.acldefault('f',p.proowner))
          ) a
          WHERE p.oid='public.sjm_kairos_alerts_read_v2(text)'::regprocedure
            AND a.grantee=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='authenticated')
            AND a.privilege_type='EXECUTE'
        ) AS auth_rpc_exec,
        EXISTS(
          SELECT 1 FROM pg_catalog.pg_class c
          CROSS JOIN LATERAL pg_catalog.aclexplode(
            COALESCE(c.relacl,pg_catalog.acldefault('r',c.relowner))
          ) a
          WHERE c.oid='sjm_ops.kairos_principal_capabilities_v1'::regclass
            AND a.grantee=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='authenticated')
            AND a.privilege_type='SELECT'
        ) AS auth_table_select
    """).fetchone()
    check("private capability schema, helper and table are inaccessible directly",
          private_access_denied and acl["auth_schema"] is False and acl["anon_schema"] is False
          and acl["auth_helper_exec"] is False and acl["auth_table_select"] is False,
          {"direct_query_denied":private_access_denied,"acl":acl})
    check("public RPC ACL is authenticated-only, not anon",
          acl["anon_rpc_exec"] is False and acl["auth_rpc_exec"] is True,acl)

    private_tables=conn.execute("""
      SELECT count(*) AS total,
             count(*) FILTER(WHERE c.relrowsecurity) AS rls_enabled,
             count(*) FILTER(WHERE EXISTS(
               SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid=c.oid
             )) AS policies,
             count(*) FILTER(WHERE EXISTS(
               SELECT 1 FROM pg_catalog.aclexplode(
                 COALESCE(c.relacl,pg_catalog.acldefault('r',c.relowner))
               ) a WHERE a.grantee<>c.relowner
             )) AS non_owner_grants
      FROM pg_catalog.pg_class c
      JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='sjm_ops' AND c.relkind='r'
    """).fetchone()
    check("all private model tables have RLS enabled, no policies and no non-owner grants",
          private_tables["total"]==8 and private_tables["rls_enabled"]==8
          and private_tables["policies"]==0 and private_tables["non_owner_grants"]==0,
          private_tables)

    helper=conn.execute("""
      SELECT p.proowner::regrole::text AS owner,p.prosecdef,p.proconfig,
             p.proacl::text AS acl
      FROM pg_catalog.pg_proc p
      WHERE p.oid='sjm_ops.kairos_authorize_v1(text,smallint)'::regprocedure
    """).fetchone()
    check("private authorization helper is postgres-owned, SECURITY DEFINER and search_path locked",
          helper["owner"]=="postgres" and helper["prosecdef"] is True
          and 'search_path=""' in (helper["proconfig"] or []),helper)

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
      "assertions":checks,
      "passed":sum(1 for x in checks if x["passed"]),
      "failed":sum(1 for x in checks if not x["passed"]),
      "failure":failure,
      "ephemeral_database_dropped":database_dropped,
      "production_changed":False,
      "model_only":True,
    }
    REPORT.write_text(json.dumps(report,indent=2,ensure_ascii=False,default=str)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2,ensure_ascii=False,default=str))
if failure is not None or any(not x["passed"] for x in checks):
    raise SystemExit(1)
