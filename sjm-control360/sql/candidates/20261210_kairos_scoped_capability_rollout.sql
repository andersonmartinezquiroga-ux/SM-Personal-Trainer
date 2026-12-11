-- KAIRÓS / CONTROL 360 — ADDITIVE SCOPED CAPABILITY ROLLOUT
-- Candidate only. Never execute against production without explicit approval.
-- This migration does not replace legacy owner RPCs, alter the legacy allowlist,
-- change device ownership, enqueue work, or dispatch any task.
-- Limited users receive only new scoped RPCs. Legacy global endpoints remain
-- protected by the existing single-owner allowlist and device-owner boundary.

BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

DO $preflight$
DECLARE
    v_allowlist_rows integer;
    v_confirmed_owner_rows integer;
    v_enabled_device_owners integer;
    v_matching_device_owners integer;
    v_authenticated oid;
    v_anon oid;
    v_existing_tables integer;
    v_fn record;
    v_table record;
    v_column record;
BEGIN
    IF current_user <> 'postgres' OR session_user <> 'postgres' THEN
        RAISE EXCEPTION 'Stopped: candidate must run as postgres with postgres session_user';
    END IF;

    SELECT oid INTO v_authenticated FROM pg_catalog.pg_roles WHERE rolname='authenticated';
    SELECT oid INTO v_anon FROM pg_catalog.pg_roles WHERE rolname='anon';
    IF v_authenticated IS NULL OR v_anon IS NULL THEN
        RAISE EXCEPTION 'Stopped: expected Supabase API roles are missing';
    END IF;

    SELECT count(*) INTO v_allowlist_rows
    FROM sjm_ops.kairos_mentor_allowed_v1;
    SELECT count(DISTINCT u.id) INTO v_confirmed_owner_rows
    FROM auth.users u
    JOIN sjm_ops.kairos_mentor_allowed_v1 a
      ON a.email_sha256=pg_catalog.encode(
          extensions.digest(pg_catalog.lower(pg_catalog.btrim(u.email)),'sha256'),'hex'
      )
    WHERE u.email_confirmed_at IS NOT NULL
      AND u.is_anonymous=false
      AND u.deleted_at IS NULL
      AND (u.banned_until IS NULL OR u.banned_until<=pg_catalog.statement_timestamp());

    SELECT count(DISTINCT d.owner_id) INTO v_enabled_device_owners
    FROM public.sjm_kairos_phone_devices_v1 d
    WHERE d.enabled=true;

    SELECT count(DISTINCT d.owner_id) INTO v_matching_device_owners
    FROM public.sjm_kairos_phone_devices_v1 d
    JOIN auth.users u ON u.id=d.owner_id
    JOIN sjm_ops.kairos_mentor_allowed_v1 a
      ON a.email_sha256=pg_catalog.encode(
          extensions.digest(pg_catalog.lower(pg_catalog.btrim(u.email)),'sha256'),'hex'
      )
    WHERE d.enabled=true
      AND u.email_confirmed_at IS NOT NULL
      AND u.is_anonymous=false
      AND u.deleted_at IS NULL
      AND (u.banned_until IS NULL OR u.banned_until<=pg_catalog.statement_timestamp());

    IF v_allowlist_rows<>1 OR v_confirmed_owner_rows<>1
       OR v_enabled_device_owners<>1 OR v_matching_device_owners<>1 THEN
        RAISE EXCEPTION
          'Stopped: rollout requires exactly one confirmed allowlisted owner and one matching enabled device owner (allowlist %, confirmed %, devices %, matching %)',
          v_allowlist_rows,v_confirmed_owner_rows,v_enabled_device_owners,v_matching_device_owners;
    END IF;

    IF pg_catalog.to_regclass('sjm_ops.kairos_ui_seen_v1') IS NULL
       OR pg_catalog.to_regclass('sjm_ops.c360_news_reviewed_message_v1') IS NULL
       OR pg_catalog.to_regclass('sjm_ops.mando18') IS NULL
       OR pg_catalog.to_regclass('sjm_ops.c360_radar_resume_latest_v1') IS NULL
       OR pg_catalog.to_regclass('public.sjm_kairos_phone_devices_v1') IS NULL THEN
        RAISE EXCEPTION 'Stopped: one or more reviewed live source objects are missing';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_class c
        WHERE c.oid='sjm_ops.c360_radar_resume_latest_v1'::regclass
          AND c.relkind='v' AND c.relowner='postgres'::pg_catalog.regrole
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_class c
        WHERE c.oid='sjm_ops.mando18'::regclass
          AND c.relkind='r' AND c.relowner='postgres'::pg_catalog.regrole
    ) THEN
        RAISE EXCEPTION 'Stopped: reviewed radar view or global queue owner/kind drifted';
    END IF;

    -- Verify every source column/type consumed by the new RPCs and owner bootstrap.
    FOR v_column IN
      SELECT * FROM (VALUES
        ('sjm_ops.kairos_ui_seen_v1','titular','uuid'),
        ('sjm_ops.kairos_ui_seen_v1','evento','text'),
        ('sjm_ops.c360_news_reviewed_message_v1','gmail_id','text'),
        ('sjm_ops.c360_news_reviewed_message_v1','event_key','text'),
        ('sjm_ops.c360_news_reviewed_message_v1','classification','text'),
        ('sjm_ops.c360_news_reviewed_message_v1','alert_state','text'),
        ('sjm_ops.c360_news_reviewed_message_v1','reviewed_at','timestamp with time zone'),
        ('sjm_ops.c360_news_reviewed_message_v1','kairos_vence','timestamp with time zone'),
        ('sjm_ops.mando18','id','bigint'),
        ('sjm_ops.mando18','radar','integer'),
        ('sjm_ops.mando18','tarea','text'),
        ('sjm_ops.mando18','creado','timestamp with time zone'),
        ('sjm_ops.mando18','evidencia','text'),
        ('sjm_ops.mando18','finalizado','timestamp with time zone'),
        ('sjm_ops.c360_radar_resume_latest_v1','radar_id','smallint'),
        ('sjm_ops.c360_radar_resume_latest_v1','mission','text'),
        ('sjm_ops.c360_radar_resume_latest_v1','execution_state','text'),
        ('sjm_ops.c360_radar_resume_latest_v1','revision','bigint'),
        ('sjm_ops.c360_radar_resume_latest_v1','created_at','timestamp with time zone'),
        ('sjm_ops.c360_radar_resume_latest_v1','summary','jsonb'),
        ('sjm_ops.c360_radar_resume_latest_v1','blockers','text'),
        ('sjm_ops.c360_radar_resume_latest_v1','next_action','text'),
        ('public.sjm_kairos_phone_devices_v1','owner_id','uuid'),
        ('public.sjm_kairos_phone_devices_v1','enabled','boolean'),
        ('auth.users','id','uuid'),
        ('auth.users','email','character varying(255)'),
        ('auth.users','email_confirmed_at','timestamp with time zone'),
        ('auth.users','is_anonymous','boolean'),
        ('auth.users','banned_until','timestamp with time zone'),
        ('auth.users','deleted_at','timestamp with time zone'),
        ('auth.sessions','id','uuid'),
        ('auth.sessions','user_id','uuid'),
        ('auth.sessions','not_after','timestamp with time zone')
      ) AS expected(relation_name,column_name,type_name)
    LOOP
      IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid
        WHERE c.oid=pg_catalog.to_regclass(v_column.relation_name)
          AND a.attname=v_column.column_name
          AND a.attnum>0 AND NOT a.attisdropped
          AND pg_catalog.format_type(a.atttypid,a.atttypmod)=v_column.type_name
      ) THEN
        RAISE EXCEPTION 'Stopped: expected source column %.% with type % is missing or drifted',
          v_column.relation_name,v_column.column_name,v_column.type_name;
      END IF;
    END LOOP;

    IF NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_index i
        WHERE i.indrelid='sjm_ops.kairos_ui_seen_v1'::regclass
          AND i.indisprimary
          AND pg_catalog.pg_get_indexdef(i.indexrelid) LIKE '%(titular, evento)%'
    ) THEN
        RAISE EXCEPTION 'Stopped: existing per-owner alert receipt key is missing';
    END IF;

    FOR v_table IN
        SELECT c.oid,c.relname,c.relowner,c.relrowsecurity
        FROM pg_catalog.pg_class c
        WHERE c.oid IN (
          'sjm_ops.kairos_ui_seen_v1'::regclass,
          'sjm_ops.c360_news_reviewed_message_v1'::regclass,
          'sjm_ops.kairos_mentor_allowed_v1'::regclass
        )
    LOOP
        IF v_table.relowner<>'postgres'::pg_catalog.regrole
           OR NOT v_table.relrowsecurity
           OR EXISTS(SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid=v_table.oid)
           OR EXISTS(
             SELECT 1
             FROM pg_catalog.aclexplode(
               COALESCE(
                 (SELECT c.relacl FROM pg_catalog.pg_class c WHERE c.oid=v_table.oid),
                 pg_catalog.acldefault('r',v_table.relowner)
               )
             ) a
             WHERE a.grantee<>v_table.relowner
           ) THEN
            RAISE EXCEPTION 'Stopped: reviewed private source table % owner/RLS/policy/ACL drifted',v_table.relname;
        END IF;
    END LOOP;

    -- Preserve the existing public owner RPCs unchanged. Their allowlist gate
    -- remains the compatibility boundary while the new scoped endpoints roll out.
    FOR v_fn IN
      SELECT * FROM (VALUES
        ('public.sjm_c360_mobile_read_v1()','search_path=""'),
        ('public.sjm_c360_good_news_v1()','search_path=""'),
        ('public.sjm_kairos_owner_siga_v1(text)','search_path=""'),
        ('public.sjm_kairos_ui_alert_v1(text)','search_path=""'),
        ('public.sjm_mando18(text,integer)','search_path=""'),
        ('public.sjm_mando18_v2(text,integer)','search_path=""'),
        ('public.sjm_mando18_v3(text,integer,text)','search_path=""'),
        ('public.sjm_c360_owner_panel_snapshot_v1()','search_path=pg_catalog')
      ) AS expected(signature,config)
    LOOP
      IF NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_proc p
        WHERE p.oid=pg_catalog.to_regprocedure(v_fn.signature)
          AND p.proowner='postgres'::pg_catalog.regrole
          AND p.prosecdef
          AND p.proconfig @> ARRAY[v_fn.config]::text[]
          AND pg_catalog.has_function_privilege('authenticated',p.oid,'EXECUTE')
          AND NOT pg_catalog.has_function_privilege('anon',p.oid,'EXECUTE')
          AND NOT EXISTS(
            SELECT 1 FROM pg_catalog.aclexplode(
              COALESCE(p.proacl,pg_catalog.acldefault('f',p.proowner))
            ) a WHERE a.grantee NOT IN (p.proowner,v_authenticated)
          )
      ) THEN
        RAISE EXCEPTION 'Stopped: legacy owner RPC % missing or metadata drifted',v_fn.signature;
      END IF;
    END LOOP;

    IF pg_catalog.to_regprocedure('sjm_ops.kairos_authorize_v1(text,smallint)') IS NOT NULL
       OR pg_catalog.to_regprocedure('public.sjm_kairos_ui_alert_v2(text)') IS NOT NULL
       OR pg_catalog.to_regprocedure('public.sjm_kairos_radar_read_v1(smallint)') IS NOT NULL
       OR pg_catalog.to_regprocedure('public.sjm_kairos_queue_read_v1(smallint)') IS NOT NULL
       OR pg_catalog.to_regprocedure('public.sjm_kairos_queue_request_v1(smallint,text)') IS NOT NULL
       OR pg_catalog.to_regprocedure('public.sjm_kairos_queue_review_v1(uuid,text)') IS NOT NULL
       OR pg_catalog.to_regprocedure('public.sjm_kairos_access_admin_v1(uuid,text,smallint,text,timestamp with time zone)') IS NOT NULL
       OR pg_catalog.to_regprocedure('public.sjm_kairos_my_access_v1()') IS NOT NULL
       OR pg_catalog.to_regprocedure('public.sjm_kairos_queue_requests_read_v1(text)') IS NOT NULL
       OR pg_catalog.to_regprocedure('public.sjm_kairos_access_admin_email_v1(text,text,smallint,text,timestamptz)') IS NOT NULL THEN
        RAISE EXCEPTION 'Stopped: one or more new RPC signatures already exist; inspect before continuing';
    END IF;

    SELECT count(*) INTO v_existing_tables
    FROM pg_catalog.pg_class c
    WHERE c.oid IN (
      pg_catalog.to_regclass('sjm_ops.kairos_principal_capabilities_v1'),
      pg_catalog.to_regclass('sjm_ops.kairos_access_audit_v1'),
      pg_catalog.to_regclass('sjm_ops.kairos_queue_requests_v1')
    );
    IF v_existing_tables NOT IN (0,3) THEN
      RAISE EXCEPTION 'Stopped: partial capability-table installation detected';
    END IF;

    IF v_existing_tables=3 THEN
      IF EXISTS (
        SELECT 1 FROM pg_catalog.pg_class c
        WHERE c.oid IN (
          'sjm_ops.kairos_principal_capabilities_v1'::regclass,
          'sjm_ops.kairos_access_audit_v1'::regclass,
          'sjm_ops.kairos_queue_requests_v1'::regclass
        )
        AND (
          c.relowner<>'postgres'::pg_catalog.regrole
          OR NOT c.relrowsecurity
          OR EXISTS(SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid=c.oid)
          OR EXISTS(
            SELECT 1
            FROM pg_catalog.aclexplode(
              COALESCE(c.relacl,pg_catalog.acldefault('r',c.relowner))
            ) a WHERE a.grantee<>c.relowner
          )
        )
      ) THEN
        RAISE EXCEPTION 'Stopped: retained capability tables owner/RLS/policy/ACL drifted';
      END IF;
    END IF;
