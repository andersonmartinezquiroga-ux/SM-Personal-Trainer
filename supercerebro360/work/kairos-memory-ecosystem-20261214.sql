CREATE OR REPLACE FUNCTION sjm_ops.sjm_ecosystem_status_v1()
RETURNS jsonb LANGUAGE sql STABLE SET search_path TO ''
AS $fn$
SELECT jsonb_build_object(
 'schema',1,'readOnly',true,'externalActions',0,
 'radar',jsonb_build_object(
  'originalOrdersOpen',(SELECT count(*) FROM sjm_ops.mando18 WHERE tarea='buscar' AND finalizado IS NULL),
  'expansionEnabled',(SELECT count(*) FROM sjm_ops.radar42_slots WHERE enabled),
  'expansionOrdersOpen',(SELECT count(*) FROM sjm_ops.radar42_jobs WHERE finished_at IS NULL),
  'expansionLastCompleted',(SELECT max(finished_at) FROM sjm_ops.radar42_jobs),
  'pilotLastCompleted',(SELECT max(finished_at) FROM sjm_ops.radar19_panel_jobs),
  'lastProcessedFeed',(SELECT max(recorded_at) FROM sjm_ops.radar_mundial_feed_cycles_v1),
  'centralCases',(SELECT count(*) FROM sjm_ops.closure_360_queue_v1),
  'officialReceiptCases',(SELECT count(*) FROM sjm_ops.closure_360_queue_v1 WHERE official_application_receipt),
  'sourceRecords',(SELECT count(*) FROM sjm_ops.control360_registry_v1),
  'authorizedSubmissionCases',(SELECT count(*) FROM sjm_ops.radar_mundial_submission_handoff_v1 WHERE authorizes_submission)),
 'control',jsonb_build_object(
  'liveHandoffs',(SELECT count(*) FROM sjm_ops.c360_live_case_handoffs_v1),
  'lastHandoffChange',(SELECT max(changed_at) FROM sjm_ops.c360_live_case_handoffs_v1),
  'stages',(SELECT coalesce(jsonb_agg(jsonb_build_object('stage',stage_number,'name',chat_name,'state',execution_status,'approved',integration_approved,'lastDelivery',last_delivery) ORDER BY stage_number),'[]'::jsonb) FROM sjm_ops.sjm4_integration_readiness)),
 'kairos',jsonb_build_object(
  'queues',(SELECT coalesce(jsonb_agg(to_jsonb(q) ORDER BY queue_name,queue_state),'[]'::jsonb) FROM sjm_ops.kairos_orchestrator_queue_health_v1 q),
  'independentDeviceClickProofs',(SELECT count(*) FROM sjm_ops.kairos_end_to_end_audit_v1 WHERE independently_proven_device_click)),
 'limitations','Shared operational telemetry only; not proof of all agents autonomous or external submissions.'
)
$fn$;
REVOKE ALL ON FUNCTION sjm_ops.sjm_ecosystem_status_v1() FROM PUBLIC,anon,authenticated;
CREATE OR REPLACE FUNCTION sjm_ops.kairos_memory_capture_v1()
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'pg_temp'
AS $function$
declare
 d record;
 state jsonb;
 state_hash text;
 old_hash text;
 next_seq bigint;
 checked int:=0;
 changes int:=0;
begin
 for d in
   select distinct on (dev.owner_id)
     dev.owner_id,dev.device_id,dev.app_version,
     gate.pause_open_app,gate.pause_notifications,
     coalesce(health.health,'unknown') as health
   from public.sjm_kairos_phone_devices_v1 dev
   left join public.sjm_kairos_phone_execution_gates_v1 gate
     on gate.device_id=dev.device_id
   left join sjm_ops.kairos_phone_health_v1 health
     on health.device_id=dev.device_id
   where dev.enabled=true and dev.owner_id is not null
   order by dev.owner_id,dev.last_seen_at desc nulls last
 loop
   perform pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended('kairos-memory:'||d.owner_id::text,0));
   state:=pg_catalog.jsonb_build_object(
      'schema',1,'source','SJM_CONTROL_360_live_verified_tables',
      'device',pg_catalog.jsonb_build_object(
        'id',d.device_id,'apk',d.app_version,
        'classAppPaused',coalesce(d.pause_open_app,false),
        'classNotificationsPaused',coalesce(d.pause_notifications,false),
        'health',d.health),
      'coordinator',(
        select pg_catalog.jsonb_build_object(
          'status',o.status,'completedModules',o.completed_modules,
          'failedModules',o.failed_modules)
        from sjm_ops.orchestration_log o
        order by o.started_at desc limit 1),
      'browser',(
        select pg_catalog.jsonb_build_object(
           'inspectionsCompleted',count(*) filter(
              where b.operation='inspect' and b.state='done'),
           'internalTestsCompleted',count(*) filter(
              where b.operation='self_test' and b.state='done'),
           'verifiedExternalSubmissionsFromBrowser',0)
        from sjm_ops.browser_jobs b),
      'security',(
        select pg_catalog.jsonb_build_object(
          'rlsProtectedTables',count(*) filter(where c.relrowsecurity),
          'rlsUnprotectedTables',count(*) filter(where not c.relrowsecurity))
        from pg_class c join pg_namespace n on n.oid=c.relnamespace
        where n.nspname='sjm_ops' and c.relkind='r'),
      'backup',(
        select pg_catalog.jsonb_build_object(
          'internalIntegrityVerified',coalesce(r.checksum_valid,false)
              and coalesce(r.structure_valid,false)
              and coalesce(r.relations_valid,false),
          'externalRestoreVerified',false)
        from sjm_ops.recovery_checks r order by r.checked_at desc limit 1),
      'stages',(
        select pg_catalog.jsonb_build_object(
         'total',count(*),
         'partial',count(*) filter(where stage_status='parcial'),
         'verified',count(*) filter(where stage_status='comprobado'))
        from sjm_ops.delivery_plan));
   state:=state||pg_catalog.jsonb_build_object('ecosystem',sjm_ops.sjm_ecosystem_status_v1());
   state_hash:=pg_catalog.md5(state::text);
   select m.snapshot_hash,m.change_seq into old_hash,next_seq
     from sjm_ops.kairos_operational_memory_v1 m
     where m.owner_id=d.owner_id for update;
   if not found then next_seq:=1;
   elsif old_hash is distinct from state_hash then next_seq:=next_seq+1;
   end if;
   insert into sjm_ops.kairos_operational_memory_v1
       (owner_id,snapshot,snapshot_hash,change_seq)
   values(d.owner_id,state,state_hash,next_seq)
   on conflict(owner_id) do update set
      snapshot=excluded.snapshot,snapshot_hash=excluded.snapshot_hash,
      change_seq=excluded.change_seq,
      last_changed_at=case when sjm_ops.kairos_operational_memory_v1.snapshot_hash
         is distinct from excluded.snapshot_hash then clock_timestamp()
         else sjm_ops.kairos_operational_memory_v1.last_changed_at end,
      last_verified_at=clock_timestamp();
   checked:=checked+1;
   if old_hash is distinct from state_hash then
     insert into sjm_ops.kairos_operational_memory_history_v1(
       owner_id,change_seq,snapshot_hash,snapshot)
     values(d.owner_id,next_seq,state_hash,state);
     changes:=changes+1;
   end if;
 end loop;
 return pg_catalog.jsonb_build_object(
    'status','ok','ownersChecked',checked,
    'newStateChanges',changes,'externalActions',0);
end $function$
;
