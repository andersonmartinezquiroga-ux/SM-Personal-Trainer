CREATE OR REPLACE FUNCTION sjm_ops.radar42_tick()
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare job record; seen int; available int; results jsonb; closed int:=0; queued int:=0;
begin
 if not pg_try_advisory_xact_lock(42420024) then return jsonb_build_object('state','busy'); end if;
 perform pg_advisory_xact_lock(18186003);
 if coalesce((select pausa from sjm_ops.mando18_modo order by id desc limit 1),false) then return jsonb_build_object('state','paused'); end if;
 -- Owner requested continued research. Reuse the existing bounded queue;
 -- no new order for a slot already open or checked in the previous six hours.
 insert into sjm_ops.radar42_jobs(slot)
 select s.slot from sjm_ops.radar42_slots s
 where s.enabled and (select count(*) from sjm_ops.radar42_sources q where q.slot=s.slot) between 2 and 3
 and not exists(select 1 from sjm_ops.radar42_jobs j where j.slot=s.slot and (j.finished_at is null or j.created_at>clock_timestamp()-interval '6 hours'))
 order by s.slot on conflict do nothing;
 for job in select j.id from sjm_ops.radar42_jobs j where j.finished_at is null
   and exists(select from sjm_ops.radar42_fetches f where f.job_id=j.id)
   order by j.id limit 2 loop
  with hits as (
    select f.source_id,f.label,f.url,f.caveat,n.status_code,
      n.id is not null or f.dispatched_at<clock_timestamp()-interval '25 seconds' as done,
      (n.status_code=200 and nullif(n.content,'') is not null and not coalesce(n.timed_out,false) and n.error_msg is null) is true as ok
    from sjm_ops.radar42_fetches f left join net._http_response n on n.id=f.request_id where f.job_id=job.id
  )
  select count(*) filter(where not done),count(*) filter(where ok),
      jsonb_agg(jsonb_build_object('name',label,'url',url,'caveat',caveat,'http',status_code,'responded',ok) order by source_id)
   into seen,available,results from hits;
  if seen=0 then
   update sjm_ops.radar42_jobs set finished_at=clock_timestamp(),report=jsonb_build_object(
     'state',case when available=0 then 'blocked' when available=jsonb_array_length(results) then 'sources_checked' else 'partial' end,
     'sources',results,'reachable',available,'verifiedOpportunities',0,'submissions',0)
    where id=job.id and finished_at is null;
   closed:=closed+1;
  end if;
 end loop;
 -- At most two orders and six credential-free GETs in flight; no persistent polling of websites.
 seen:=greatest(2-(select count(*)::int from sjm_ops.radar42_jobs j where j.finished_at is null
   and exists(select from sjm_ops.radar42_fetches f where f.job_id=j.id)),0);
 for job in select j.id,j.slot from sjm_ops.radar42_jobs j join sjm_ops.radar42_slots s using(slot)
   where s.enabled and j.finished_at is null
    and not exists(select from sjm_ops.radar42_fetches f where f.job_id=j.id)
    and (select count(*) from sjm_ops.radar42_sources q where q.slot=j.slot) between 2 and 3
   order by j.id limit seen loop
  insert into sjm_ops.radar42_fetches(job_id,source_id,label,url,caveat,request_id)
   select job.id,q.source_id,q.label,q.url,q.caveat,net.http_get(url:=q.url,timeout_milliseconds:=12000)
   from sjm_ops.radar42_sources q where q.slot=job.slot;
  queued:=queued+1;
 end loop;
 return jsonb_build_object('state','checked','dispatched',queued,'closed',closed);
end $function$
;