END;
$preflight$;

CREATE TABLE IF NOT EXISTS sjm_ops.kairos_principal_capabilities_v1 (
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
    CHECK (expires_at IS NULL OR expires_at>granted_at),
    CHECK (
      (capability IN ('radars.read','workqueue.read','workqueue.submit')
        AND radar_scope BETWEEN 1 AND 18)
      OR
      (capability NOT IN ('radars.read','workqueue.read','workqueue.submit')
        AND radar_scope=0)
    )
);

CREATE TABLE IF NOT EXISTS sjm_ops.kairos_access_audit_v1 (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id uuid NOT NULL REFERENCES auth.users(id),
    target_user_id uuid NOT NULL REFERENCES auth.users(id),
    profile text NOT NULL,
    action text NOT NULL CHECK(action IN ('grant','revoke','rollback')),
    radar_scope smallint NOT NULL DEFAULT 0 CHECK(radar_scope BETWEEN 0 AND 18),
    changed_count integer NOT NULL CHECK(changed_count>=0),
    expires_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT pg_catalog.now()
);

CREATE TABLE IF NOT EXISTS sjm_ops.kairos_queue_requests_v1 (
    request_id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
    requester_id uuid NOT NULL REFERENCES auth.users(id),
    radar_id smallint NOT NULL CHECK(radar_id BETWEEN 1 AND 18),
    task text NOT NULL CHECK(task IN ('buscar','depurar','reparar','seguimiento','pendientes')),
    state text NOT NULL DEFAULT 'pending_review'
      CHECK(state IN ('pending_review','approved_for_manual_dispatch','rejected')),
    created_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
    reviewed_by uuid REFERENCES auth.users(id),
    reviewed_at timestamptz
);

