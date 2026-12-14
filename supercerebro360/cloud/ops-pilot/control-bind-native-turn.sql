-- Laboratory candidate. Private Control only; no browser-provided values.
-- Parameters: command ID, full exact request key, reserved attempt UUID,
-- digest of the exact authorized native turn identity, its admission timestamp.
UPDATE sjm_ops.command_jobs AS j
SET result=j.result || jsonb_build_object(
 'dispatch_state','native_turn_bound',
 'native_turn_digest',$4::text,
 'native_received_at',$5::timestamptz,
 'needs_readback',true)
WHERE j.id=$1::bigint AND j.request_key=$2::text
 AND j.status='needs_authorization'
 AND j.intent='ops40_panel_pilot_v1' AND j.tool_code='control'
 AND j.action_code='ops40_native_pilot_hold' AND j.target_scope='internal_owner_pilot'
 AND j.authorization_level='supervised'
 AND j.result->>'handoff_contract'='ops40_native_pilot_v1'
 AND j.result->>'dispatch_state' IN ('claimed_once','native_admission_unknown')
 AND j.result->>'dispatch_attempt'=($3::uuid)::text
 AND $4::text ~ '^[0-9a-f]{64}$'
 AND $5::timestamptz BETWEEN date_trunc('second',(j.result->>'claimed_at')::timestamptz) AND clock_timestamp()
RETURNING j.id;

