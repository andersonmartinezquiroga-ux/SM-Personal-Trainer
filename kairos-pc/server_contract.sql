-- Draft for controlled review. Do not apply before CI and explicit integration review.
-- Reuse existing device6 registry. No jobs, file access, shell or remote execution.
begin;
grant select (device_id,owner_id,device_type,enabled,last_seen_at),
      insert (device_id,owner_id,device_type,display_name,enabled,last_seen_at),
      update (last_seen_at)
  on sjm_ops.sjm_device6_registry to service_role;
create or replace function public.sjm_device6_pc_heartbeat_v1(
  p_owner_id uuid, p_device_id uuid, p_enroll boolean default false
) returns jsonb
language plpgsql security invoker set search_path = ''
as $$
declare d record; ts timestamptz := pg_catalog.now();
begin
  if current_user <> 'service_role' or p_owner_id is null or p_device_id is null
     or p_enroll is null then raise exception 'not_authorized' using errcode='42501'; end if;
  if not exists (select 1 from public.sjm_kairos_phone_devices_v1
                 where owner_id=p_owner_id and enabled is true) then
    raise exception 'not_authorized' using errcode='42501';
  end if;
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('device6-pc:'||p_owner_id::text,0));
  select owner_id,device_type,enabled into d
  from sjm_ops.sjm_device6_registry where device_id=p_device_id;
  if found then
    if d.owner_id is distinct from p_owner_id or d.device_type <> 'windows' or d.enabled is not true then
      raise exception 'not_authorized' using errcode='42501';
    end if;
    update sjm_ops.sjm_device6_registry set last_seen_at=ts where device_id=p_device_id and owner_id=p_owner_id and enabled is true;
    if not found then raise exception 'not_authorized' using errcode='42501'; end if;
  else
    if p_enroll is not true or exists (select 1 from sjm_ops.sjm_device6_registry
        where owner_id=p_owner_id and device_type='windows' and enabled is true) then
      raise exception 'registration_required_or_existing' using errcode='42501';
    end if;
    insert into sjm_ops.sjm_device6_registry(device_id,owner_id,device_type,display_name,enabled,last_seen_at)
    values(p_device_id,p_owner_id,'windows','KAIRÓS PC',true,ts);
  end if;
  return pg_catalog.jsonb_build_object('ok',true,'device_id',p_device_id,'last_seen_at',ts,
     'scope','heartbeat_only','hardware_verified',false,'remote_execution',false);
end $$;
revoke all on function public.sjm_device6_pc_heartbeat_v1(uuid,uuid,boolean) from public,anon,authenticated;
grant execute on function public.sjm_device6_pc_heartbeat_v1(uuid,uuid,boolean) to service_role;
commit;