CREATE INDEX IF NOT EXISTS kairos_queue_requests_v1_radar_created_idx
  ON sjm_ops.kairos_queue_requests_v1(radar_id,created_at DESC);
CREATE INDEX IF NOT EXISTS kairos_queue_requests_v1_requester_created_idx
  ON sjm_ops.kairos_queue_requests_v1(requester_id,created_at DESC);
CREATE INDEX IF NOT EXISTS kairos_access_audit_v1_target_created_idx
  ON sjm_ops.kairos_access_audit_v1(target_user_id,created_at DESC);

ALTER TABLE sjm_ops.kairos_principal_capabilities_v1 ENABLE ROW LEVEL SECURITY;
ALTER TABLE sjm_ops.kairos_access_audit_v1 ENABLE ROW LEVEL SECURITY;
ALTER TABLE sjm_ops.kairos_queue_requests_v1 ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE sjm_ops.kairos_principal_capabilities_v1 FROM PUBLIC,anon,authenticated;
REVOKE ALL ON TABLE sjm_ops.kairos_access_audit_v1 FROM PUBLIC,anon,authenticated;
REVOKE ALL ON TABLE sjm_ops.kairos_queue_requests_v1 FROM PUBLIC,anon,authenticated;

CREATE FUNCTION sjm_ops.kairos_authorize_v1(
    p_capability text,
    p_radar smallint DEFAULT NULL
)
RETURNS boolean
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_uid uuid:=auth.uid();
    v_session text:=auth.jwt()->>'session_id';
    v_scope smallint;
