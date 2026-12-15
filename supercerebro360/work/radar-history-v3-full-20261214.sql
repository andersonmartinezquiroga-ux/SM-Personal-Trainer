CREATE OR REPLACE FUNCTION public.sjm_radar_command_report_v3()
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
DECLARE base jsonb; panels jsonb; history jsonb; archive_full jsonb; activity_live jsonb;
BEGIN
 base:=public.sjm_radar_command_report_v2();
 WITH urgent AS (
   SELECT left(coalesce(nullif(entity,''),'Entidad sin nombre'),120) entity,
          left(coalesce(nullif(program,''),'Gestión registrada'),120) title,
          status,due_at
   FROM sjm_ops.cases
   WHERE status IN ('identified','eligibility_review','draft','response','approved')
     AND due_at>=now() AND due_at<=now()+interval '24 hours'
   ORDER BY due_at,case_key LIMIT 12
 ), important AS (
   SELECT left(coalesce(nullif(entity,''),'Entidad sin nombre'),120) entity,
          left(coalesce(nullif(program,''),'Gestión registrada'),120) title,
          status,due_at
   FROM sjm_ops.cases
   WHERE status IN ('draft','response','approved')
     AND (due_at IS NULL OR due_at>now()+interval '24 hours')
   ORDER BY due_at NULLS LAST,updated_at DESC,case_key LIMIT 12
 )
 SELECT jsonb_build_object(
   'urgent',coalesce((SELECT jsonb_agg(to_jsonb(u)) FROM urgent u),'[]'::jsonb),
   'important',coalesce((SELECT jsonb_agg(to_jsonb(i)) FROM important i),'[]'::jsonb)
 ) INTO panels;
