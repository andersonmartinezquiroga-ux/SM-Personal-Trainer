create function public.sjm_c360_mobile_read_v1() returns jsonb language plpgsql security definer set search_path='' as $mobile$ 
declare
 v_uid uuid:=auth.uid();
 v_session text:=auth.jwt()->>'session_id';
 v_result jsonb;
begin
 if v_uid is null or v_session is null or not exists(
  select 1 from auth.sessions s where s.user_id=v_uid and s.id::text=v_session and (s.not_after is null or s.not_after>now())
 ) or not exists(
  select 1 from auth.users u join sjm_ops.kairos_mentor_allowed_v1 a
   on a.email_sha256=encode(extensions.digest(lower(trim(u.email)),'sha256'),'hex')
  where u.id=v_uid and u.email_confirmed_at is not null
 ) then raise exception 'Cuenta o sesion no autorizada' using errcode='28000'; end if;
 
return jsonb_build_object('fecha',now(),'resumen',(select to_jsonb(t) from sjm_ops.c360_buenas_noticias_summary_v1 t limit 1),'radares',(select jsonb_agg(jsonb_build_object('id',radar_id,'nombre',mission,'estado',execution_state,'fecha',created_at,'revision',revision,'paso',left(next_action::text,350)) order by radar_id) from sjm_ops.c360_radar_resume_latest_v1),'errores',(select coalesce(jsonb_agg(to_jsonb(f)),'[]') from sjm_ops.delivery_failures_by_radar_v1 f));end;$mobile$;
revoke all on function public.sjm_c360_mobile_read_v1() from public,anon;
grant execute on function public.sjm_c360_mobile_read_v1() to authenticated;