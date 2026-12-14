-- Private Control only. Run in a NEW autocommit statement AFTER committing
-- control-private-claim.sql. All pilot callers must share a writer with full
-- visibility of pilot rows. Never prune or clear previous reservations.
-- $1 command ID, $2 complete request key, $3 previously committed attempt UUID.
-- Only ONE returned row AND a confirmed commit can authorize further checks.
-- Two concurrent confirmations cannot both pass: each claim commits before
-- its own check, so the later snapshot sees the earlier claim. If both see
-- competing claims, neither wins. No implicit release on timeout or restart.
UPDATE sjm_ops.command_jobs AS j
SET result = j.result || jsonb_build_object(
  'pilot_cap_confirmed', true,
  'pilot_cap_confirmed_at', clock_timestamp())
WHERE j.id = $1::bigint
  AND j.request_key = $2::text
  AND j.request_key ~ '^sjm-ops40-panel-pilot-v1-[0-9a-f-]{36}-[0-9a-f-]{36}$'
  AND j.status = 'needs_authorization'
  AND j.instruction = 'Operaciones: solicitud piloto retenida'
  AND j.intent = 'ops40_panel_pilot_v1'
  AND j.tool_code = 'control'
  AND j.action_code = 'ops40_native_pilot_hold'
  AND j.target_scope = 'internal_owner_pilot'
  AND j.authorization_level = 'supervised'
  AND j.requested_at BETWEEN clock_timestamp() - interval '30 minutes' AND clock_timestamp()
  AND j.started_at IS NULL AND j.finished_at IS NULL
  AND (j.evidence IS NULL OR j.evidence = '{}'::jsonb)
  AND j.result->>'handoff_contract' = 'ops40_native_pilot_v1'
  AND j.result->>'dispatch_state' = 'claimed_once'
  AND j.result->>'dispatch_attempt' = ($3::uuid)::text
  AND j.result->'needs_readback' = 'true'::jsonb
  AND (j.result->>'claimed_at')::timestamptz BETWEEN j.requested_at AND clock_timestamp()
  AND NOT (j.result ?| ARRAY['pilot_cap_confirmed','pilot_cap_confirmed_at',
                            'native_turn_digest','native_received_at','result_digest'])
  AND NOT EXISTS (
    SELECT 1 FROM sjm_ops.command_jobs AS other
    WHERE other.id <> j.id
      AND (other.intent = 'ops40_panel_pilot_v1'
        OR other.action_code = 'ops40_native_pilot_hold'
        OR other.request_key LIKE 'sjm-ops40-panel-pilot-v1-%'
        OR other.result->>'handoff_contract' = 'ops40_native_pilot_v1')
      AND ((other.result IS NOT NULL AND other.result <> '{}'::jsonb)
        OR (other.evidence IS NOT NULL AND other.evidence <> '{}'::jsonb)
        OR other.started_at IS NOT NULL OR other.finished_at IS NOT NULL)
  )
RETURNING j.id, j.request_key, j.result->>'dispatch_attempt' AS attempt;
