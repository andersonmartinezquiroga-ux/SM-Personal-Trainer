-- KAIRÓS PER-OWNER ALERT READ STATE — EMERGENCY FUNCTION ROLLBACK
-- Restores the exact captured single-owner RPC body. This intentionally
-- reintroduces global owner_seen semantics and is safe only after the
-- allowlist has been returned to exactly one authorized owner.
-- Preserves kairos_ui_seen_v1 and every existing per-owner receipt row.

BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

DO $preflight$
DECLARE
    v_function oid;
    v_authenticated oid;
    v_source text;
BEGIN
    IF current_user <> 'postgres' OR session_user <> 'postgres' THEN
        RAISE EXCEPTION 'Stopped: rollback only as postgres with postgres session_user';
    END IF;

    SELECT oid INTO v_authenticated
    FROM pg_catalog.pg_roles
    WHERE rolname = 'authenticated';

    SELECT p.oid, lower(p.prosrc)
      INTO v_function, v_source
    FROM pg_catalog.pg_proc p
    WHERE p.oid = pg_catalog.to_regprocedure(
        'public.sjm_kairos_ui_alert_v1(text)'
    );

    IF v_function IS NULL
       OR NOT EXISTS (
           SELECT 1 FROM pg_catalog.pg_proc p
           WHERE p.oid = v_function
             AND p.proowner = 'postgres'::pg_catalog.regrole
             AND p.prosecdef
             AND p.proconfig @> ARRAY['search_path=""']::text[]
       ) THEN
        RAISE EXCEPTION 'Stopped: function owner/security mode/search_path drifted';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_proc p
        CROSS JOIN LATERAL pg_catalog.aclexplode(
            COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner))
        ) a
        WHERE p.oid = v_function
          AND a.grantee NOT IN (p.proowner, v_authenticated)
    ) OR NOT pg_catalog.has_function_privilege(
        'authenticated', v_function, 'EXECUTE'
    ) THEN
        RAISE EXCEPTION 'Stopped: function ACL is not the reviewed owner + authenticated contract';
    END IF;

    IF pg_catalog.strpos(
        v_source,
        'update sjm_ops.c360_news_reviewed_message_v1'
    ) <> 0 OR pg_catalog.strpos(
        v_source,
        's.titular = u'
    ) = 0 OR pg_catalog.strpos(
        v_source,
        's.evento = n.gmail_id'
    ) = 0 THEN
        RAISE EXCEPTION 'Stopped: live function is not the reviewed per-owner candidate';
    END IF;

    IF (
        SELECT count(*)
        FROM sjm_ops.kairos_mentor_allowed_v1
    ) <> 1 THEN
        RAISE EXCEPTION 'Stopped: rollback is permitted only with exactly one authorized KAIRÓS owner; disable multi-owner access first';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_class c
        WHERE c.oid = pg_catalog.to_regclass('sjm_ops.c360_news_reviewed_message_v1')
          AND c.relowner = 'postgres'::pg_catalog.regrole
          AND c.relrowsecurity
          AND NOT EXISTS (
              SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid = c.oid
          )
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_class c
        WHERE c.oid = pg_catalog.to_regclass('sjm_ops.kairos_ui_seen_v1')
          AND c.relowner = 'postgres'::pg_catalog.regrole
          AND c.relrowsecurity
          AND NOT EXISTS (
              SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid = c.oid
          )
    ) THEN
        RAISE EXCEPTION 'Stopped: private alert table owner/RLS/policy state drifted';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_class c
        CROSS JOIN LATERAL pg_catalog.aclexplode(
            COALESCE(c.relacl, pg_catalog.acldefault('r', c.relowner))
        ) a
        WHERE c.oid IN (
            pg_catalog.to_regclass('sjm_ops.c360_news_reviewed_message_v1'),
            pg_catalog.to_regclass('sjm_ops.kairos_ui_seen_v1')
        )
          AND a.grantee <> c.relowner
    ) THEN
        RAISE EXCEPTION 'Stopped: private alert tables have unexpected non-owner grants';
    END IF;
END;
$preflight$;

