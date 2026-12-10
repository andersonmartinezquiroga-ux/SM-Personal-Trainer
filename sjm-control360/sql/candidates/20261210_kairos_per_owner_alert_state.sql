-- KAIROS PER-OWNER ALERT READ STATE
-- Candidate only. Apply to production only after explicit approval and a
-- separately reviewed maintenance window. This file changes one RPC only.
-- Shared message classification/state remains global; read acknowledgements
-- are sourced exclusively from (titular, evento) in kairos_ui_seen_v1.

BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

DO $preflight$
DECLARE
    v_function oid;
    v_owner oid;
    v_authenticated oid;
    v_source text;
    v_table record;
BEGIN
    IF current_user <> 'postgres' OR session_user <> 'postgres' THEN
        RAISE EXCEPTION 'Stopped: apply only as postgres with postgres session_user';
    END IF;

    SELECT oid INTO v_authenticated
    FROM pg_catalog.pg_roles
    WHERE rolname = 'authenticated';

    IF v_authenticated IS NULL THEN
        RAISE EXCEPTION 'Stopped: authenticated role is missing';
    END IF;

    SELECT p.oid, p.proowner, lower(p.prosrc)
      INTO v_function, v_owner, v_source
    FROM pg_catalog.pg_proc p
    WHERE p.oid = pg_catalog.to_regprocedure(
        'public.sjm_kairos_ui_alert_v1(text)'
    );

    IF v_function IS NULL THEN
        RAISE EXCEPTION 'Stopped: expected RPC signature is missing';
    END IF;

    IF v_owner <> 'postgres'::pg_catalog.regrole
       OR NOT EXISTS (
           SELECT 1
           FROM pg_catalog.pg_proc p
           WHERE p.oid = v_function
             AND p.prosecdef
             AND p.proconfig @> ARRAY['search_path=""']::text[]
       ) THEN
        RAISE EXCEPTION 'Stopped: function owner, SECURITY DEFINER mode or locked search_path drifted';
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
        'update sjm_ops.c360_news_reviewed_message_v1 set alert_state='
    ) = 0 OR pg_catalog.strpos(
        v_source,
        'alert_state=''owner_seen'' or exists'
    ) = 0 THEN
        RAISE EXCEPTION 'Stopped: live function body differs from the reviewed global-seen baseline';
    END IF;

    FOR v_table IN
        SELECT c.oid, c.relname, c.relowner, c.relrowsecurity
        FROM pg_catalog.pg_class c
        WHERE c.oid IN (
            pg_catalog.to_regclass('sjm_ops.c360_news_reviewed_message_v1'),
            pg_catalog.to_regclass('sjm_ops.kairos_ui_seen_v1')
        )
    LOOP
        IF v_table.relowner <> 'postgres'::pg_catalog.regrole
           OR NOT v_table.relrowsecurity
           OR EXISTS (
               SELECT 1
               FROM pg_catalog.pg_policy p
               WHERE p.polrelid = v_table.oid
           ) THEN
            RAISE EXCEPTION 'Stopped: private table % owner/RLS/policy state drifted', v_table.relname;
        END IF;
    END LOOP;

    IF (
        SELECT count(*)
        FROM pg_catalog.pg_class c
        WHERE c.oid IN (
            pg_catalog.to_regclass('sjm_ops.c360_news_reviewed_message_v1'),
            pg_catalog.to_regclass('sjm_ops.kairos_ui_seen_v1')
        )
    ) <> 2 THEN
        RAISE EXCEPTION 'Stopped: one or more expected private tables are missing';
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
        RAISE EXCEPTION 'Stopped: private tables have unexpected non-owner grants';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_index i
        WHERE i.indrelid = pg_catalog.to_regclass('sjm_ops.kairos_ui_seen_v1')
          AND i.indisprimary
          AND pg_catalog.pg_get_indexdef(i.indexrelid) LIKE '%(titular, evento)%'
    ) THEN
        RAISE EXCEPTION 'Stopped: per-owner seen table lacks the reviewed (titular, evento) primary key';
    END IF;
END;
$preflight$;

