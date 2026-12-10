-- CANDIDATE ONLY — isolated review artifact; NOT applied to Supabase.
-- Diagnostic source: control_continuity_events_v1.id = 1736 (2026-12-10).
-- This migration deliberately does not read, seed, copy, or update
-- control_continuity_checkpoints_v1. In particular, it does not copy the
-- historical america_exclusive_assignment_v1 JSON key from any checkpoint.
-- No active assignment is inserted here: America remains fail-closed until a
-- separately authorized, explicit assignment event is created.

BEGIN;

-- Preserve the live selector security modes before CREATE OR REPLACE resets
-- omitted SECURITY clauses to INVOKER. Do not silently widen a public INVOKER
-- selector into a callable path through a private helper: fail closed instead.
CREATE TEMP TABLE c360_america_selector_security_before_v1
ON COMMIT DROP AS
SELECT p.oid AS function_oid,
       p.prosecdef AS security_definer,
       p.proowner AS owner_oid
FROM pg_catalog.pg_proc p
WHERE p.oid IN (
    'sjm_ops.radar_mundial_operational_batch_v2(text)'::pg_catalog.regprocedure,
    'sjm_ops.radar_mundial_relevo_lote_v1(text)'::pg_catalog.regprocedure
);

DO $preflight$
DECLARE
    v_selector_count integer;
BEGIN
    SELECT pg_catalog.count(*)
      INTO v_selector_count
    FROM pg_temp.c360_america_selector_security_before_v1;

    IF v_selector_count <> 2 THEN
        RAISE EXCEPTION
            'America assignment candidate requires both existing selector signatures; found %',
            v_selector_count;
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_temp.c360_america_selector_security_before_v1 s
        JOIN pg_catalog.pg_proc p ON p.oid = s.function_oid
        CROSS JOIN LATERAL pg_catalog.aclexplode(
            COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner))
        ) a
        WHERE NOT s.security_definer
          AND a.grantee = 0
          AND a.privilege_type = 'EXECUTE'
    ) THEN
        RAISE EXCEPTION
            'Fail closed: an INVOKER selector is executable by PUBLIC; cannot preserve its access without granting PUBLIC access to the private assignment helper';
    END IF;
END;
$preflight$;

-- The helper must be callable only by the existing selector owners (for
-- SECURITY DEFINER selectors) and by the explicit existing EXECUTE grantees
-- (for SECURITY INVOKER selectors). PUBLIC is deliberately excluded.
CREATE TEMP TABLE c360_america_helper_execute_grantees_v1
ON COMMIT DROP AS
SELECT DISTINCT owner_role.rolname AS role_name
FROM pg_temp.c360_america_selector_security_before_v1 s
JOIN pg_catalog.pg_roles owner_role ON owner_role.oid = s.owner_oid
UNION
SELECT DISTINCT grantee_role.rolname AS role_name
FROM pg_temp.c360_america_selector_security_before_v1 s
JOIN pg_catalog.pg_proc p ON p.oid = s.function_oid
CROSS JOIN LATERAL pg_catalog.aclexplode(
    COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner))
) a
JOIN pg_catalog.pg_roles grantee_role ON grantee_role.oid = a.grantee
WHERE NOT s.security_definer
  AND a.grantee <> 0
  AND a.privilege_type = 'EXECUTE';


-- Dedicated append-only route configuration. Each row is a complete state
-- transition for America; the newest event wins, including pause/revocation.
CREATE TABLE IF NOT EXISTS sjm_ops.c360_route_assignment_events_v1 (
    assignment_event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    route text NOT NULL CHECK (route = 'america'),
    state text NOT NULL,
    worker text NOT NULL,
    valid_from timestamptz NOT NULL,
    valid_until timestamptz NOT NULL,
    assignment_ref text NOT NULL CHECK (pg_catalog.btrim(assignment_ref) <> ''),
    recorded_at timestamptz NOT NULL DEFAULT pg_catalog.clock_timestamp(),
    CONSTRAINT c360_route_assignment_valid_window_v1
        CHECK (valid_until > valid_from)
);

-- Defense in depth: the scheduled selector caller is postgres (BYPASSRLS).
-- API roles receive neither table privileges nor a policy.
ALTER TABLE sjm_ops.c360_route_assignment_events_v1
    ENABLE ROW LEVEL SECURITY;

CREATE INDEX IF NOT EXISTS c360_route_assignment_latest_v1
    ON sjm_ops.c360_route_assignment_events_v1
       (route, recorded_at DESC, assignment_event_id DESC);

