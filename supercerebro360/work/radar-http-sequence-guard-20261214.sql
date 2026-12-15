CREATE OR REPLACE FUNCTION sjm_ops.radar_http_sequence_guard_v1()
RETURNS bigint LANGUAGE plpgsql SET search_path TO ''
AS $fn$
DECLARE watermark bigint; current_value bigint;
BEGIN
 PERFORM pg_advisory_xact_lock(18186003);
 SELECT greatest(0,(SELECT max(public_form_evidence_request_id) FROM sjm_ops.application_document_requirements_v1),
 (SELECT max(request_id) FROM sjm_ops.browser_jobs),
 (SELECT max(request_id) FROM sjm_ops.c360_browser_submission_evidence_v1),
 (SELECT max(first_request_id) FROM sjm_ops.c360_external_pulse_transport_v1),
 (SELECT max(request_id) FROM sjm_ops.c360_external_pulse_transport_v1),
 (SELECT max(external_request_id) FROM sjm_ops.command_jobs),
 (SELECT max(http_request_id) FROM sjm_ops.employer_applications),
 (SELECT max(http_request_id) FROM sjm_ops.kairos_ntfy_backup_events_v1),
 (SELECT max(request_id) FROM sjm_ops.lever_discovery_cursor_v1),
 (SELECT max(request_id) FROM sjm_ops.public_checks),
 (SELECT max(pending_request_id) FROM sjm_ops.public_sources),
 (SELECT max(request_id) FROM sjm_ops.radar19_detail_checks),
 (SELECT max(request_id) FROM sjm_ops.radar19_panel_fetches),
 (SELECT max(request_id) FROM sjm_ops.radar42_fetches),
 (SELECT max(pending_request_id) FROM sjm_ops.radar_github_state),
 (SELECT max(request_id) FROM sjm_ops.radar_mundial_api_form_evidence_v1),
 (SELECT max(id) FROM net._http_response),
 (SELECT max(id) FROM net.http_request_queue)) INTO watermark;
 SELECT last_value INTO current_value FROM net.http_request_queue_id_seq;
 IF current_value<=watermark THEN
  RETURN setval('net.http_request_queue_id_seq'::regclass,greatest(current_value,watermark+1000),true);
 END IF;
 RETURN current_value;
END
$fn$;
REVOKE ALL ON FUNCTION sjm_ops.radar_http_sequence_guard_v1() FROM PUBLIC,anon,authenticated;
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
  perform sjm_ops.radar_http_sequence_guard_v1();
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
   -- Send the completed source-cycle evidence to the existing regional and thematic search orders.
   -- The helper is idempotent and checks the existing routing and pause controls.
   perform sjm_ops.radar42_record_original_progress_v1(job.id);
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
  perform sjm_ops.radar_http_sequence_guard_v1();
  insert into sjm_ops.radar42_fetches(job_id,source_id,label,url,caveat,request_id)
   select job.id,q.source_id,q.label,q.url,q.caveat,net.http_get(url:=q.url,timeout_milliseconds:=12000)
   from sjm_ops.radar42_sources q where q.slot=job.slot;
  queued:=queued+1;
 end loop;
 return jsonb_build_object('state','checked','dispatched',queued,'closed',closed);
end $function$
;
