-- Lab-only private adapter. A send returned no authenticated native admission.
-- Exact command, owner request key and already reserved attempt are mandatory.
UPDATE sjm_ops.command_jobs AS j
SET result=j.result || jsonb_build_object(
  'dispatch_state','native_admission_unknown',
  'unknown_at',clock_timestamp(),
  'needs_readback',true)
WHERE j.id=$1::bigint AND j.request_key=$2::text
 AND j.status='needs_authorization'
 AND j.intent='ops40_panel_pilot_v1' AND j.tool_code='control'
 AND j.action_code='ops40_native_pilot_hold' AND j.target_scope='internal_owner_pilot'
 AND j.authorization_level='supervised'
 AND j.result->>'handoff_contract'='ops40_native_pilot_v1'
 AND j.result->>'dispatch_state'='claimed_once'
 AND j.result->>'dispatch_attempt'=($3::uuid)::text
 AND NOT (j.result ? 'native_turn_digest')
RETURNING j.id;

