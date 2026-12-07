create table sjm_ops.mando18(id bigint generated always as identity primary key, radar int not null check(radar between 1 and 18), tarea text not null check(tarea in ('siga','pendientes','seguimiento','depurar','reparar','buscar')), creado timestamptz default now(), evidencia text check(length(trim(evidencia))>=12), finalizado timestamptz, check((evidencia is null)=(finalizado is null)));
revoke all on sjm_ops.mando18 from public,anon,authenticated;
create unique index mando18_open on sjm_ops.mando18(radar,tarea) where finalizado is null;
create function sjm_ops.mando18_add(t text,n int) returns int language plpgsql set search_path='' as $$
declare c int;
begin
if n is null or n not between 0 and 18 or t is null then raise exception 'Orden inválida';end if;
insert into sjm_ops.mando18(radar,tarea) select radar_id,t from sjm_ops.c360_radar_directory_v1 where n=0 or radar_id=n on conflict do nothing;
get diagnostics c=row_count;return c;end;$$;
revoke all on function sjm_ops.mando18_add(text,int) from public,anon,authenticated;
create function public.sjm_mando18(t text,n int) returns jsonb language plpgsql security definer set search_path='' as $$
declare d jsonb; c int:=0; pulse jsonb;
begin
d:=public.sjm_c360_mobile_read_v1();
if t in ('siga','pendientes','seguimiento','depurar','reparar','buscar') then
c:=sjm_ops.mando18_add(t,n);
if t='siga' and n=0 and c>0 then pulse:=public.sjm_kairos_owner_siga_v1('SIGA');if (pulse->>'ok')::boolean is not true then raise exception 'Sin señal';end if;end if;
elsif t is distinct from 'leer' then raise exception 'Orden inválida';end if;
return d||jsonb_build_object('nuevas',c,'pulso',pulse->'pulse_result'->>'status','pendientes',(select coalesce(jsonb_agg(jsonb_build_object('radar',radar,'tarea',tarea,'id',id) order by id),'[]') from sjm_ops.mando18 where finalizado is null),'permisos',(select coalesce(jsonb_agg(jsonb_build_object('nombre',employer_label,'paso',next_safe_action)),'[]') from sjm_ops.c360_application_receipt_truth_v1 where stage='needs_authorization'));
end;$$;
revoke all on function public.sjm_mando18(text,int) from public,anon;
grant execute on function public.sjm_mando18(text,int) to authenticated;