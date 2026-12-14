-- Private Control adapter only; never expose this statement or its result to a panel.
-- Bindings: exact command ID, request key from authenticated held admission,
-- one opaque UUID chosen before dispatch, minimum authentic timestamp.
UPDATE sjm_ops.command_jobs AS j
SET result = jsonb_build_object(
  'handoff_contract','ops40_native_pilot_v1',
  'dispatch_state','claimed_once',
  'dispatch_attempt',$3::uuid,
  'claimed_at',clock_timestamp(),
  'needs_readback',true)
WHERE j.id=$1::bigint
  AND j.request_key=$2::text
  AND $2::text ~ '^sjm-ops40-panel-pilot-v1-[0-9a-f-]{36}-[0-9a-f-]{36}$'
  AND $3::uuid IS NOT NULL
  AND j.status='needs_authorization'
  AND j.instruction='Operaciones: solicitud piloto retenida'
  AND j.intent='ops40_panel_pilot_v1'
  AND j.tool_code='control'
  AND j.action_code='ops40_native_pilot_hold'
  AND j.target_scope='internal_owner_pilot'
  AND j.authorization_level='supervised'
  AND j.requested_at >= $4::timestamptz
  AND j.requested_at <= clock_timestamp()
  AND j.requested_at >= clock_timestamp()-interval '30 minutes'
  AND j.started_at IS NULL
  AND j.finished_at IS NULL
  AND (j.result IS NULL OR j.result='{}'::jsonb)
  AND (j.evidence IS NULL OR j.evidence='{}'::jsonb)
RETURNING j.id, j.request_key, j.result->>'dispatch_attempt' AS attempt;