-- Server-stamp inserts and reject edits/deletes so a pause/revocation is
-- represented by a later event, never by rewriting the prior active event.
CREATE OR REPLACE FUNCTION sjm_ops.c360_route_assignment_event_guard_v1()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO ''
AS $function$
BEGIN
    IF TG_OP = 'INSERT' THEN
        -- Serialize America assignment writes until commit, then server-stamp
        -- the event. This makes a later pause/revocation the latest event.
        PERFORM pg_catalog.pg_advisory_xact_lock(
            pg_catalog.hashtextextended(
                'sjm_ops.c360_route_assignment_events_v1:america', 0
            )
        );
        NEW.recorded_at := pg_catalog.clock_timestamp();
        RETURN NEW;
    END IF;

    RAISE EXCEPTION 'c360_route_assignment_events_v1 is append-only; add a new state event';
END;
$function$;

REVOKE ALL ON FUNCTION sjm_ops.c360_route_assignment_event_guard_v1() FROM PUBLIC;

DROP TRIGGER IF EXISTS c360_route_assignment_events_guard_v1
    ON sjm_ops.c360_route_assignment_events_v1;
CREATE TRIGGER c360_route_assignment_events_guard_v1
    BEFORE INSERT OR UPDATE OR DELETE
    ON sjm_ops.c360_route_assignment_events_v1
    FOR EACH ROW
    EXECUTE FUNCTION sjm_ops.c360_route_assignment_event_guard_v1();

DROP TRIGGER IF EXISTS c360_route_assignment_events_truncate_guard_v1
    ON sjm_ops.c360_route_assignment_events_v1;
CREATE TRIGGER c360_route_assignment_events_truncate_guard_v1
    BEFORE TRUNCATE
    ON sjm_ops.c360_route_assignment_events_v1
    FOR EACH STATEMENT
    EXECUTE FUNCTION sjm_ops.c360_route_assignment_event_guard_v1();

COMMENT ON TABLE sjm_ops.c360_route_assignment_events_v1 IS
    'Append-only, explicit route-level assignment events. Latest event wins; progress checkpoints are not configuration.';

-- Returns the current assignment event ID only when the newest event is a
-- well-formed, unexpired active assignment to Cierre. The latest event is
-- chosen BEFORE validation, so a newer pause, revocation, invalid event, or
-- expired event cannot fall back to an older active assignment.
CREATE OR REPLACE FUNCTION sjm_ops.c360_america_relay_assignment_event_v1()
RETURNS bigint
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
WITH latest AS MATERIALIZED (
    SELECT assignment_event_id, state, worker, valid_from, valid_until, assignment_ref
    FROM sjm_ops.c360_route_assignment_events_v1
    WHERE route = 'america'
    ORDER BY recorded_at DESC, assignment_event_id DESC
    LIMIT 1
)
SELECT a.assignment_event_id::bigint
FROM latest a
WHERE a.state = 'active'
  AND a.worker = 'cierre'
  AND a.assignment_ref IS NOT NULL
  AND pg_catalog.btrim(a.assignment_ref) <> ''
  AND a.valid_from <= pg_catalog.statement_timestamp()
  AND a.valid_until > pg_catalog.statement_timestamp()
  AND a.valid_until > a.valid_from
LIMIT 1;
$function$;

REVOKE ALL ON FUNCTION sjm_ops.c360_america_relay_assignment_event_v1() FROM PUBLIC;

-- Selection 1/2: preserve the checkpoint-existence gate for non-America
-- routes exactly as before, but gate America only on the dedicated event log.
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
SET search_path TO ''
AS $function$
WITH latest_checkpoint AS MATERIALIZED (
    SELECT revision
    FROM sjm_ops.control_continuity_checkpoints_v1
    ORDER BY revision DESC
    LIMIT 1
), route_gate AS MATERIALIZED (
    SELECT CASE
        WHEN p_route = 'america'
            THEN sjm_ops.c360_america_relay_assignment_event_v1() IS NOT NULL
        WHEN p_route IN ('cierre', 'europa_mena', 'asia_africa')
            THEN EXISTS (SELECT 1 FROM latest_checkpoint)
        ELSE false
    END AS allowed
), orders AS MATERIALIZED (
    SELECT r.*
    FROM sjm_ops.c360_mando18_routing_v1 r
    JOIN sjm_ops.mando18_disponibles d
      ON d.id = r.order_id AND d.radar = r.radar_id
    CROSS JOIN route_gate g
    WHERE r.route = p_route
      AND g.allowed
    ORDER BY r.last_evidence_at NULLS FIRST, r.route_priority, r.order_id
    LIMIT 6
), pending AS MATERIALIZED (
    SELECT q.source_system, q.source_id, q.resolved_radar, q.organization,
           q.opportunity, q.official_url, q.next_action, q.permiso_ejecucion,
           q.deadline, q.last_changed_at
    FROM sjm_ops.control360_radar_queue_reconciled_v4 q
    WHERE p_route = 'cierre'
      AND q.pendiente_de_gestion_corregido IS TRUE
      AND q.resolved_radar IN (SELECT o.radar_id FROM orders o)
)
SELECT o.order_id,
       o.radar_id,
       o.mission,
       o.tarea,
       o.route,
       a.fecha,
       a.referencia,
       pg_catalog.left(a.detalle, 240),
       CASE WHEN p_route = 'cierre' THEN coalesce((
           SELECT jsonb_agg(to_jsonb(x))
           FROM (
               SELECT p.source_system,
                      p.source_id,
                      p.organization,
                      pg_catalog.left(p.opportunity, 110) AS opportunity,
                      p.official_url,
                      pg_catalog.left(p.next_action, 200) AS next_action,
                      p.permiso_ejecucion,
                      p.deadline,
                      sjm_ops.c360_radar_claim_gate_v1(
                          p.source_system, p.source_id, p.resolved_radar
                      ) AS claim_gate
               FROM pending p
               WHERE p.resolved_radar = o.radar_id
               ORDER BY p.last_changed_at NULLS FIRST, p.source_id
               LIMIT 2
           ) x
       ), '[]'::jsonb) ELSE '[]'::jsonb END
