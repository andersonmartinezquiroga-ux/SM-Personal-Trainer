-- FUNCTIONAL ROLLBACK ONLY — operator approval required.
-- Restores the exact live selector logic captured on 2026-12-10.
-- Preserves the append-only assignment event table, its rows, and its guard
-- triggers. It appends a PAUSED event so a later re-application cannot
-- silently reactivate an older ACTIVE event.
-- Does not write a continuity checkpoint, change cron, or deploy anything.
--
-- Execute only as the current owner (production snapshot: postgres) after
-- confirming the current candidate selectors and latest legacy checkpoint.
-- This script is transactional and fails closed on drift.

BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';

DO $preflight$
DECLARE
    v_owner oid;
    v_table oid;
    v_operational oid;
    v_relay oid;
BEGIN
    SELECT oid INTO v_owner
    FROM pg_catalog.pg_roles
    WHERE rolname = current_user;

    IF v_owner IS NULL THEN
        RAISE EXCEPTION 'Rollback owner role % does not exist', current_user;
    END IF;

    SELECT p.oid INTO v_operational
    FROM pg_catalog.pg_proc p
    WHERE p.oid = pg_catalog.to_regprocedure(
        'sjm_ops.radar_mundial_operational_batch_v2(text)'
    );

    SELECT p.oid INTO v_relay
    FROM pg_catalog.pg_proc p
    WHERE p.oid = pg_catalog.to_regprocedure(
        'sjm_ops.radar_mundial_relevo_lote_v1(text)'
    );

    IF v_operational IS NULL OR v_relay IS NULL THEN
        RAISE EXCEPTION 'Rollback stopped: expected live selector signatures are missing';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_proc p
        WHERE p.oid IN (v_operational, v_relay)
          AND (p.proowner <> v_owner OR p.prosecdef)
    ) THEN
        RAISE EXCEPTION 'Rollback stopped: selector owner/security mode drifted from the captured postgres-owned INVOKER contract';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_proc p
        CROSS JOIN LATERAL pg_catalog.aclexplode(
            COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner))
        ) a
        WHERE p.oid IN (v_operational, v_relay)
          AND (a.grantee <> v_owner OR a.privilege_type <> 'EXECUTE')
    ) THEN
        RAISE EXCEPTION 'Rollback stopped: selector EXECUTE ACL is no longer owner-only';
    END IF;

    IF pg_catalog.strpos(
        pg_catalog.pg_get_functiondef(v_operational),
        'c360_america_relay_assignment_event_v1'
    ) = 0
       OR pg_catalog.strpos(
        pg_catalog.pg_get_functiondef(v_relay),
        'c360_america_relay_assignment_event_v1'
    ) = 0
       OR pg_catalog.strpos(
        pg_catalog.lower(pg_catalog.pg_get_functiondef(v_operational)),
        'join sjm_ops.mando18_disponibles'
    ) = 0 THEN
        RAISE EXCEPTION 'Rollback stopped: selector bodies do not match the reviewed candidate';
    END IF;

    SELECT c.oid INTO v_table
    FROM pg_catalog.pg_class c
    WHERE c.oid = pg_catalog.to_regclass(
        'sjm_ops.c360_route_assignment_events_v1'
    );

    IF v_table IS NULL THEN
        RAISE EXCEPTION 'Rollback stopped: append-only assignment event table is missing';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_class c
        WHERE c.oid = v_table
          AND (c.relowner <> v_owner OR NOT c.relrowsecurity)
    ) THEN
        RAISE EXCEPTION 'Rollback stopped: assignment table owner/RLS state drifted';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_class c
        CROSS JOIN LATERAL pg_catalog.aclexplode(
            COALESCE(c.relacl, pg_catalog.acldefault('r', c.relowner))
        ) a
        WHERE c.oid = v_table
          AND a.grantee <> v_owner
    ) THEN
        RAISE EXCEPTION 'Rollback stopped: assignment table has unexpected non-owner grants';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_policy p
        WHERE p.polrelid = v_table
    ) THEN
        RAISE EXCEPTION 'Rollback stopped: assignment table has an unexpected RLS policy';
    END IF;

    IF pg_catalog.to_regprocedure(
        'sjm_ops.c360_america_relay_assignment_event_v1()'
    ) IS NULL
       OR pg_catalog.to_regprocedure(
        'sjm_ops.c360_route_assignment_event_guard_v1()'
    ) IS NULL THEN
        RAISE EXCEPTION 'Rollback stopped: reviewed helper/guard functions are missing';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_trigger t
        WHERE t.tgrelid = v_table
          AND t.tgname = 'c360_route_assignment_events_guard_v1'
          AND NOT t.tgisinternal
          AND t.tgenabled IN ('O', 'A')
    ) OR NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_trigger t
        WHERE t.tgrelid = v_table
          AND t.tgname = 'c360_route_assignment_events_truncate_guard_v1'
          AND NOT t.tgisinternal
          AND t.tgenabled IN ('O', 'A')
    ) THEN
        RAISE EXCEPTION 'Rollback stopped: append-only event guard triggers are missing or disabled';
    END IF;

    -- The legacy relay selector reads the latest checkpoint directly. If that
    -- checkpoint explicitly says America is active, restoring legacy logic
    -- could reactivate America. Never create or rewrite a checkpoint here.
    IF EXISTS (
        SELECT 1
        FROM (
            SELECT summary
            FROM sjm_ops.control_continuity_checkpoints_v1
            ORDER BY revision DESC
            LIMIT 1
        ) latest
        WHERE latest.summary->'america_exclusive_assignment_v1'->>'state' = 'active'
          AND latest.summary->'america_exclusive_assignment_v1'->>'worker' = 'cierre'
    ) THEN
        RAISE EXCEPTION 'Rollback stopped: latest legacy checkpoint still explicitly activates America; separate authorization is required';
    END IF;
