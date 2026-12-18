-- SJM Radar: staged migration reusing the EXISTING task table.
-- NOT APPLIED. Review on isolated Neon lab branch only.
-- Existing statuses are queued/running/succeeded/failed/needs_approval.
BEGIN;
ALTER TABLE public.ia360_superbrain_tasks_lab
 ADD COLUMN IF NOT EXISTS lease_token bigint NOT NULL DEFAULT 0;
-- Existing task identity and unique(owner_id,idempotency_hash) remain intact.
CREATE OR REPLACE FUNCTION public.ia360_claim_task_lab(
 p_owner text, p_worker text, p_seconds integer DEFAULT 120)
RETURNS SETOF public.ia360_superbrain_tasks_lab
LANGUAGE plpgsql AS $$
BEGIN
 IF nullif(trim(p_owner),'') IS NULL OR nullif(trim(p_worker),'') IS NULL
    OR p_seconds NOT BETWEEN 30 AND 600 THEN
   RAISE EXCEPTION 'invalid claim arguments';
 END IF;
 RETURN QUERY WITH next_task AS (
  SELECT t.id FROM public.ia360_superbrain_tasks_lab t
  WHERE t.owner_id=p_owner AND t.attempt_count<t.max_attempts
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

CREATE OR REPLACE FUNCTION public.ia360_finish_task_lab(
 p_id uuid,p_owner text,p_worker text,p_token bigint,
 p_status text,p_result_ref text DEFAULT NULL,p_error_code text DEFAULT NULL)
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE n integer;
BEGIN
 IF p_status NOT IN ('succeeded','failed','needs_approval') THEN
  RAISE EXCEPTION 'invalid terminal status';
 END IF;
 UPDATE public.ia360_superbrain_tasks_lab
 SET status=p_status,result_ref=p_result_ref,error_code=p_error_code,
     lease_owner=NULL,lease_until=NULL,updated_at=now()
 WHERE id=p_id AND owner_id=p_owner AND status='running'
   AND lease_owner=p_worker AND lease_token=p_token AND lease_until>now();
 GET DIAGNOSTICS n=ROW_COUNT;
 RETURN n=1;
END $$;
COMMIT;
