\set ON_ERROR_STOP on
-- Disposable PostgreSQL CI only, not production. No real accounts or device rows.
create role anon nologin;
create role authenticated nologin;
create role service_role nologin bypassrls;
create schema sjm_ops;
grant usage on schema sjm_ops to service_role;
create table public.sjm_kairos_phone_devices_v1(owner_id uuid not null, enabled boolean not null);
alter table public.sjm_kairos_phone_devices_v1 enable row level security;
grant select(owner_id,enabled) on public.sjm_kairos_phone_devices_v1 to service_role;
create table sjm_ops.sjm_device6_registry(
 device_id uuid primary key default gen_random_uuid(),
 owner_id uuid not null,
 device_type text not null check(device_type in ('android','windows')),
 display_name text not null,
 enabled boolean not null default false,
 created_at timestamptz not null default now(),
 last_seen_at timestamptz
);
alter table sjm_ops.sjm_device6_registry enable row level security;
insert into public.sjm_kairos_phone_devices_v1 values
 ('11111111-1111-4111-8111-111111111111',true),
 ('22222222-2222-4222-8222-222222222222',true),
 ('33333333-3333-4333-8333-333333333333',false);
insert into sjm_ops.sjm_device6_registry(device_id,owner_id,device_type,display_name,enabled) values
 ('dddddddd-dddd-4ddd-8ddd-dddddddddddd','11111111-1111-4111-8111-111111111111','windows','disabled fixture',false),
 ('eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee','11111111-1111-4111-8111-111111111111','android','other type',true);
