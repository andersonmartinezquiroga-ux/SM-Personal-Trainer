\set ON_ERROR_STOP on
do $$
begin
 if has_function_privilege('anon','public.sjm_device6_pc_heartbeat_v1(uuid,uuid,boolean)','EXECUTE')
 or has_function_privilege('authenticated','public.sjm_device6_pc_heartbeat_v1(uuid,uuid,boolean)','EXECUTE')
 or has_column_privilege('authenticated','sjm_ops.sjm_device6_registry','owner_id','SELECT')
 or has_column_privilege('service_role','sjm_ops.sjm_device6_registry','enabled','UPDATE')
 or has_column_privilege('service_role','sjm_ops.sjm_device6_registry','owner_id','UPDATE')
 or has_table_privilege('service_role','sjm_ops.sjm_device6_registry','DELETE')
 then raise exception 'excess_privilege'; end if;
end $$;
set role service_role;
do $$
declare a uuid:='11111111-1111-4111-8111-111111111111';
 b uuid:='22222222-2222-4222-8222-222222222222';
 c uuid:='33333333-3333-4333-8333-333333333333';
 d uuid:='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
 e uuid:='bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb';
 ack jsonb;
begin
 begin perform public.sjm_device6_pc_heartbeat_v1(a,d,false); raise exception 'missing_enroll_accepted'; exception when insufficient_privilege then null; end;
 begin perform public.sjm_device6_pc_heartbeat_v1(c,d,true); raise exception 'disabled_owner_accepted'; exception when insufficient_privilege then null; end;
 begin perform public.sjm_device6_pc_heartbeat_v1(a,'dddddddd-dddd-4ddd-8ddd-dddddddddddd',true); raise exception 'disabled_device_reactivated'; exception when insufficient_privilege then null; end;
 begin perform public.sjm_device6_pc_heartbeat_v1(a,'eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee',true); raise exception 'android_device_accepted'; exception when insufficient_privilege then null; end;
 ack:=public.sjm_device6_pc_heartbeat_v1(a,d,true);
 if ack->>'device_id' <> d::text or ack->>'scope' <> 'heartbeat_only'
 or ack->'ok' is distinct from 'true'::jsonb
 or ack->'remote_execution' is distinct from 'false'::jsonb
 or ack->'hardware_verified' is distinct from 'false'::jsonb
 or ack->>'last_seen_at' is null then raise exception 'invalid_ack'; end if;
 ack:=public.sjm_device6_pc_heartbeat_v1(a,d,false);
 if ack->'ok' is distinct from 'true'::jsonb then raise exception 'heartbeat_failed'; end if;
 begin perform public.sjm_device6_pc_heartbeat_v1(a,e,true); raise exception 'duplicate_pc_accepted'; exception when insufficient_privilege then null; end;
 begin perform public.sjm_device6_pc_heartbeat_v1(b,d,true); raise exception 'cross_owner_accepted'; exception when insufficient_privilege then null; end;
 begin perform public.sjm_device6_pc_heartbeat_v1(a,e,null); raise exception 'null_consent_accepted'; exception when insufficient_privilege then null; end;
end $$;
reset role;
do $$
begin
 if (select count(*) from sjm_ops.sjm_device6_registry where device_type='windows' and enabled)<>1
 or not exists(select 1 from sjm_ops.sjm_device6_registry where device_id='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa' and last_seen_at is not null and owner_id='11111111-1111-4111-8111-111111111111')
 then raise exception 'invalid_registry_state'; end if;
end $$;
\echo PC_DATABASE_ROLE_AND_OWNERSHIP_PASS