END;
$preflight$;

-- Exact original live operational selector captured from pg_get_functiondef.
CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_operational_batch_v2(p_route text)
RETURNS TABLE(
    order_id bigint,
    radar_id integer,
    mission text,
    tarea text,
    route text,
    last_advance_at timestamp with time zone,
    last_reference text,
    last_hint text,
    closure_candidates jsonb
)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path TO ''
AS $function$
WITH latest AS MATERIALIZED (
 -- Preserve the latest explicitly recorded America assignment across unrelated global checkpoints.
 -- An explicit newer key with null/inactive values revokes the assignment; omission does not.
 SELECT
  summary->'america_exclusive_assignment_v1'->>'state' state,
  summary->'america_exclusive_assignment_v1'->>'worker' worker,
  summary->'america_exclusive_assignment_v1'->>'original_standby_verified' standby_verified
 FROM sjm_ops.control_continuity_checkpoints_v1
 WHERE summary ? 'america_exclusive_assignment_v1'
 ORDER BY revision DESC LIMIT 1
), orders AS MATERIALIZED (
 SELECT r.* FROM sjm_ops.c360_mando18_routing_v1 r
 JOIN sjm_ops.mando18_disponibles d ON d.id=r.order_id AND d.radar=r.radar_id
 LEFT JOIN latest l ON true
 WHERE r.route=p_route AND (p_route IN ('cierre','europa_mena','asia_africa') OR (p_route='america' AND l.state='active' AND l.worker='cierre' AND l.standby_verified='true'))
 ORDER BY r.last_evidence_at NULLS FIRST,r.route_priority,r.order_id LIMIT 6
), pending AS MATERIALIZED (
 SELECT q.source_system,q.source_id,q.resolved_radar,q.organization,q.opportunity,q.official_url,q.next_action,q.permiso_ejecucion,q.deadline,q.last_changed_at
 FROM sjm_ops.control360_radar_queue_reconciled_v4 q WHERE p_route='cierre' AND q.pendiente_de_gestion_corregido IS TRUE AND q.resolved_radar IN (SELECT o.radar_id FROM orders o)
)
SELECT o.order_id,o.radar_id,o.mission,o.tarea,o.route,a.fecha,a.referencia,left(a.detalle,240),
 CASE WHEN p_route='cierre' THEN coalesce((SELECT jsonb_agg(to_jsonb(x)) FROM (
 SELECT p.source_system,p.source_id,p.organization,left(p.opportunity,110) opportunity,p.official_url,left(p.next_action,200) next_action,p.permiso_ejecucion,p.deadline,
 sjm_ops.c360_radar_claim_gate_v1(p.source_system,p.source_id,p.resolved_radar) AS claim_gate
 FROM pending p WHERE p.resolved_radar=o.radar_id ORDER BY p.last_changed_at NULLS FIRST,p.source_id LIMIT 2
 ) x),'[]'::jsonb) ELSE '[]'::jsonb END
FROM orders o LEFT JOIN LATERAL (SELECT h.fecha,h.referencia,h.detalle FROM sjm_ops.mando18_avances h WHERE h.orden=o.order_id ORDER BY h.fecha DESC LIMIT 1)a ON true
ORDER BY a.fecha NULLS FIRST,o.route_priority,o.order_id
$function$;

