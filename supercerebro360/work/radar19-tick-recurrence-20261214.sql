CREATE OR REPLACE FUNCTION sjm_ops.radar19_cloud_tick()
 RETURNS text
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare current_job record; checked int; reachable int; evidence jsonb; details jsonb;
begin
 if not pg_try_advisory_xact_lock(198190042) then return 'busy'; end if;
 perform pg_advisory_xact_lock(18186003);
 if coalesce((select pausa from sjm_ops.mando18_modo order by id desc limit 1),false) then return 'paused'; end if;
 -- Repeat the existing pilot at a bounded six-hour cadence, respecting pause and open orders.
 with queued as (
  insert into sjm_ops.radar19_panel_jobs(request_key)
  select gen_random_uuid()
  where not exists(select 1 from sjm_ops.radar19_panel_jobs j where j.finished_at is null or j.created_at>clock_timestamp()-interval '6 hours')
  on conflict do nothing returning id,request_key
 )
 insert into sjm_ops.radar19_panel_requests(request_key,order_id) select request_key,id from queued on conflict do nothing;


 select j.id,j.lease into current_job from sjm_ops.radar19_panel_jobs j
 where j.finished_at is null and j.lease_until>clock_timestamp() and j.lease is not null;
 if not found then
  select * into current_job from sjm_ops.radar19_panel_claim();
  if not found then return 'idle'; end if;
  update sjm_ops.radar19_panel_jobs set lease_until=clock_timestamp()+interval '150 seconds'
   where id=current_job.order_id and lease=current_job.lease_id;
  insert into sjm_ops.radar19_panel_fetches(order_id,lease,source_id,source_url,request_id)
  select current_job.order_id,current_job.lease_id,s.id,s.url,
         net.http_get(url:=s.url,timeout_milliseconds:=12000)
  from (values ('lat19-innpulsa-co','https://convocatorias.innpulsacolombia.com/'),
       ('lat19-minciencias-co','https://www.minciencias.gov.co/convocatorias/todas'),
       ('lat19-bidlab-alc','https://bidlab.org/es/inicio/convocatorias-pagina')) s(id,url);
  return 'dispatched';
 end if;

 select count(*) into checked from sjm_ops.radar19_panel_fetches f
 where f.order_id=current_job.id and f.lease=current_job.lease
 and (f.queued_at<clock_timestamp()-interval '25 seconds'
      or exists(select from net._http_response n where n.id=f.request_id));
 if checked<>3 then return 'waiting'; end if;
 details:=sjm_ops.radar19_detail_review(current_job.id,current_job.lease);
 if details->>'state' in ('waiting','busy','paused') then return details->>'state'; end if;

 with observations as (
  select f.source_id,f.source_url,n.status_code,
         (n.status_code=200 and nullif(n.content,'') is not null
          and coalesce(n.timed_out,false)=false and n.error_msg is null) is true as ok,
         n.content
  from sjm_ops.radar19_panel_fetches f left join net._http_response n on n.id=f.request_id
  where f.order_id=current_job.id and f.lease=current_job.lease
 )
 select count(*) filter (where ok), jsonb_agg(jsonb_build_object(
  'id',source_id,'official_url',source_url,'resolved_url',case when ok then source_url end,
  'http_status',status_code,'source_sha256',case when ok then encode(sha256(convert_to(content,'UTF8')),'hex') end,
  'error',case when not ok then case when status_code is not null then 'respuesta_no_verificada' else 'sin_respuesta' end end,
  'formal_submission_confirmed',false,'human_eligibility_verified',false) order by source_id)
 into reachable,evidence from observations;
 return sjm_ops.radar19_panel_finish(current_job.id,current_job.lease,jsonb_build_object(
  'schema_version',1,'order_id',current_job.id,'radar_id',19,'tarea','buscar','route','pilot_latam_awards',
  'status',case reachable when 3 then 'sources_checked' when 0 then 'blocked' else 'partial' end,
  'checked',3,'reachable',reachable,'verified_opportunities',0,'formal_submissions_created',0,'sources',evidence,'detail_review',details));
end $function$
;
