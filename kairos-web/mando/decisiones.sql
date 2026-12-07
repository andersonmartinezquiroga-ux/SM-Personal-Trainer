create table sjm_ops.mando18_decisiones(id bigint generated always as identity primary key, caso text not null, version text not null, decision text check(decision in ('preparar','rechazar','posponer')) not null, titular uuid not null, fecha timestamptz not null default now());
create table sjm_ops.mando18_modo(id bigint generated always as identity primary key, pausa boolean not null, titular uuid not null,fecha timestamptz not null default now());
create view sjm_ops.mando18_permisos as
with base as (select a.case_key::text caso,a.employer_label nombre,s.role_label cargo,s.required_action detalle,s.official_url enlace,encode(extensions.digest(jsonb_build_array(a.case_key,a.employer_label,s.role_label,s.required_action,s.official_url,a.stage)::text,'sha256'),'hex') version from sjm_ops.c360_application_receipt_truth_v1 a join sjm_ops.c360_specialist_station_cases_v1 s using(case_key) where a.stage='needs_authorization')
select b.*,d.decision,d.fecha from base b left join lateral(select decision,fecha from sjm_ops.mando18_decisiones where version=b.version order by id desc limit 1)d on true;
create view sjm_ops.mando18_disponibles as select m.* from sjm_ops.mando18 m where finalizado is null and not coalesce((select pausa from sjm_ops.mando18_modo order by id desc limit 1),false);
revoke all on sjm_ops.mando18_decisiones,sjm_ops.mando18_modo,sjm_ops.mando18_permisos,sjm_ops.mando18_disponibles from public,anon,authenticated;
create function public.sjm_mando18_v3(t text,n int,v text default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare d jsonb; p boolean; r record;
begin
d:=public.sjm_mando18_v2('leer',0);
perform pg_advisory_xact_lock(18186003);
select coalesce((select pausa from sjm_ops.mando18_modo order by id desc limit 1),false) into p;
if t in ('pausar','reanudar') then
if p<>(t='pausar') then p:=t='pausar';insert into sjm_ops.mando18_modo(pausa,titular) values(p,auth.uid());end if;
elsif t in ('preparar','rechazar','posponer') then
select * into strict r from sjm_ops.mando18_permisos where version=v;
if r.decision is distinct from t then insert into sjm_ops.mando18_decisiones(caso,version,decision,titular) values(r.caso,v,t,auth.uid());end if;
elsif t is distinct from 'leer' then
if p then raise exception 'Mando en pausa';end if;
d:=public.sjm_mando18_v2(t,n);
end if;
return d||jsonb_build_object('pausa',p,'permisos',(select coalesce(jsonb_agg(to_jsonb(x)-'caso' order by nombre),'[]') from sjm_ops.mando18_permisos x));
end;$$;
revoke all on function public.sjm_mando18_v3(text,int,text) from public,anon;
grant execute on function public.sjm_mando18_v3(text,int,text) to authenticated;