-- Exact original live relay selector captured from pg_get_functiondef.
CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_relevo_lote_v1(p_route text)
RETURNS TABLE(
    revision bigint,
    order_id bigint,
    radar_id integer,
    tarea text,
    last_at timestamp with time zone,
    last_hint text
)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path TO ''
AS $function$
 WITH latest AS MATERIALIZED (
   SELECT c.revision, c.summary->'america_exclusive_assignment_v1'->>'state' AS state,
          c.summary->'america_exclusive_assignment_v1'->>'worker' AS worker
   FROM sjm_ops.control_continuity_checkpoints_v1 c
   ORDER BY c.revision DESC LIMIT 1
 )
 SELECT k.revision::bigint,r.order_id::bigint,r.radar_id::integer,r.tarea::text,a.fecha,
        pg_catalog.left(a.detalle,200)
 FROM latest k
 JOIN sjm_ops.c360_mando18_routing_v1 r ON r.route=p_route
 JOIN sjm_ops.mando18_disponibles d ON d.id=r.order_id AND d.radar=r.radar_id
 LEFT JOIN LATERAL (
   SELECT h.fecha,h.detalle FROM sjm_ops.mando18_avances h WHERE h.orden=r.order_id
   ORDER BY h.fecha DESC LIMIT 1
 ) a ON true
 WHERE p_route='cierre' OR (p_route='america' AND k.state='active' AND k.worker='cierre')
 ORDER BY r.route_priority,r.order_id LIMIT 6
$function$;

DO $restore_owner_and_acl$
DECLARE
    v_signature text;
BEGIN
    FOREACH v_signature IN ARRAY ARRAY[
        'sjm_ops.radar_mundial_operational_batch_v2(text)',
        'sjm_ops.radar_mundial_relevo_lote_v1(text)'
    ]
    LOOP
        EXECUTE pg_catalog.format(
            'ALTER FUNCTION %s OWNER TO %I',
            v_signature::pg_catalog.regprocedure,
            current_user
        );
        EXECUTE pg_catalog.format(
            'ALTER FUNCTION %s SECURITY INVOKER',
            v_signature::pg_catalog.regprocedure
        );
        EXECUTE pg_catalog.format(
            'REVOKE ALL ON FUNCTION %s FROM PUBLIC',
            v_signature::pg_catalog.regprocedure
        );
        EXECUTE pg_catalog.format(
            'GRANT EXECUTE ON FUNCTION %s TO %I',
            v_signature::pg_catalog.regprocedure,
            current_user
        );
    END LOOP;
END;
$restore_owner_and_acl$;

-- The old selectors no longer reference the helper. Drop only that helper;
-- keep the append-only event log, its identity sequence, index and guard.
DROP FUNCTION sjm_ops.c360_america_relay_assignment_event_v1();

REVOKE ALL ON TABLE sjm_ops.c360_route_assignment_events_v1 FROM PUBLIC;
REVOKE ALL ON FUNCTION sjm_ops.c360_route_assignment_event_guard_v1() FROM PUBLIC;

DO $revoke_api_roles$
DECLARE
    v_role record;
    v_sequence text;
BEGIN
    FOR v_role IN
        SELECT rolname
        FROM pg_catalog.pg_roles
        WHERE rolname IN ('anon', 'authenticated', 'service_role')
    LOOP
        EXECUTE pg_catalog.format(
            'REVOKE ALL ON TABLE sjm_ops.c360_route_assignment_events_v1 FROM %I',
            v_role.rolname
        );
        EXECUTE pg_catalog.format(
            'REVOKE ALL ON FUNCTION sjm_ops.c360_route_assignment_event_guard_v1() FROM %I',
            v_role.rolname
        );
    END LOOP;

    v_sequence := pg_catalog.pg_get_serial_sequence(
        'sjm_ops.c360_route_assignment_events_v1',
        'assignment_event_id'
    );
    IF v_sequence IS NOT NULL THEN
        EXECUTE pg_catalog.format(
            'REVOKE ALL ON SEQUENCE %s FROM PUBLIC',
            v_sequence::pg_catalog.regclass
        );
        FOR v_role IN
            SELECT rolname
            FROM pg_catalog.pg_roles
            WHERE rolname IN ('anon', 'authenticated', 'service_role')
        LOOP
            EXECUTE pg_catalog.format(
                'REVOKE ALL ON SEQUENCE %s FROM %I',
                v_sequence::pg_catalog.regclass,
                v_role.rolname
            );
        END LOOP;
    END IF;
END;
$revoke_api_roles$;

-- Preserve audit history and force any later re-application to remain paused
-- until a new, separately authorized ACTIVE event is explicitly inserted.
WITH stamp AS MATERIALIZED (
    SELECT pg_catalog.clock_timestamp() AS ts
)
INSERT INTO sjm_ops.c360_route_assignment_events_v1
    (route, state, worker, valid_from, valid_until, assignment_ref)
SELECT
    'america',
    'paused',
    'cierre',
    ts,
    ts + interval '1 day',
    'rollback:' || pg_catalog.to_char(ts, 'YYYYMMDD"T"HH24MISS.US')
FROM stamp;

COMMENT ON TABLE sjm_ops.c360_route_assignment_events_v1 IS
    'Append-only America assignment audit history retained after functional rollback. Latest PAUSED event prevents implicit reactivation on re-application.';

COMMIT;
