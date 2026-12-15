CREATE OR REPLACE FUNCTION public.sjm_radar19_panel_v1(p_action text, p_request uuid DEFAULT NULL::uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare o sjm_ops.radar19_panel_jobs%rowtype; frozen boolean; valid_summary boolean;
begin
 perform public.sjm_c360_mobile_read_v1(); -- Existing production owner gate.
 if p_action is null or p_action not in ('status','buscar','receipt') or (p_action in ('buscar','receipt') and p_request is null) then
  raise exception 'Operación inválida' using errcode='22023';
 end if;

 if p_action='receipt' then
  select j.* into o from sjm_ops.radar19_panel_requests q join sjm_ops.radar19_panel_jobs j on j.id=q.order_id where q.request_key=p_request and j.request_key=p_request;
  if o.id is null then return jsonb_build_object('radar',19,'requestId',p_request,'state','not_found'); end if;
  valid_summary := (
   o.report->'order_id'=to_jsonb(o.id) and o.report->'radar_id'='19'::jsonb
   and o.report->'formal_submissions_created'='0'::jsonb
   and o.report->>'status' in ('sources_checked','partial')
   and (o.report->'checked')::text ~ '^[0-9]{1,9}$'
   and (o.report->'reachable')::text ~ '^[0-9]{1,9}$'
   and (o.report->'verified_opportunities')::text ~ '^[0-9]{1,9}$'
  );
  return jsonb_build_object('radar',19,'requestId',p_request,'orderId',o.id,'completedAt',o.finished_at,
   'state',case when o.finished_at is null then 'received'
                when valid_summary then 'report_recorded' else 'not_verified' end,
   'summary',case when o.finished_at is not null and valid_summary then jsonb_build_object(
      'checked',o.report->'checked','reachable',o.report->'reachable',
      'verified',o.report->'verified_opportunities','submitted',o.report->'formal_submissions_created') end);
 end if;
 if p_action='buscar' then perform pg_advisory_xact_lock(18186003); end if;
 select coalesce((select pausa from sjm_ops.mando18_modo order by id desc limit 1),false) into frozen;
 if p_action='buscar' and not frozen then
  if not exists(select from sjm_ops.radar19_panel_requests where request_key=p_request) then
   insert into sjm_ops.radar19_panel_jobs(request_key) values(p_request) on conflict do nothing;
   insert into sjm_ops.radar19_panel_requests(request_key,order_id)
    select p_request,id from sjm_ops.radar19_panel_jobs where finished_at is null;
  end if;
 end if;
 if p_action='buscar' then
  select * into o from sjm_ops.radar19_panel_jobs where id=(select order_id from sjm_ops.radar19_panel_requests where request_key=p_request);
 end if;
 if o.id is null then select * into o from sjm_ops.radar19_panel_jobs order by id desc limit 1; end if;
 return jsonb_build_object('radar',19,'orderId',o.id,'paused',frozen,'status',
    case when o.id is null then 'idle' when o.finished_at is not null then o.report->>'status'
         when o.lease_until>clock_timestamp() then 'working' else 'queued' end,
    'completedAt',o.finished_at,'sourcesChecked',o.report->'reachable','detailReview',o.report->'detail_review');
end $function$
;
