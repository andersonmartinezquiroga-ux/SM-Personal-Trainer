-- STAGED ONLY: run exclusively after review on Neon lab branch br-long-poetry-aw1aojd0.
-- Adds a dedicated radar-only claim function; does not replace the shared claim function.
-- No production deployment and no grants included.
CREATE OR REPLACE FUNCTION public.ia360_claim_radar_task_lab(
 p_owner text, p_worker text, p_seconds integer DEFAULT 120)
RETURNS SETOF public.ia360_superbrain_tasks_lab
LANGUAGE plpgsql AS $$
BEGIN
 IF nullif(trim(p_owner),'') IS NULL OR nullif(trim(p_worker),'') IS NULL
    OR p_seconds NOT BETWEEN 30 AND 600 THEN
   RAISE EXCEPTION 'invalid radar claim arguments';
 END IF;
 RETURN QUERY WITH next_task AS (
  SELECT t.id FROM public.ia360_superbrain_tasks_lab t
  WHERE t.owner_id=p_owner AND t.specialist='radar'
    AND t.attempt_count<t.max_attempts
    AND (t.status='queued' OR (t.status='running' AND t.lease_until<=now()))
  ORDER BY t.created_at,t.id FOR UPDATE SKIP LOCKED LIMIT 1
 )
 UPDATE public.ia360_superbrain_tasks_lab t
 SET status='running',lease_owner=p_worker,
     lease_until=now()+make_interval(secs=>p_seconds),
     lease_token=t.lease_token+1,
     attempt_count=t.attempt_count+1,updated_at=now()
 FROM next_task WHERE t.id=next_task.id RETURNING t.*;
END $$;