BEGIN
    IF p_capability IS NULL OR p_capability NOT IN (
      'alerts.read','alerts.acknowledge','radars.read',
      'workqueue.read','workqueue.submit','workqueue.review',
      'dashboard.read','control.siga','control.pause','control.resume',
      'control.decide','owner.panel.read','access.manage'
    ) THEN
      RETURN false;
    END IF;

    IF p_capability IN ('radars.read','workqueue.read','workqueue.submit') THEN
      IF p_radar IS NULL OR p_radar NOT BETWEEN 1 AND 18 THEN RETURN false; END IF;
      v_scope:=p_radar;
    ELSE
      IF p_radar IS NOT NULL THEN RETURN false; END IF;
      v_scope:=0;
    END IF;

    IF v_uid IS NULL
       OR COALESCE(auth.jwt()->>'role','')<>'authenticated'
       OR v_session IS NULL
       OR NOT EXISTS (
         SELECT 1 FROM auth.sessions s
         WHERE s.user_id=v_uid
           AND s.id::text=v_session
           AND (s.not_after IS NULL OR s.not_after>pg_catalog.statement_timestamp())
       )
       OR NOT EXISTS (
         SELECT 1 FROM auth.users u
         WHERE u.id=v_uid
           AND u.email_confirmed_at IS NOT NULL
           AND u.is_anonymous=false
           AND u.deleted_at IS NULL
           AND (u.banned_until IS NULL OR u.banned_until<=pg_catalog.statement_timestamp())
       ) THEN
      RETURN false;
    END IF;

    RETURN EXISTS (
      SELECT 1 FROM sjm_ops.kairos_principal_capabilities_v1 c
      WHERE c.user_id=v_uid
        AND c.capability=p_capability
        AND c.radar_scope=v_scope
        AND c.revoked_at IS NULL
        AND (c.expires_at IS NULL OR c.expires_at>pg_catalog.statement_timestamp())
    );
END;
$function$;

REVOKE ALL ON FUNCTION sjm_ops.kairos_authorize_v1(text,smallint) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION sjm_ops.kairos_authorize_v1(text,smallint) TO postgres;

CREATE FUNCTION public.sjm_kairos_ui_alert_v2(visto text DEFAULT NULL::text)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    u uuid:=auth.uid();
    res jsonb;
BEGIN
    IF NOT sjm_ops.kairos_authorize_v1('alerts.read',NULL) THEN
      RAISE EXCEPTION 'Capacidad alerts.read requerida' USING ERRCODE='42501';
    END IF;

    IF visto IS NOT NULL THEN
      IF NOT sjm_ops.kairos_authorize_v1('alerts.acknowledge',NULL) THEN
        RAISE EXCEPTION 'Capacidad alerts.acknowledge requerida' USING ERRCODE='42501';
      END IF;

      PERFORM 1
      FROM sjm_ops.c360_news_reviewed_message_v1 n
      WHERE n.gmail_id=visto
        AND n.classification='priority'
        AND n.alert_state IN ('pending','reported','owner_seen')
        AND (
          n.kairos_vence IS NULL
          OR n.kairos_vence>pg_catalog.clock_timestamp()
          OR EXISTS (
            SELECT 1 FROM sjm_ops.kairos_ui_seen_v1 s
            WHERE s.titular=u AND s.evento=n.gmail_id
          )
        )
      FOR UPDATE;

      IF NOT FOUND THEN RAISE EXCEPTION 'Evento no disponible'; END IF;

      INSERT INTO sjm_ops.kairos_ui_seen_v1(titular,evento)
      VALUES(u,visto) ON CONFLICT(titular,evento) DO NOTHING;
      -- Never mutate the shared c360_news_reviewed_message_v1.alert_state.
    END IF;

    SELECT COALESCE(
      pg_catalog.jsonb_agg(
        pg_catalog.jsonb_build_object(
          'id',q.gmail_id,
          'vence',q.kairos_vence,
          'urgente',(
            q.event_key LIKE 'urgente:%'
            OR (q.kairos_vence IS NOT NULL AND q.kairos_vence BETWEEN pg_catalog.now()
                AND pg_catalog.now()+interval '48 hours')
          ),
          'empresa',COALESCE(q.kairos_empresa,'Correo prioritario'),
          'resultado',COALESCE(q.kairos_resultado,'Revisar mensaje verificado'),
          'accion',COALESCE(q.kairos_accion,'Abrir correo original'),
          'url','https://mail.google.com/mail/u/0/#all/'||q.gmail_id,
          'fecha',COALESCE(q.kairos_fecha,q.reviewed_at),
          'visto',q.seen,
          'vigente',(
            NOT q.seen AND (q.kairos_vence IS NULL OR q.kairos_vence>pg_catalog.now())
          )
        )
        ORDER BY q.seen,q.kairos_vence NULLS LAST,q.reviewed_at DESC
      ),
      '[]'::jsonb
    )
    INTO res
    FROM (
      SELECT n.*,
        EXISTS(
          SELECT 1 FROM sjm_ops.kairos_ui_seen_v1 s
          WHERE s.titular=u AND s.evento=n.gmail_id
        ) AS seen
      FROM sjm_ops.c360_news_reviewed_message_v1 n
      WHERE n.classification='priority'
        AND n.alert_state IN ('pending','reported','owner_seen')
        AND n.gmail_id ~ '^[a-fA-F0-9]+$'
        AND (
          n.kairos_vence IS NULL
          OR n.kairos_vence>pg_catalog.now()
          OR n.gmail_id=visto
        )
    ) q;

    RETURN res;
END;
$function$;

CREATE FUNCTION public.sjm_kairos_radar_read_v1(p_radar smallint)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE v_result jsonb;
BEGIN
    IF p_radar IS NULL OR p_radar NOT BETWEEN 1 AND 18
       OR NOT sjm_ops.kairos_authorize_v1('radars.read',p_radar) THEN
      RAISE EXCEPTION 'Radar no autorizado' USING ERRCODE='42501';
    END IF;

    SELECT pg_catalog.jsonb_build_object(
      'radar_id',r.radar_id,
      'mission',r.mission,
      'execution_state',r.execution_state,
      'revision',r.revision,
      'created_at',r.created_at,
      'summary',r.summary,
      'blockers',r.blockers,
      'next_action',r.next_action
    )
    INTO v_result
    FROM sjm_ops.c360_radar_resume_latest_v1 r
    WHERE r.radar_id=p_radar;

    RETURN COALESCE(v_result,pg_catalog.jsonb_build_object(
      'radar_id',p_radar,'available',false
    ));
