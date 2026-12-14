-- Laboratory candidate. Inputs must come from the trusted native reader and
-- independently verified artifact. SQL compares their correlation; it does not authenticate them.
UPDATE sjm_ops.command_jobs AS j
SET result=j.result || jsonb_build_object(
 'dispatch_state','result_reconciled',
 'native_finished_at',$6::timestamptz,
 'result_digest',$5::text,
 'needs_readback',false)
WHERE j.id=$1::bigint AND j.request_key=$2::text
 AND j.status='needs_authorization'
 AND j.intent='ops40_panel_pilot_v1' AND j.tool_code='control'
 AND j.action_code='ops40_native_pilot_hold' AND j.target_scope='internal_owner_pilot'
 AND j.authorization_level='supervised'
 AND j.result->>'handoff_contract'='ops40_native_pilot_v1'
 AND j.result->>'dispatch_state'='native_turn_bound'
 AND j.result->>'dispatch_attempt'=($3::uuid)::text
 AND j.result->>'native_turn_digest'=$4::text
 AND $5::text ~ '^[0-9a-f]{64}$'
 AND $6::timestamptz BETWEEN (j.result->>'native_received_at')::timestamptz AND clock_timestamp()
RETURNING j.id;
