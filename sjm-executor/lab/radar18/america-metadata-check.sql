-- SELECT only. Returns two routine names and booleans; no rows from feeds or people, no bodies or credentials.
-- Run only against an approved read-only snapshot or authorized database read session.
with contracts as (
  select p.proname,p.prosrc,pg_get_function_identity_arguments(p.oid) args
  from pg_proc p join pg_namespace n on n.oid=p.pronamespace
  where n.nspname='sjm_ops' and p.proname in ('radar_mundial_america_feed_handoff_v1','radar_mundial_persist_feed_cycles_v1')
), cols as (
  select table_name,column_name from information_schema.columns where table_schema='sjm_ops' and table_name in ('radar_mundial_feed_cycles_v1','lever_discovery_cursor_v1')
)
select proname,length(args)=0 no_external_scope_argument,position('t.tarea=''siga''' in prosrc)>0 selects_siga,position('request_id IS NULL' in prosrc)>0 needs_cleared_request,
not exists(select from cols where column_name in('order_id','cycle_id','cycle_uuid','content_digest','body_sha256')) as no_exact_binding_columns
from contracts order by proname;