CREATE OR REPLACE FUNCTION public.sjm_kairos_ui_alert_v1(
    visto text DEFAULT NULL::text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    u uuid := auth.uid();
    res jsonb;
BEGIN
    PERFORM public.sjm_c360_mobile_read_v1();

    IF u IS NULL THEN
        RAISE EXCEPTION 'Sesión requerida';
    END IF;

    IF visto IS NOT NULL THEN
        -- Acknowledge only this user's event. A previously acknowledged event
        -- may still be reopened by the same user after expiry; another user
        -- cannot use that acknowledgement to bypass expiry.
        PERFORM 1
        FROM sjm_ops.c360_news_reviewed_message_v1 n
        WHERE n.gmail_id = visto
          AND n.classification = 'priority'
          AND n.alert_state IN ('pending', 'reported', 'owner_seen')
          AND (
              n.kairos_vence IS NULL
              OR n.kairos_vence > pg_catalog.clock_timestamp()
              OR EXISTS (
                  SELECT 1
                  FROM sjm_ops.kairos_ui_seen_v1 s
                  WHERE s.titular = u
                    AND s.evento = n.gmail_id
              )
          )
        FOR UPDATE;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Evento no disponible';
        END IF;

        INSERT INTO sjm_ops.kairos_ui_seen_v1 (titular, evento)
        VALUES (u, visto)
        ON CONFLICT (titular, evento) DO NOTHING;

        -- Deliberately do not update c360_news_reviewed_message_v1.alert_state:
        -- that column describes shared workflow state, not a user's read state.
    END IF;

    SELECT COALESCE(
        pg_catalog.jsonb_agg(
            pg_catalog.jsonb_build_object(
                'id', q.gmail_id,
                'vence', q.kairos_vence,
                'urgente', (
                    q.event_key LIKE 'urgente:%'
                    OR (
                        q.kairos_vence IS NOT NULL
                        AND q.kairos_vence BETWEEN pg_catalog.now()
                            AND pg_catalog.now() + interval '48 hours'
                    )
                ),
                'empresa', COALESCE(q.kairos_empresa, 'Correo prioritario'),
                'resultado', COALESCE(q.kairos_resultado, 'Revisar mensaje verificado'),
                'accion', COALESCE(q.kairos_accion, 'Abrir correo original'),
                'url', 'https://mail.google.com/mail/u/0/#all/' || q.gmail_id,
                'fecha', COALESCE(q.kairos_fecha, q.reviewed_at),
                'visto', q.seen,
                'vigente', (
                    NOT q.seen
                    AND (
                        q.kairos_vence IS NULL
                        OR q.kairos_vence > pg_catalog.now()
                    )
                )
            )
            ORDER BY q.seen, q.kairos_vence NULLS LAST, q.reviewed_at DESC
        ),
        '[]'::jsonb
    )
    INTO res
    FROM (
        SELECT
            n.*,
            EXISTS (
                SELECT 1
                FROM sjm_ops.kairos_ui_seen_v1 s
                WHERE s.titular = u
                  AND s.evento = n.gmail_id
            ) AS seen
        FROM sjm_ops.c360_news_reviewed_message_v1 n
        WHERE n.classification = 'priority'
          AND n.alert_state IN ('pending', 'reported', 'owner_seen')
          AND n.gmail_id ~ '^[a-fA-F0-9]+$'
          AND (
              n.kairos_vence IS NULL
              OR n.kairos_vence > pg_catalog.now()
              OR n.gmail_id = visto
          )
    ) q;

    RETURN res;
END;
$function$;

COMMENT ON FUNCTION public.sjm_kairos_ui_alert_v1(text) IS
    'Returns shared priority alerts with per-owner read state from sjm_ops.kairos_ui_seen_v1. Does not mutate shared alert_state.';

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
        SELECT 1
        FROM pg_catalog.pg_proc p
        WHERE p.oid = v_function
          AND p.proowner = 'postgres'::pg_catalog.regrole
          AND p.prosecdef
          AND p.proconfig @> ARRAY['search_path=""']::text[]
    ) THEN
        RAISE EXCEPTION 'Postflight failed: function owner/security mode/search_path changed';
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
        'update sjm_ops.c360_news_reviewed_message_v1'
    ) <> 0 OR pg_catalog.strpos(
        v_source,
        's.titular = u'
    ) = 0 OR pg_catalog.strpos(
        v_source,
        's.evento = n.gmail_id'
    ) = 0 THEN
        RAISE EXCEPTION 'Postflight failed: per-owner state or no-global-update invariant missing';
    END IF;
END;
$postflight$;

COMMIT;
