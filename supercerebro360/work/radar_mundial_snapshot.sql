-- IA 360 / Radar Mundial: live read-only dashboard snapshot.
-- Run only in an authenticated server-side context with approved read access.
-- No credentials, personal records, DDL, dispatch, submission, or writes.
-- Keep the existing queues; this query is not an agent or a scheduler.
WITH latest AS (
  SELECT DISTINCT ON (slot) slot, id, created_at, finished_at, report->>'state' AS state
  FROM sjm_ops.radar42_jobs ORDER BY slot, created_at DESC, id DESC
), extra AS (
  SELECT s.slot,s.region,s.category,s.enabled,l.created_at,l.finished_at,l.state
  FROM sjm_ops.radar42_slots s LEFT JOIN latest l USING(slot)
), counts AS (
  SELECT count(*) AS registered, count(*) FILTER (WHERE enabled) AS enabled,
    count(*) FILTER (WHERE finished_at IS NOT NULL) AS with_finished_job
  FROM extra
)
SELECT jsonb_build_object(
  'snapshot_at', now(),
  'supervision', jsonb_build_object(
    'component_heartbeats', COALESCE((SELECT jsonb_agg(jsonb_build_object(
      'component',component,'last_seen',last_seen,'age_seconds',
      greatest(0,extract(epoch from (now()-last_seen))::bigint)
    ) ORDER BY component) FROM sjm_ops.heartbeats),'[]'::jsonb),
    'individual_radar_heartbeat_verified', false,
    'unfinished_jobs', (SELECT count(*) FROM sjm_ops.radar42_jobs WHERE finished_at IS NULL),
    'directory_count', (SELECT count(*) FROM sjm_ops.c360_radar_directory_v1),
    'additional_count', (SELECT count(*) FROM sjm_ops.radar42_slots),
    'factory_last_tick', (SELECT max(last_tick_at) FROM sjm_ops.factory360_worker_health_v1)
  ),
  'directory', (SELECT jsonb_agg(jsonb_build_object('id',radar_id,'scope',scope_key,'state',execution_state) ORDER BY radar_id) FROM sjm_ops.c360_radar_directory_v1),
  'additional', (SELECT jsonb_agg(to_jsonb(extra) ORDER BY slot) FROM extra),
  'counts', (SELECT to_jsonb(counts) FROM counts),
  'factory', jsonb_build_object('stations',(SELECT count(*) FROM sjm_ops.factory360_stations_v1),'worker_records',(SELECT count(*) FROM sjm_ops.factory360_worker_health_v1),'last_tick',(SELECT max(last_tick_at) FROM sjm_ops.factory360_worker_health_v1)),
  'jobs', jsonb_build_object('total',(SELECT count(*) FROM sjm_ops.radar42_jobs),'finished',(SELECT count(*) FROM sjm_ops.radar42_jobs WHERE finished_at IS NOT NULL),'last_finished',(SELECT max(finished_at) FROM sjm_ops.radar42_jobs))
) AS snapshot;