with source as (
 select r.resolved_radar as region_id,r.source_system,r.source_id,r.last_changed_at,
   nullif(btrim(r.payload->>'case_key'),'') as exact_key,
   coalesce(nullif(btrim(r.organization),''),'Entidad sin nombre') as entity,
   coalesce(nullif(btrim(r.opportunity),''),'Gestión registrada') as title,
   r.raw_status,r.category as archive_bucket,
 case when r.raw_status in ('application_sent','Postulación enviada con acuse','Postulación enviada')
      and exists (select 1 from sjm_ops.official_application_receipts_v1 proof
                  where proof.case_key=coalesce(nullif(r.payload->>'case_key',''),nullif(r.payload->>'original_key',''))
                    and proof.application_url=r.official_url and proof.receipt_origin='verified_employer_email')
 then 'acuse_referenciado_en_base' else r.verification_level end as verification_level,
   case when jsonb_typeof(r.payload->'country')='string' then nullif(btrim(r.payload->>'country'),'') end recorded_country,
   coalesce(c.status,r.raw_status) live_status,
   nullif(btrim(coalesce(nullif(c.next_action,''),r.next_action)), '') recorded_next,
   nullif(btrim(coalesce(nullif(r.payload->>'benefit',''),r.payload->>'pay')), '') recorded_offer,coalesce(c.updated_at,r.last_changed_at) live_updated,
   coalesce(c.due_at,case when r.deadline ~ '^20[0-9]{2}-[0-9]{2}-[0-9]{2}([T ][0-9]{2}:[0-9]{2}.*)?$' and pg_catalog.pg_input_is_valid(r.deadline,'timestamp with time zone')
   then case when length(r.deadline)=10 then ((r.deadline::date+1)::timestamp at time zone 'America/Bogota') else r.deadline::timestamptz end end) live_deadline,
   case
   when r.resolved_radar=1 and nullif(btrim(r.payload->>'case_key'),'')='job-welo-msr-spanish-latam-20261022' then 1
   when r.resolved_radar=1 and lower(btrim(r.organization))='ypai' and lower(btrim(r.opportunity)) in
      ('diarization specialist — colombia','model evaluator','pose and keypoint annotator','text and nlp annotator','transcriber (with diarization) — colombia','image annotator — colombia','data annotator','video annotator — colombia') then 1
   else case lower(coalesce(nullif(btrim(r.payload->>'benefit_kind'),''),nullif(btrim(r.payload->>'category'),''),''))
      when 'financial_prize' then 4 when 'financiación' then 4
      when 'in_kind_equipment' then 3 when 'computador' then 3
      when 'partnership' then 7 when 'alianzas' then 7 else null end end as slot_category
 from sjm_ops.control360_radar_resolved_v3 r left join sjm_ops.cases c on c.case_key=nullif(btrim(r.payload->>'case_key'),'')
 where r.resolved_radar between 1 and 6 and r.radar_basis in ('manual','explicit') and r.radar_id=r.resolved_radar
 union all
 select p.region,'priority_exact',c.case_key,c.updated_at,c.case_key,c.entity,c.program,c.status,'en_seguimiento',
   case when c.case_key='funding:human:100-dreams-dubai-2026' then 'referencia_de_comprobante' when c.case_key='radar:commercial:ingresos-ypai-motion-performer-co-20261124' then 'acuse_referenciado_en_base' else 'sin_validacion_de_resultado' end,
   p.location,c.status,p.next_step,p.offer,c.updated_at,coalesce(p.followup_until,c.due_at),p.slot
 from (values
   ('funding:human:100-dreams-dubai-2026',4,4,'Dubái, Emiratos Árabes Unidos','Financiación de USD 10.000 y apoyos sujetos a selección.','Esperar confirmación oficial y revisar los resultados previstos para el 20 de diciembre; no volver a postular.','2026-12-21 04:59:59+00'::timestamptz),
   ('funding:human:beeah-future-pioneers-2026',4,4,'Emiratos Árabes Unidos',null,'Completar la candidatura existente. Confirmar la fecha exacta antes de enviar.',null),
   ('funding:human:mensa-catalyst-2026',2,4,'Estados Unidos · convocatoria internacional','Subvención anunciada de USD 10.000, sujeta a selección.','Completar la primera etapa con el borrador. No se confirmó envío final.',null),
   ('radar7:commercial:equipobienestar-ar-py-online-20261210',1,2,'Argentina / Paraguay',null,'Esperar respuesta sobre la colaboración y sus condiciones. No duplicar la consulta.',null),
   ('radar7:commercial:bodysystemsusa-es-online-20261210',2,2,'Estados Unidos',null,'Esperar respuesta sobre la colaboración y sus condiciones. No duplicar la consulta.',null),
   ('radar7:commercial:entrenaymas-es-online-20261209',3,2,'España',null,'Esperar respuesta sobre la colaboración y sus condiciones. No duplicar la consulta.',null),
   ('radar7:commercial:entrenair-es-online-20261210',3,2,'España',null,'Esperar respuesta sobre la colaboración y sus condiciones. No duplicar la consulta.',null),
   ('radar7:commercial:eiast-sweden-online-es-20261206',3,2,'Suecia',null,'Esperar respuesta sobre la colaboración y sus condiciones. No duplicar la consulta.',null),
   ('radar7:commercial:gimnasio-es-online-20261210',3,2,'España',null,'Esperar respuesta sobre la colaboración y sus condiciones. No duplicar la consulta.',null),
   ('radar7:commercial:hacerdeporte-es-online-20261209',3,2,'España',null,'Esperar respuesta sobre la colaboración y sus condiciones. No duplicar la consulta.',null),
   ('radar4:commercial:heycoach-tunisia-coach-beta-spanish-colombia-20261210',4,2,'Túnez',null,'Esperar respuesta sobre la colaboración y sus condiciones. No duplicar la consulta.',null),
   ('radar7:commercial:kairontraining-us-online-20261210',2,2,'Estados Unidos',null,'Esperar respuesta sobre la colaboración y sus condiciones. No duplicar la consulta.',null),
   ('radar7:commercial:fiytt-global-online-es-20261210',5,2,'India / internacional',null,'Esperar respuesta sobre la colaboración y sus condiciones. No duplicar la consulta.',null)
   ,('radar:commercial:ingresos-ypai-motion-performer-co-20261124',1,1,'Colombia',null,'Esperar respuesta sobre las horas pagadas, la sesión de muestra y las condiciones de grabación.',null)
 ) as p(case_key,region,slot,location,offer,next_step,followup_until)
 join sjm_ops.cases c on c.case_key=p.case_key
 where c.status in ('application_sent','response','identified','draft','eligibility_review','awaiting_response','query_sent')
   and (c.case_key<>'radar:commercial:ingresos-ypai-motion-performer-co-20261124' or (c.status='application_sent' and exists (select 1 from sjm_ops.official_application_receipts_v1 proof where proof.case_key=c.case_key and proof.application_url=c.source_url and proof.receipt_origin='verified_employer_email')))
   and (p.followup_until is null or (c.status='application_sent' and c.evidence like '%https://helpbnk.com/timeline/c1df76ee-c71b-4a3d-9fb3-8773129d7026%'))
 union all
 select 5,'gmail_sent_verified','1a265e34d6a4f5d6','2026-12-11T16:15:24.000Z'::timestamptz,null,'Spotta — Australia','Consulta de elegibilidad para entrenador fundador','query_sent','en_seguimiento','referencia_de_comprobante','Australia','query_sent','Esperar confirmación de si acepta entrenadores desde Colombia. No volver a enviar la consulta.','Perfil para entrenadores; condiciones por confirmar.','2026-12-11T16:15:24.000Z'::timestamptz,null,2
 where '2026-12-11T16:15:24.000Z'::timestamptz>=now()-interval '21 days'
 union all
 select 1,'gmail_sent_verified',g.message_id,g.sent_at,null,g.entity,g.title,'query_sent','en_seguimiento','sin_validacion_de_resultado',g.place,'query_sent',g.next_step,null,g.sent_at,null,6
 from (values
  ('1a25d58cdac1c97e','2026-12-10T00:27:10Z'::timestamptz,'Fundación INVAP','Emprendé ConCiencia 2027','Argentina','Esperar confirmación de elegibilidad desde Colombia. Solo se envió la consulta.'),
  ('1a26662e315d97d7','2026-12-11T18:34:46Z'::timestamptz,'Fundación Pymergia','Bootcamp gratuito Impulso Digital','Colombia','Esperar confirmación del cupo solicitado por correo. No hay inscripción confirmada.')
 ) g(message_id,sent_at,entity,title,place,next_step)
 where g.sent_at>=now()-interval '21 days'
), qualified as (
 select s.*,coalesce('case:'||s.exact_key,'row:'||s.source_system||':'||s.source_id) as identity_key
 from source s
 where (s.exact_key is not null or (s.source_system is not null and s.source_id is not null))
), dedup as (
 select distinct on (region_id,identity_key) * from qualified 
 order by region_id,identity_key,(source_system='priority_exact') desc,last_changed_at desc nulls last,source_system,source_id
), current_only as (
 select * from dedup
 where archive_bucket <> 'archivado' and lower(entity||' '||title) !~ '(body[[:space:]]*te(ch|l)|staffing|longevo|hubbog)'
   and (live_deadline is null or live_deadline>=now())
   and (
    (live_deadline>=now() and lower(live_status) in ('identified','eligibility_review','eligibility_pending','eligibility_check','draft','needs_owner_approval','application_sent','awaiting_response','response','approved','postulación enviada con acuse','pendiente respuesta','verificando requisitos','requiere autorización','respuesta recibida'))
    or (live_deadline is null and live_updated>=now()-interval '21 days' and lower(live_status) in ('application_sent','awaiting_response','postulación enviada con acuse','pendiente respuesta'))
    or (source_system in ('gmail_sent_verified','priority_exact') and live_status='query_sent' and live_updated>=now()-interval '21 days')
   )
), picked as (
 select * from current_only order by last_changed_at desc nulls last,region_id,identity_key limit 500
), event_data as (
 select a.case_key,jsonb_agg(jsonb_build_object('at',a.event_time,'kind',left(a.event_type,72),'prior',left(a.prior_status,72),'status',left(a.new_status,72)) order by a.event_time desc,a.id desc) events
 from sjm_ops.case_audit a
 join (select distinct exact_key from picked where exact_key is not null) keys on a.case_key=keys.exact_key
 group by a.case_key
), badges as (
 select p.region_id region,p.slot_category slot,left(p.entity,150) entity,left(p.title,180) title,
   left(p.live_status,100) status,false archived,
   left(p.verification_level,90) verification,p.live_updated updated,case when p.exact_key in ('funding:human:100-dreams-dubai-2026','funding:human:beeah-future-pioneers-2026') then null else p.live_deadline end due,
   case when length(p.recorded_country)<=70 and p.recorded_country !~* '(@|https?://)' then p.recorded_country end as place,
   case when p.recorded_next is not null and p.recorded_next !~* '(pass(word|code)|contraseña|credencial|otp|api[ _-]?key|token|https?://|[[:alnum:]._%+-]+@[[:alnum:].-]+)' then left(regexp_replace(p.recorded_next,'[[:space:]]+',' ','g'),210) end as next_step,
   case when p.recorded_offer is not null and p.recorded_offer !~* '(pass(word|code)|contraseña|credencial|otp|api[ _-]?key|token|https?://|[[:alnum:]._%+-]+@[[:alnum:].-]+)' then left(regexp_replace(p.recorded_offer,'[[:space:]]+',' ','g'),120) end as offer,
   coalesce(e.events,'[]'::jsonb) events
 from picked p left join event_data e on e.case_key=p.exact_key
)
select jsonb_build_object('total',(select count(*) from current_only),'items',coalesce(jsonb_agg(to_jsonb(badges) order by updated desc nulls last,region,title),'[]'::jsonb)) into history from badges;

 -- Keep existing current-only history unchanged. Additional archive uses the same
 -- owner gate above and a live session check; no credentials or raw evidence.
 IF auth.uid() IS NOT NULL AND EXISTS (
  SELECT 1 FROM auth.sessions s WHERE s.user_id=auth.uid()
   AND s.id::text=auth.jwt()->>'session_id'
   AND (s.not_after IS NULL OR s.not_after>now())
 ) THEN
  SELECT jsonb_build_object('total',count(*),'receipts',count(*) FILTER (WHERE official_application_receipt),
   'items',coalesce(jsonb_agg(jsonb_build_object(
    'entity',left(coalesce(entity,'Sin entidad'),150),'title',left(coalesce(program,'Sin título'),180),
    'status',left(coalesce(case_status,'Sin estado'),100),'stage',left(coalesce(pipeline_stage,'Sin etapa'),100),
    'lane',left(coalesce(lane,'Sin clasificación'),90),'category',left(coalesce(work_category,'Sin clasificación'),90),
    'receipt',coalesce(official_application_receipt,false),'updated',updated_at)
    ORDER BY updated_at DESC NULLS LAST,case_key),'[]'::jsonb))
   INTO archive_full FROM sjm_ops.closure_360_queue_v1;
  SELECT jsonb_build_object('at',now(),
   'legacy_pending',(SELECT count(DISTINCT radar) FROM sjm_ops.mando18 WHERE tarea='buscar' AND finalizado IS NULL),
   'expansion_pending',(SELECT count(*) FROM sjm_ops.radar42_jobs WHERE finished_at IS NULL),
   'pilot_pending',(SELECT count(*) FROM sjm_ops.radar19_panel_jobs WHERE finished_at IS NULL),
   'expansion_slots',(SELECT count(*) FROM sjm_ops.radar42_slots WHERE enabled),
   'expansion_finished',(SELECT count(*) FROM sjm_ops.radar42_jobs WHERE finished_at IS NOT NULL),
   'expansion_last_finished',(SELECT max(finished_at) FROM sjm_ops.radar42_jobs),
   'last_feed',(SELECT max(recorded_at) FROM sjm_ops.radar_mundial_feed_cycles_v1))
  INTO activity_live;
 END IF;
 RETURN base||jsonb_build_object('panels',panels,'history',history,'archive_full',archive_full,'activity_live',activity_live);
END
$function$
;
