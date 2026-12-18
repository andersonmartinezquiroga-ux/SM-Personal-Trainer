-- Non-persistent integration test for existing Neon laboratory task queue.
-- This DO block tests insert -> claim -> reject stale fencing -> finish,
-- then deliberately rolls back the nested subtransaction. No external sends.
DO $$
DECLARE v_id uuid := '7f5c78df-7777-4777-8777-777777777777'::uuid;
v_task public.ia360_superbrain_tasks_lab%ROWTYPE;
v_done boolean;
BEGIN
  BEGIN
    INSERT INTO public.ia360_superbrain_tasks_lab
      (id,owner_id,idempotency_hash,intent,specialist,approval_required,status,attempt_count,max_attempts)
    VALUES (v_id,'radar-lab-synthetic-rollback',repeat('7',64),
            'synthetic no external action','radar',true,'queued',0,3);
    SELECT * INTO v_task FROM public.ia360_claim_task_lab(
      'radar-lab-synthetic-rollback','worker-test',120);
    IF v_task.id IS DISTINCT FROM v_id OR v_task.lease_token <> 1
       OR v_task.status <> 'running' THEN
      RAISE EXCEPTION 'synthetic claim failed';
    END IF;
    SELECT public.ia360_finish_task_lab(v_id,'radar-lab-synthetic-rollback',
      'worker-test',0,'succeeded',NULL,NULL) INTO v_done;
    IF v_done THEN RAISE EXCEPTION 'stale token incorrectly accepted'; END IF;
    SELECT public.ia360_finish_task_lab(v_id,'radar-lab-synthetic-rollback',
      'worker-test',1,'needs_approval',NULL,'synthetic_only') INTO v_done;
    IF NOT v_done THEN RAISE EXCEPTION 'valid finish failed'; END IF;
    RAISE EXCEPTION USING ERRCODE='ZX001',MESSAGE='synthetic rollback';
  EXCEPTION WHEN SQLSTATE 'ZX001' THEN NULL;
  END;
  IF EXISTS (SELECT 1 FROM public.ia360_superbrain_tasks_lab WHERE id=v_id) THEN
    RAISE EXCEPTION 'synthetic row was not rolled back';
  END IF;
END $$;
