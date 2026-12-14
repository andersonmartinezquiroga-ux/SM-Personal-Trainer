WITH variants AS (
 SELECT * FROM (VALUES ('correct','{}'::jsonb),
 ('other_turn',jsonb_build_object('native_turn_digest',repeat('c',64))),
 ('other_document',jsonb_build_object('result_digest',repeat('d',64))),
 ('unknown',jsonb_build_object('dispatch_state','native_admission_unknown')),
 ('early',jsonb_build_object('native_finished_at',to_timestamp(101))),
 ('changed_completion',jsonb_build_object('native_finished_at',to_timestamp(108))),
 ('pending',jsonb_build_object('needs_readback',true)),
 ('other_attempt',jsonb_build_object('dispatch_attempt','other'))) AS v(label,patch)
), fixture AS (
 SELECT label,1::bigint id,'sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222'::text request_key,'needs_authorization' status,
 'Operaciones: solicitud piloto retenida' instruction,'ops40_panel_pilot_v1' intent,
 'control' tool_code,'ops40_native_pilot_hold' action_code,'internal_owner_pilot' target_scope,
 'supervised' authorization_level,to_timestamp(100) requested_at,NULL::timestamptz started_at,
 NULL::timestamptz finished_at,NULL::jsonb evidence,jsonb_build_object(
 'handoff_contract','ops40_native_pilot_v1','dispatch_state','result_reconciled',
 'dispatch_attempt','55555555-5555-4555-8555-555555555555'::text,'needs_readback',false,'native_turn_digest',repeat('a',64),
 'result_digest',repeat('b',64),'claimed_at',to_timestamp(101),'native_received_at',to_timestamp(102),
 'native_finished_at',to_timestamp(107))||patch AS result FROM variants
)
SELECT count(*) AS cases, count(*) FILTER (WHERE (label='correct') IS DISTINCT FROM
  coalesce(r.decision='held_receipt_match',false)) AS failures FROM fixture f LEFT JOIN LATERAL
 (-- Private reader only. Exact host-supplied command, request, attempt, native
-- digest, independent byte digest and provider admission/completion in seconds.
-- A held row is NEVER proof of owner-panel execution.
SELECT CASE
 WHEN j.result->>'dispatch_state' = 'result_reconciled'
  AND j.result->'needs_readback' = 'false'::jsonb
  AND j.result->>'native_turn_digest' = repeat('a',64)::text
  AND repeat('a',64)::text ~ '^[0-9a-f]{64}$'
  AND j.result->>'result_digest' = repeat('b',64)::text
  AND repeat('b',64)::text ~ '^[0-9a-f]{64}$'
  AND (j.result->>'claimed_at')::timestamptz >= j.requested_at
  AND date_trunc('second',(j.result->>'claimed_at')::timestamptz)
      <= (j.result->>'native_received_at')::timestamptz
  AND (j.result->>'native_received_at')::timestamptz
      <= (j.result->>'native_finished_at')::timestamptz
  AND (j.result->>'native_finished_at')::timestamptz <= statement_timestamp()
  AND floor(extract(epoch FROM (j.result->>'native_received_at')::timestamptz)) = 102::bigint
  AND floor(extract(epoch FROM (j.result->>'native_finished_at')::timestamptz)) = 107::bigint
 THEN 'held_receipt_match'
 ELSE 'readback_required' END AS decision
FROM (select * from fixture where label=f.label) j
WHERE j.id=1::bigint AND j.request_key='sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222'::text
 AND j.request_key ~ '^sjm-ops40-panel-pilot-v1-[0-9a-f-]{36}-[0-9a-f-]{36}$'
 AND j.status='needs_authorization'
 AND j.instruction='Operaciones: solicitud piloto retenida'
 AND j.intent='ops40_panel_pilot_v1' AND j.tool_code='control'
 AND j.action_code='ops40_native_pilot_hold' AND j.target_scope='internal_owner_pilot'
 AND j.authorization_level='supervised'
 AND j.started_at IS NULL AND j.finished_at IS NULL
 AND (j.evidence IS NULL OR j.evidence='{}'::jsonb)
 AND j.result->>'handoff_contract'='ops40_native_pilot_v1'
 AND j.result->>'dispatch_attempt'=('55555555-5555-4555-8555-555555555555'::uuid)::text
LIMIT 2
) r ON true;