END;
$function$;

CREATE FUNCTION public.sjm_kairos_queue_read_v1(p_radar smallint)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE v_result jsonb;
BEGIN
    IF p_radar IS NULL OR p_radar NOT BETWEEN 1 AND 18
       OR NOT sjm_ops.kairos_authorize_v1('workqueue.read',p_radar) THEN
      RAISE EXCEPTION 'Cola no autorizada' USING ERRCODE='42501';
    END IF;

    SELECT COALESCE(
      pg_catalog.jsonb_agg(
        pg_catalog.jsonb_build_object(
          'id',q.id,'radar',q.radar,'task',q.tarea,
          'created_at',q.creado,'completed_at',q.finalizado,
          'evidence',q.evidencia
        ) ORDER BY q.id DESC
      ),
      '[]'::jsonb
    )
    INTO v_result
    FROM (
      SELECT id,radar,tarea,creado,finalizado,evidencia
      FROM sjm_ops.mando18
      WHERE radar=p_radar
      ORDER BY id DESC
      LIMIT 100
    ) q;

    RETURN v_result;
END;
$function$;

CREATE FUNCTION public.sjm_kairos_queue_request_v1(
    p_radar smallint,
    p_task text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE v_id uuid;
BEGIN
    IF p_radar IS NULL OR p_radar NOT BETWEEN 1 AND 18
       OR NOT sjm_ops.kairos_authorize_v1('workqueue.submit',p_radar) THEN
      RAISE EXCEPTION 'No puede solicitar trabajo para este radar' USING ERRCODE='42501';
    END IF;
    IF p_task IS NULL OR p_task NOT IN ('buscar','depurar','reparar','seguimiento','pendientes') THEN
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
$function$;

CREATE FUNCTION public.sjm_kairos_queue_review_v1(
    p_request_id uuid,
    p_decision text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE v_state text;
BEGIN
    IF NOT sjm_ops.kairos_authorize_v1('workqueue.review',NULL) THEN
      RAISE EXCEPTION 'Revisión reservada al propietario' USING ERRCODE='42501';
    END IF;
    IF p_decision IS NULL OR p_decision NOT IN ('approve','reject') THEN
      RAISE EXCEPTION 'Decisión no válida' USING ERRCODE='22023';
    END IF;

    UPDATE sjm_ops.kairos_queue_requests_v1
    SET state=CASE WHEN p_decision='approve'
                   THEN 'approved_for_manual_dispatch' ELSE 'rejected' END,
        reviewed_by=auth.uid(),
        reviewed_at=pg_catalog.now()
    WHERE request_id=p_request_id AND state='pending_review'
    RETURNING state INTO v_state;

    IF NOT FOUND THEN RAISE EXCEPTION 'Solicitud no disponible' USING ERRCODE='P0002'; END IF;

    RETURN pg_catalog.jsonb_build_object(
      'request_id',p_request_id,'state',v_state,'dispatched',false
    );
END;
$function$;

CREATE FUNCTION public.sjm_kairos_access_admin_v1(
    p_target_user uuid,
    p_profile text,
    p_radar smallint DEFAULT NULL,
    p_action text DEFAULT 'grant',
    p_expires_at timestamptz DEFAULT NULL
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_uid uuid:=auth.uid();
    v_caps text[];
    v_scope smallint;
    v_changed integer:=0;
    v_rows integer:=0;
    v_cap text;
    v_expires timestamptz;
BEGIN
    IF NOT sjm_ops.kairos_authorize_v1('access.manage',NULL) THEN
      RAISE EXCEPTION 'Gestión de accesos reservada al propietario' USING ERRCODE='42501';
    END IF;
    IF p_target_user IS NULL OR p_target_user=v_uid THEN
      RAISE EXCEPTION 'No se permite gestionar la propia cuenta' USING ERRCODE='22023';
    END IF;
    IF NOT EXISTS(
      SELECT 1 FROM auth.users u
      WHERE u.id=p_target_user
        AND u.email_confirmed_at IS NOT NULL
        AND u.is_anonymous=false
        AND u.deleted_at IS NULL
        AND (u.banned_until IS NULL OR u.banned_until<=pg_catalog.statement_timestamp())
    ) THEN
      RAISE EXCEPTION 'La cuenta destino no está confirmada o no está habilitada' USING ERRCODE='22023';
    END IF;
    IF p_action IS NULL OR p_action NOT IN ('grant','revoke') THEN
      RAISE EXCEPTION 'Acción no válida' USING ERRCODE='22023';
    END IF;

    IF p_profile IS NULL THEN RAISE EXCEPTION 'Perfil no delegable' USING ERRCODE='22023'; END IF;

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

    IF p_action='grant' THEN
      v_expires:=COALESCE(p_expires_at,pg_catalog.now()+interval '90 days');
      IF v_expires<=pg_catalog.now()
         OR v_expires>pg_catalog.now()+interval '90 days' THEN
        RAISE EXCEPTION 'El permiso delegado debe vencer dentro de los próximos 90 días' USING ERRCODE='22023';
      END IF;
    END IF;

    FOREACH v_cap IN ARRAY v_caps LOOP
      IF p_action='grant' THEN
        INSERT INTO sjm_ops.kairos_principal_capabilities_v1(
          user_id,capability,radar_scope,granted_by,granted_at,expires_at,revoked_at
        ) VALUES(
          p_target_user,v_cap,v_scope,v_uid,pg_catalog.now(),v_expires,NULL
        )
        ON CONFLICT(user_id,capability,radar_scope) DO UPDATE
        SET granted_by=EXCLUDED.granted_by,
            granted_at=EXCLUDED.granted_at,
            expires_at=EXCLUDED.expires_at,
            revoked_at=NULL;
        v_changed:=v_changed+1;
      ELSE
        UPDATE sjm_ops.kairos_principal_capabilities_v1
        SET revoked_at=pg_catalog.now()
        WHERE user_id=p_target_user
          AND capability=v_cap
          AND radar_scope=v_scope
          AND revoked_at IS NULL;
        GET DIAGNOSTICS v_rows=ROW_COUNT;
        v_changed:=v_changed+v_rows;
      END IF;
    END LOOP;

    INSERT INTO sjm_ops.kairos_access_audit_v1(
      actor_id,target_user_id,profile,action,radar_scope,changed_count,expires_at
    ) VALUES(v_uid,p_target_user,p_profile,p_action,v_scope,v_changed,v_expires);

    RETURN pg_catalog.jsonb_build_object(
      'target_user',p_target_user,'profile',p_profile,'action',p_action,
      'radar_scope',v_scope,'changed_count',v_changed,'expires_at',v_expires
    );
END;
$function$;

CREATE FUNCTION public.sjm_kairos_my_access_v1()
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_uid uuid:=auth.uid();
    v_session text:=auth.jwt()->>'session_id';
    v_caps jsonb;
    v_radars jsonb;
    v_operator_radars jsonb;
BEGIN
    IF v_uid IS NULL
       OR COALESCE(auth.jwt()->>'role','')<>'authenticated'
       OR v_session IS NULL
       OR NOT EXISTS(
         SELECT 1 FROM auth.sessions s
         WHERE s.user_id=v_uid AND s.id::text=v_session
           AND (s.not_after IS NULL OR s.not_after>pg_catalog.statement_timestamp())
       )
       OR NOT EXISTS(
         SELECT 1 FROM auth.users u
         WHERE u.id=v_uid AND u.email_confirmed_at IS NOT NULL
           AND u.is_anonymous=false AND u.deleted_at IS NULL
           AND (u.banned_until IS NULL OR u.banned_until<=pg_catalog.statement_timestamp())
       ) THEN
      RAISE EXCEPTION 'Sesión autenticada no válida' USING ERRCODE='42501';
    END IF;

    SELECT pg_catalog.jsonb_agg(
      pg_catalog.jsonb_build_object(
        'capability',c.capability,
        'radar_scope',c.radar_scope,
        'expires_at',c.expires_at
      ) ORDER BY c.capability,c.radar_scope
    )
    INTO v_caps
    FROM sjm_ops.kairos_principal_capabilities_v1 c
    WHERE c.user_id=v_uid AND c.revoked_at IS NULL
      AND (c.expires_at IS NULL OR c.expires_at>pg_catalog.statement_timestamp());

    IF v_caps IS NULL THEN
      RAISE EXCEPTION 'No hay permisos activos para esta cuenta' USING ERRCODE='42501';
    END IF;

    SELECT COALESCE(pg_catalog.jsonb_agg(x.radar_scope ORDER BY x.radar_scope),'[]'::jsonb)
    INTO v_radars
    FROM (
      SELECT DISTINCT c.radar_scope
      FROM sjm_ops.kairos_principal_capabilities_v1 c
      WHERE c.user_id=v_uid AND c.capability='radars.read'
        AND c.revoked_at IS NULL
        AND (c.expires_at IS NULL OR c.expires_at>pg_catalog.statement_timestamp())
    ) x;

    SELECT COALESCE(pg_catalog.jsonb_agg(x.radar_scope ORDER BY x.radar_scope),'[]'::jsonb)
    INTO v_operator_radars
    FROM (
      SELECT DISTINCT c.radar_scope
      FROM sjm_ops.kairos_principal_capabilities_v1 c
      WHERE c.user_id=v_uid AND c.capability='workqueue.submit'
        AND c.revoked_at IS NULL
        AND (c.expires_at IS NULL OR c.expires_at>pg_catalog.statement_timestamp())
    ) x;

    RETURN pg_catalog.jsonb_build_object(
      'authorized',true,
      'user_id',v_uid,
      'is_owner',sjm_ops.kairos_authorize_v1('access.manage',NULL),
      'can_review_queue',sjm_ops.kairos_authorize_v1('workqueue.review',NULL),
      'can_read_alerts',sjm_ops.kairos_authorize_v1('alerts.read',NULL),
      'can_read_dashboard',sjm_ops.kairos_authorize_v1('dashboard.read',NULL),
      'radars',v_radars,
      'operator_radars',v_operator_radars,
      'capabilities',v_caps
    );
END;
$function$;

CREATE FUNCTION public.sjm_kairos_queue_requests_read_v1(
    p_state text DEFAULT 'pending_review'
)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE v_result jsonb;
BEGIN
    IF NOT sjm_ops.kairos_authorize_v1('workqueue.review',NULL) THEN
      RAISE EXCEPTION 'Revisión reservada al propietario' USING ERRCODE='42501';
    END IF;
    IF p_state IS NULL OR p_state NOT IN
       ('pending_review','approved_for_manual_dispatch','rejected','all') THEN
      RAISE EXCEPTION 'Filtro de estado no válido' USING ERRCODE='22023';
    END IF;

    SELECT COALESCE(
      pg_catalog.jsonb_agg(
        pg_catalog.jsonb_build_object(
          'request_id',q.request_id,
          'requester_id',q.requester_id,
          'radar_id',q.radar_id,
          'task',q.task,
          'state',q.state,
          'created_at',q.created_at,
          'reviewed_by',q.reviewed_by,
          'reviewed_at',q.reviewed_at
        ) ORDER BY q.created_at DESC
      ),
      '[]'::jsonb
    )
    INTO v_result
    FROM (
      SELECT request_id,requester_id,radar_id,task,state,created_at,reviewed_by,reviewed_at
      FROM sjm_ops.kairos_queue_requests_v1
      WHERE p_state='all' OR state=p_state
      ORDER BY created_at DESC
      LIMIT 100
    ) q;

    RETURN v_result;
END;
$function$;

CREATE FUNCTION public.sjm_kairos_access_admin_email_v1(
    p_target_email text,
    p_profile text,
    p_radar smallint DEFAULT NULL,
    p_action text DEFAULT 'grant',
    p_expires_at timestamptz DEFAULT NULL
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_email text:=pg_catalog.lower(pg_catalog.btrim(COALESCE(p_target_email,'')));
    v_target uuid;
    v_count integer;
BEGIN
    IF NOT sjm_ops.kairos_authorize_v1('access.manage',NULL) THEN
      RAISE EXCEPTION 'Gestión de accesos reservada al propietario' USING ERRCODE='42501';
    END IF;
    IF pg_catalog.length(v_email)<5 OR pg_catalog.length(v_email)>254
       OR pg_catalog.position('@' IN v_email)=0 THEN
      RAISE EXCEPTION 'Correo destino no válido' USING ERRCODE='22023';
    END IF;

    SELECT pg_catalog.count(*),(pg_catalog.array_agg(x.id))[1]
    INTO v_count,v_target
    FROM (
      SELECT u.id
      FROM auth.users u
      WHERE pg_catalog.lower(u.email)=v_email
        AND u.email_confirmed_at IS NOT NULL
        AND u.is_anonymous=false
        AND u.deleted_at IS NULL
        AND (u.banned_until IS NULL OR u.banned_until<=pg_catalog.statement_timestamp())
      LIMIT 2
    ) x;

    IF v_count<>1 OR v_target IS NULL THEN
      RAISE EXCEPTION 'Cuenta destino no encontrada o no habilitada' USING ERRCODE='22023';
    END IF;

    RETURN public.sjm_kairos_access_admin_v1(
      v_target,p_profile,p_radar,p_action,p_expires_at
    );
END;
$function$;

REVOKE ALL ON FUNCTION public.sjm_kairos_ui_alert_v2(text) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.sjm_kairos_radar_read_v1(smallint) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.sjm_kairos_queue_read_v1(smallint) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.sjm_kairos_queue_request_v1(smallint,text) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.sjm_kairos_queue_review_v1(uuid,text) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.sjm_kairos_access_admin_v1(uuid,text,smallint,text,timestamptz) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.sjm_kairos_my_access_v1() FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.sjm_kairos_queue_requests_read_v1(text) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.sjm_kairos_access_admin_email_v1(text,text,smallint,text,timestamptz) FROM PUBLIC,anon,authenticated;

GRANT EXECUTE ON FUNCTION public.sjm_kairos_ui_alert_v2(text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_kairos_radar_read_v1(smallint) TO authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_kairos_queue_read_v1(smallint) TO authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_kairos_queue_request_v1(smallint,text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_kairos_queue_review_v1(uuid,text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_kairos_access_admin_v1(uuid,text,smallint,text,timestamptz) TO authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_kairos_my_access_v1() TO authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_kairos_queue_requests_read_v1(text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_kairos_access_admin_email_v1(text,text,smallint,text,timestamptz) TO authenticated;

-- Bootstrap only the one existing, confirmed, allowlisted owner who also owns
-- the sole enabled phone device. This does not add anyone to the legacy allowlist.
WITH owner_user AS (
  SELECT DISTINCT u.id
  FROM auth.users u
  JOIN sjm_ops.kairos_mentor_allowed_v1 a
    ON a.email_sha256=pg_catalog.encode(
      extensions.digest(pg_catalog.lower(pg_catalog.btrim(u.email)),'sha256'),'hex'
    )
  JOIN public.sjm_kairos_phone_devices_v1 d ON d.owner_id=u.id AND d.enabled=true
  WHERE u.email_confirmed_at IS NOT NULL
    AND u.is_anonymous=false
    AND u.deleted_at IS NULL
    AND (u.banned_until IS NULL OR u.banned_until<=pg_catalog.statement_timestamp())
),
global_caps(capability) AS (
  VALUES
    ('alerts.read'),('alerts.acknowledge'),('workqueue.review'),
    ('dashboard.read'),('control.siga'),('control.pause'),
    ('control.resume'),('control.decide'),('owner.panel.read'),('access.manage')
),
owner_grants AS (
  SELECT o.id,g.capability,0::smallint AS radar_scope
  FROM owner_user o CROSS JOIN global_caps g
  UNION ALL
  SELECT o.id,c.capability,r.radar::smallint
  FROM owner_user o
  CROSS JOIN pg_catalog.generate_series(1,18) AS r(radar)
  CROSS JOIN (VALUES ('radars.read'),('workqueue.read'),('workqueue.submit')) c(capability)
)
INSERT INTO sjm_ops.kairos_principal_capabilities_v1(
  user_id,capability,radar_scope,granted_by,granted_at,expires_at,revoked_at
)
SELECT g.id,g.capability,g.radar_scope,g.id,pg_catalog.now(),NULL,NULL
FROM owner_grants g
ON CONFLICT(user_id,capability,radar_scope) DO NOTHING;

COMMENT ON FUNCTION public.sjm_kairos_ui_alert_v2(text) IS
  'Scoped KAIRÓS alerts. Uses per-user kairos_ui_seen_v1 receipts and never updates shared alert_state.';
COMMENT ON FUNCTION public.sjm_kairos_radar_read_v1(smallint) IS
  'Reads only the exact radar granted by radars.read.';
COMMENT ON FUNCTION public.sjm_kairos_queue_read_v1(smallint) IS
  'Reads at most 100 queue rows for the exact radar granted by workqueue.read.';
COMMENT ON FUNCTION public.sjm_kairos_queue_request_v1(smallint,text) IS
  'Creates a pending-review request only; never inserts into or dispatches the legacy global queue.';
COMMENT ON FUNCTION public.sjm_kairos_queue_review_v1(uuid,text) IS
  'Owner-only review; approval marks manual dispatch eligibility and does not dispatch.';
COMMENT ON FUNCTION public.sjm_kairos_access_admin_v1(uuid,text,smallint,text,timestamptz) IS
  'Owner-only delegation of alerts_viewer, radar_viewer, and radar_operator for at most 90 days.';
COMMENT ON FUNCTION public.sjm_kairos_my_access_v1() IS
  'Returns only the authenticated caller own active capabilities and assigned radar scopes.';
COMMENT ON FUNCTION public.sjm_kairos_queue_requests_read_v1(text) IS
  'Owner-only read of scoped queue requests; no dispatch or state changes.';
COMMENT ON FUNCTION public.sjm_kairos_access_admin_email_v1(text,text,smallint,text,timestamptz) IS
  'Owner-only safe-profile delegation by confirmed email; does not expose target account details.';

DO $postflight$
DECLARE
    v_owner uuid;
    v_active_owner_caps integer;
    v_table_count integer;
    v_fn record;
    v_authenticated oid;
    v_anon oid;
BEGIN
    SELECT oid INTO v_authenticated FROM pg_catalog.pg_roles WHERE rolname='authenticated';
    SELECT oid INTO v_anon FROM pg_catalog.pg_roles WHERE rolname='anon';

    SELECT u.id INTO v_owner
    FROM auth.users u
    JOIN sjm_ops.kairos_mentor_allowed_v1 a
      ON a.email_sha256=pg_catalog.encode(
        extensions.digest(pg_catalog.lower(pg_catalog.btrim(u.email)),'sha256'),'hex'
      )
    JOIN public.sjm_kairos_phone_devices_v1 d ON d.owner_id=u.id AND d.enabled=true
    WHERE u.email_confirmed_at IS NOT NULL AND u.is_anonymous=false
      AND u.deleted_at IS NULL
      AND (u.banned_until IS NULL OR u.banned_until<=pg_catalog.statement_timestamp());

    SELECT count(*) INTO v_active_owner_caps
    FROM sjm_ops.kairos_principal_capabilities_v1 c
    WHERE c.user_id=v_owner AND c.revoked_at IS NULL
      AND c.expires_at IS NULL;

    IF v_owner IS NULL OR v_active_owner_caps<>64 THEN
      RAISE EXCEPTION 'Postflight failed: the unique owner must have exactly 64 active non-expiring capabilities; got %',v_active_owner_caps;
    END IF;

    SELECT count(*) INTO v_table_count
    FROM pg_catalog.pg_class c
    WHERE c.oid IN (
      'sjm_ops.kairos_principal_capabilities_v1'::regclass,
      'sjm_ops.kairos_access_audit_v1'::regclass,
      'sjm_ops.kairos_queue_requests_v1'::regclass
    )
      AND c.relowner='postgres'::pg_catalog.regrole
      AND c.relrowsecurity
      AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid=c.oid)
      AND NOT EXISTS(
        SELECT 1 FROM pg_catalog.aclexplode(
          COALESCE(c.relacl,pg_catalog.acldefault('r',c.relowner))
        ) a WHERE a.grantee<>c.relowner
      );
    IF v_table_count<>3 THEN
      RAISE EXCEPTION 'Postflight failed: private tables owner/RLS/policy/ACL boundary invalid';
    END IF;

    FOR v_fn IN
      SELECT * FROM (VALUES
        ('public.sjm_kairos_ui_alert_v2(text)'),
        ('public.sjm_kairos_radar_read_v1(smallint)'),
        ('public.sjm_kairos_queue_read_v1(smallint)'),
        ('public.sjm_kairos_queue_request_v1(smallint,text)'),
        ('public.sjm_kairos_queue_review_v1(uuid,text)'),
        ('public.sjm_kairos_access_admin_v1(uuid,text,smallint,text,timestamptz)'),
        ('public.sjm_kairos_my_access_v1()'),
        ('public.sjm_kairos_queue_requests_read_v1(text)'),
        ('public.sjm_kairos_access_admin_email_v1(text,text,smallint,text,timestamptz)')
      ) AS expected(signature)
    LOOP
      IF NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_proc p
        WHERE p.oid=pg_catalog.to_regprocedure(v_fn.signature)
          AND p.proowner='postgres'::pg_catalog.regrole
          AND p.prosecdef
          AND p.proconfig @> ARRAY['search_path=""']::text[]
          AND pg_catalog.has_function_privilege('authenticated',p.oid,'EXECUTE')
          AND NOT pg_catalog.has_function_privilege('anon',p.oid,'EXECUTE')
          AND NOT EXISTS(
            SELECT 1 FROM pg_catalog.aclexplode(
              COALESCE(p.proacl,pg_catalog.acldefault('f',p.proowner))
            ) a WHERE a.grantee NOT IN (p.proowner,v_authenticated)
          )
      ) THEN
        RAISE EXCEPTION 'Postflight failed: new RPC % owner/security/search_path/ACL invalid',v_fn.signature;
      END IF;
    END LOOP;

    IF EXISTS(
      SELECT 1 FROM pg_catalog.pg_proc p
      WHERE p.oid='sjm_ops.kairos_authorize_v1(text,smallint)'::regprocedure
        AND (
          p.proowner<>'postgres'::pg_catalog.regrole
          OR NOT p.prosecdef
          OR NOT p.proconfig @> ARRAY['search_path=""']::text[]
          OR pg_catalog.has_function_privilege('authenticated',p.oid,'EXECUTE')
          OR pg_catalog.has_function_privilege('anon',p.oid,'EXECUTE')
        )
    ) THEN
      RAISE EXCEPTION 'Postflight failed: private authorization helper ACL/security invalid';
    END IF;
END;
$postflight$;

COMMIT;
