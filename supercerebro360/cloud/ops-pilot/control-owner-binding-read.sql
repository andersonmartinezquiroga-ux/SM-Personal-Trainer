-- Read-only, private server query. Parameter 7 is null before reservation;
-- afterward it is exactly the attempt reserved by runPrivatePilot.
SELECT q.id AS command_id, q.request_key, q.intent, q.status,
       extract(epoch FROM q.requested_at) * 1000 AS requested_at_ms,
       extract(epoch FROM b.expires_at) * 1000 AS expires_at_ms
FROM sjm_ops.command_jobs q
JOIN sjm_ops.ops40_owner_binding_lab b
  ON b.command_id=q.id AND b.request_key=q.request_key
WHERE q.request_key=$1::text
  AND b.owner_digest=$2::text AND b.session_digest=$3::text
  AND b.panel=$4::text AND b.audience=$5::text AND b.target_slot=$6::smallint
  AND b.revoked_at IS NULL AND b.expires_at>clock_timestamp()
  AND b.clicked_at<=q.requested_at
  AND q.requested_at BETWEEN clock_timestamp()-interval '5 minutes' AND clock_timestamp()
  AND q.status='needs_authorization' AND q.intent='ops40_panel_pilot_v1'
  AND q.instruction='Operaciones: solicitud piloto retenida'
  AND q.tool_code='control' AND q.action_code='ops40_native_pilot_hold'
  AND q.target_scope='internal_owner_pilot' AND q.authorization_level='supervised'
  AND q.started_at IS NULL AND q.finished_at IS NULL AND q.evidence='{}'::jsonb
  AND (
    ($7::text IS NULL AND q.result='{}'::jsonb)
    OR
    ($7::text IS NOT NULL
      AND q.result->>'handoff_contract'='ops40_native_pilot_v1'
      AND q.result->>'dispatch_state'='claimed_once'
      AND q.result->>'dispatch_attempt'=$7::text
      AND q.result->'pilot_cap_confirmed'='true'::jsonb
      AND q.result->'needs_readback'='true'::jsonb
      AND NOT (q.result ?| ARRAY['native_turn_digest','native_received_at','result_digest']))
  );
