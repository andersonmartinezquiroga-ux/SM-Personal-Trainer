-- Administrative read-only status projection. Do not expose raw SQL or service keys to browser.
-- Labels distinguish scheduler, transport, read-only source and model evidence.
with radar as (
 select count(*)::int as total,
 count(*) filter(where finished_at is not null)::int as finished,
 count(*) filter(where report->>'state'='sources_checked')::int as sources_checked,
 count(*) filter(where report->>'state'='partial')::int as partial,
 count(*) filter(where report->>'state'='blocked')::int as blocked,
 coalesce(sum((report->>'reachable')::int),0) as reachable
 from sjm_ops.radar42_jobs where id between 60 and 82
), control as (
 select id,status,finished_at,
 coalesce(evidence->>'content_digest'=md5(result::text),false) as integrity_verified
 from sjm_ops.command_jobs where request_key='sjm360-cloud-v1-control-health-20261213'
), transport as (
 select t.request_id,t.state,t.received_at,
 coalesce(p.external_action_evidence->>'public_source_read_verified'='true',false) as source_read_verified
 from sjm_ops.c360_external_pulse_transport_v1 t join sjm_ops.c360_radar_pulse_cycles_v1 p using(slot_start)
 order by t.slot_start desc limit 1
), ops as (
 select id,status,completed_modules,failed_modules,finished_at from sjm_ops.orchestration_log order by id desc limit 1
)
select jsonb_build_object('observed_at',now(),'scope','internal_evidence_only',
 'control',(select to_jsonb(control) from control),
 'supercerebro',jsonb_build_object('cloud_inference_verified',false,'autonomous_executor_verified',false,'state','owner_session_and_cost_verification_required'),
 'operations',(select to_jsonb(ops) from ops),
 'radar',jsonb_build_object('batch',(select to_jsonb(radar) from radar),'transport',(select to_jsonb(transport) from transport),'pilot',(select jsonb_build_object('id',id,'state',report->>'status','finished_at',finished_at,'reachable',report->'reachable') from sjm_ops.radar19_panel_jobs where id=4)),
 'all_four_verified',false,'buttons_verified',false) as cloud_panel;
