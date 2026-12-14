-- SJM360 CLOUD: read-only health of existing cloud schedulers.
-- Administrative database connection only; never expose cron schema or service keys.
-- Scheduler success is not evidence of task delivery or chat activation.
with mapping(system_name,job_name,expected_seconds) as (
 values ('Control','sjm-command-tick-v01',300),
 ('Control','sjm-c360-live-handoffs-1min-v1',60),
 ('Control','sjm-c360-external-pulse-transport-1min-v1',60),
 ('Operaciones','sjm-work-main-v02',900),
 ('Operaciones','sjm-work-handoff-sync-v1',300),
 ('Operaciones','sjm-factory360-worker-1min-v1',60),
 ('Radar Mundial','sjm-radar19-cloud-pilot-v1',30),
 ('Radar Mundial','sjm-radar42-expansion-v1',30)
), evidence as (
 select m.*,j.active,j.schedule,
  max(d.end_time) filter(where d.status='succeeded') as last_success,
  count(*) filter(where d.status='succeeded') as successes_30m,
  count(*) filter(where d.status='failed') as failures_with_timestamp_30m
 from mapping m left join cron.job j on j.jobname=m.job_name
 left join cron.job_run_details d on d.jobid=j.jobid
  and coalesce(d.start_time,d.end_time)>now()-interval '30 minutes'
 group by m.system_name,m.job_name,m.expected_seconds,j.active,j.schedule
)
select system_name,job_name,schedule,active,last_success,successes_30m,failures_with_timestamp_30m,
 case when active is null then 'missing'
 when not active then 'disabled'
 when last_success is null then 'unverified'
 when last_success<now()-make_interval(secs=>expected_seconds*3) then 'stale'
 when failures_with_timestamp_30m>0 then 'degraded'
 else 'recent_scheduler_success' end as scheduler_state
from evidence order by system_name,job_name;
-- Supercerebro requires a separately verified model/worker endpoint and receipt.
-- Rows with no timestamps are not counted in 30-minute metrics; inspect separately.
