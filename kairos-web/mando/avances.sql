create table sjm_ops.mando18_avances(orden bigint references sjm_ops.mando18(id), referencia text not null, detalle text not null check(length(trim(detalle)) between 12 and 1000), fecha timestamptz not null default now(),primary key(orden,referencia));
revoke all on sjm_ops.mando18_avances from public,anon,authenticated;
create function public.sjm_mando18_v2(t text,n int) returns jsonb language plpgsql security definer set search_path='' as $$
declare d jsonb;
begin
d:=public.sjm_mando18(t,n);
return d||jsonb_build_object('avances',(select coalesce(jsonb_object_agg(id::text,jsonb_build_object('detalle',detalle,'fecha',fecha)),'{}') from (select distinct on (m.id) m.id,a.detalle,a.fecha from sjm_ops.mando18 m join sjm_ops.mando18_avances a on a.orden=m.id where m.finalizado is null order by m.id,a.fecha desc,a.referencia) x),'cierres',(select coalesce(jsonb_agg(to_jsonb(z)),'[]') from (select distinct on (radar) radar,tarea,finalizado,left(evidencia,350) evidencia from sjm_ops.mando18 where finalizado is not null order by radar,finalizado desc) z));end;$$;
revoke all on function public.sjm_mando18_v2(text,int) from public,anon;
grant execute on function public.sjm_mando18_v2(text,int) to authenticated;