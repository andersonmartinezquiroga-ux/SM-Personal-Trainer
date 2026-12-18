-- Radar Mundial SJM: proposed Neon laboratory schema, NOT applied automatically.
-- Existing ia360_superbrain_tasks_lab is preserved; this is a separate
-- namespaced queue only if the existing task contract cannot be reused.
-- Apply exclusively on an explicitly confirmed isolated laboratory branch.
BEGIN;
CREATE TABLE IF NOT EXISTS public.radar_work_queue_lab (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_id text NOT NULL,
  idempotency_key text NOT NULL,
  radar_id integer NOT NULL CHECK (radar_id BETWEEN 1 AND 42),
  opportunity jsonb NOT NULL,
  status text NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending','leased','completed','blocked','needs_approval')),
  attempt_count integer NOT NULL DEFAULT 0,
  max_attempts integer NOT NULL DEFAULT 3 CHECK (max_attempts BETWEEN 1 AND 10),
  lease_owner text,
  lease_until timestamptz,
  lease_token bigint NOT NULL DEFAULT 0,
  result jsonb,
  external_receipt jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (owner_id,idempotency_key),
  CHECK ((status='leased') = (lease_owner IS NOT NULL AND lease_until IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS radar_work_queue_claim_lab_idx
 ON public.radar_work_queue_lab (created_at,id)
 WHERE status IN ('pending','leased');
-- Claim one job atomically; caller MUST pass a stable worker identity.
CREATE OR REPLACE FUNCTION public.radar_claim_one_lab(p_owner text,p_worker text,p_lease_seconds integer DEFAULT 120)
RETURNS SETOF public.radar_work_queue_lab
LANGUAGE plpgsql AS $$
BEGIN
  IF nullif(trim(p_owner),'') IS NULL OR nullif(trim(p_worker),'') IS NULL
    OR p_lease_seconds NOT BETWEEN 30 AND 600 THEN
    RAISE EXCEPTION 'invalid claim parameters';
  END IF;
  RETURN QUERY
  WITH candidate AS (
    SELECT q.id FROM public.radar_work_queue_lab q
    WHERE q.owner_id=p_owner AND q.attempt_count<q.max_attempts
      AND (q.status='pending' OR (q.status='leased' AND q.lease_until<=now()))
    ORDER BY q.created_at,q.id FOR UPDATE SKIP LOCKED LIMIT 1
  )
  UPDATE public.radar_work_queue_lab q SET status='leased',lease_owner=p_worker,
    lease_until=now()+make_interval(secs=>p_lease_seconds),
    lease_token=q.lease_token+1,attempt_count=q.attempt_count+1,updated_at=now()
  FROM candidate WHERE q.id=candidate.id RETURNING q.*;
END $$;
-- Finalization requires current lease token (fencing); never manufactures receipt.
CREATE OR REPLACE FUNCTION public.radar_finish_one_lab(
 p_id uuid,p_owner text,p_worker text,p_token bigint,p_status text,p_result jsonb)
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE changed integer;
BEGIN
  IF p_status NOT IN ('completed','blocked','needs_approval') THEN
    RAISE EXCEPTION 'invalid terminal status';
  END IF;
  UPDATE public.radar_work_queue_lab SET status=p_status,result=p_result,
    lease_owner=NULL,lease_until=NULL,updated_at=now()
  WHERE id=p_id AND owner_id=p_owner AND status='leased'
    AND lease_owner=p_worker AND lease_token=p_token AND lease_until>now();
  GET DIAGNOSTICS changed=ROW_COUNT;
  RETURN changed=1;
END $$;
COMMIT;