FROM orders o
LEFT JOIN LATERAL (
    SELECT h.fecha, h.referencia, h.detalle
    FROM sjm_ops.mando18_avances h
    WHERE h.orden = o.order_id
    ORDER BY h.fecha DESC
    LIMIT 1
) a ON true
ORDER BY a.fecha NULLS FIRST, o.route_priority, o.order_id;
$function$;

-- Selection 2/2: Cierre retains its existing checkpoint revision metadata and
-- checkpoint-presence behavior. America no longer needs a checkpoint row to
-- be eligible; revision remains checkpoint metadata when present (NULL if absent).
-- Other route values continue to return no rows, as in the original function.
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
SET search_path TO ''
AS $function$
WITH latest_checkpoint AS MATERIALIZED (
    SELECT c.revision
    FROM sjm_ops.control_continuity_checkpoints_v1 c
    ORDER BY c.revision DESC
    LIMIT 1
), active_assignment AS MATERIALIZED (
    SELECT sjm_ops.c360_america_relay_assignment_event_v1() AS assignment_event_id
), route_gate AS MATERIALIZED (
    SELECT CASE
        WHEN p_route = 'cierre'
            THEN EXISTS (SELECT 1 FROM latest_checkpoint)
        WHEN p_route = 'america'
            THEN EXISTS (
                SELECT 1 FROM active_assignment
                WHERE assignment_event_id IS NOT NULL
            )
        ELSE false
    END AS allowed
)
SELECT k.revision::bigint AS revision,
       r.order_id::bigint,
       r.radar_id::integer,
       r.tarea::text,
       a.fecha,
       pg_catalog.left(a.detalle, 200)
FROM sjm_ops.c360_mando18_routing_v1 r
JOIN sjm_ops.mando18_disponibles d
  ON d.id = r.order_id AND d.radar = r.radar_id
LEFT JOIN latest_checkpoint k ON true
CROSS JOIN active_assignment aa
CROSS JOIN route_gate g
LEFT JOIN LATERAL (
    SELECT h.fecha, h.detalle
    FROM sjm_ops.mando18_avances h
    WHERE h.orden = r.order_id
    ORDER BY h.fecha DESC
    LIMIT 1
) a ON true
WHERE r.route = p_route
  AND g.allowed
ORDER BY r.route_priority, r.order_id
LIMIT 6;
$function$;

-- CREATE OR REPLACE preserves owner and ACL but resets prosecdef when SECURITY
-- is omitted. Restore each selector's exact pre-migration SECURITY mode.
DO $restore_security_and_helper_acl$
DECLARE
    v record;
BEGIN
    FOR v IN
        SELECT function_oid, security_definer
        FROM pg_temp.c360_america_selector_security_before_v1
    LOOP
        EXECUTE pg_catalog.format(
            'ALTER FUNCTION %s SECURITY %s',
            v.function_oid::pg_catalog.regprocedure,
            CASE WHEN v.security_definer THEN 'DEFINER' ELSE 'INVOKER' END
        );
    END LOOP;

    FOR v IN
        SELECT role_name
        FROM pg_temp.c360_america_helper_execute_grantees_v1
    LOOP
        EXECUTE pg_catalog.format(
            'GRANT EXECUTE ON FUNCTION sjm_ops.c360_america_relay_assignment_event_v1() TO %I',
            v.role_name
        );
    END LOOP;
END;
$restore_security_and_helper_acl$;

COMMIT;