-- Captured original live definition, before the per-owner correction.
CREATE OR REPLACE FUNCTION public.sjm_kairos_ui_alert_v1(visto text DEFAULT NULL::text)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
declare u uuid:=auth.uid(); res jsonb;
begin
perform public.sjm_c360_mobile_read_v1();
if u is null then raise exception 'Sesión requerida'; end if;
if visto is not null then
perform 1 from sjm_ops.c360_news_reviewed_message_v1 where gmail_id=visto and classification='priority' and alert_state in ('pending','reported','owner_seen') and (alert_state='owner_seen' or kairos_vence is null or kairos_vence>clock_timestamp()) for update;
if not found then raise exception 'Evento no disponible';end if;
insert into sjm_ops.kairos_ui_seen_v1(titular,evento) values(u,visto) on conflict do nothing;
update sjm_ops.c360_news_reviewed_message_v1 set alert_state='owner_seen' where gmail_id=visto and alert_state in ('pending','reported');
end if;
select coalesce(jsonb_agg(jsonb_build_object('id',gmail_id,'vence',kairos_vence,'urgente',(event_key like 'urgente:%' or (kairos_vence is not null and kairos_vence between now() and now()+interval '48 hours')),'empresa',coalesce(kairos_empresa,'Correo prioritario'),'resultado',coalesce(kairos_resultado,'Revisar mensaje verificado'),'accion',coalesce(kairos_accion,'Abrir correo original'),'url','https://mail.google.com/mail/u/0/#all/'||gmail_id,'fecha',coalesce(kairos_fecha,reviewed_at),'visto',seen,'vigente',not seen and (kairos_vence is null or kairos_vence>now())) order by seen,kairos_vence nulls last,reviewed_at desc),'[]'::jsonb) into res from (select n.*,alert_state='owner_seen' or exists(select 1 from sjm_ops.kairos_ui_seen_v1 s where s.titular=u and s.evento=n.gmail_id) seen from sjm_ops.c360_news_reviewed_message_v1 n where classification='priority' and alert_state in ('pending','reported','owner_seen') and gmail_id ~ '^[a-fA-F0-9]+$' and (kairos_vence is null or kairos_vence>now() or gmail_id=visto)) q;
return res;end;$function$;

-- The original production function had no comment.
COMMENT ON FUNCTION public.sjm_kairos_ui_alert_v1(text) IS NULL;

DO $postflight$
DECLARE
    v_function oid;
    v_authenticated oid;
    v_source text;
BEGIN
    SELECT oid INTO v_authenticated
    FROM pg_catalog.pg_roles
    WHERE rolname = 'authenticated';

    SELECT p.oid, lower(p.prosrc)
      INTO v_function, v_source
    FROM pg_catalog.pg_proc p
    WHERE p.oid = pg_catalog.to_regprocedure(
        'public.sjm_kairos_ui_alert_v1(text)'
    );

    IF v_function IS NULL OR NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_proc p
        WHERE p.oid = v_function
          AND p.proowner = 'postgres'::pg_catalog.regrole
          AND p.prosecdef
          AND p.proconfig @> ARRAY['search_path=""']::text[]
    ) THEN
        RAISE EXCEPTION 'Postflight failed: original function metadata was not restored';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_proc p
        CROSS JOIN LATERAL pg_catalog.aclexplode(
            COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner))
        ) a
        WHERE p.oid = v_function
          AND a.grantee NOT IN (p.proowner, v_authenticated)
    ) OR NOT pg_catalog.has_function_privilege(
        'authenticated', v_function, 'EXECUTE'
    ) THEN
        RAISE EXCEPTION 'Postflight failed: function ACL changed';
    END IF;

    IF pg_catalog.strpos(
        v_source,
        'update sjm_ops.c360_news_reviewed_message_v1 set alert_state='
    ) = 0 OR pg_catalog.strpos(
        v_source,
        'alert_state=''owner_seen'' or exists'
    ) = 0 THEN
        RAISE EXCEPTION 'Postflight failed: captured original function body was not restored';
    END IF;
END;
$postflight$;

COMMIT;
