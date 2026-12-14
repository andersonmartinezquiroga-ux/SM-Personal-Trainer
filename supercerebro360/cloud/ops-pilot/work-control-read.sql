-- Private reader only. Exact host-supplied command, request, attempt, native
-- digest, independent byte digest and provider admission/completion in seconds.
-- A held row is NEVER proof of owner-panel execution.
SELECT CASE
 WHEN j.result->>'dispatch_state' = 'result_reconciled'
  AND j.result->'needs_readback' = 'false'::jsonb
  AND j.result->>'native_turn_digest' = $4::text
  AND $4::text ~ '^[0-9a-f]{64}$'
  AND j.result->>'result_digest' = $5::text
  AND $5::text ~ '^[0-9a-f]{64}$'
  AND (j.result->>'claimed_at')::timestamptz >= j.requested_at
  AND date_trunc('second',(j.result->>'claimed_at')::timestamptz)
      <= (j.result->>'native_received_at')::timestamptz
  AND (j.result->>'native_received_at')::timestamptz
      <= (j.result->>'native_finished_at')::timestamptz
  AND (j.result->>'native_finished_at')::timestamptz <= statement_timestamp()
  AND floor(extract(epoch FROM (j.result->>'native_received_at')::timestamptz)) = $6::bigint
  AND floor(extract(epoch FROM (j.result->>'native_finished_at')::timestamptz)) = $7::bigint
 THEN 'held_receipt_match'
 ELSE 'readback_required' END AS decision
FROM sjm_ops.command_jobs j
WHERE j.id=$1::bigint AND j.request_key=$2::text
 AND j.request_key ~ '^sjm-ops40-panel-pilot-v1-[0-9a-f-]{36}-[0-9a-f-]{36}$'
 AND j.status='needs_authorization'
 AND j.instruction='Operaciones: solicitud piloto retenida'
 AND j.intent='ops40_panel_pilot_v1' AND j.tool_code='control'
 AND j.action_code='ops40_native_pilot_hold' AND j.target_scope='internal_owner_pilot'
 AND j.authorization_level='supervised'
 AND j.started_at IS NULL AND j.finished_at IS NULL
 AND (j.evidence IS NULL OR j.evidence='{}'::jsonb)
 AND j.result->>'handoff_contract'='ops40_native_pilot_v1'
 AND j.result->>'dispatch_attempt'=($3::uuid)::text
LIMIT 2
