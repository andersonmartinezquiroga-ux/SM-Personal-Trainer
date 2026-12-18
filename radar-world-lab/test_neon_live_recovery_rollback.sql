-- Live Neon laboratory test: expired worker lease recovery with fencing.
-- Synthetic row is deliberately rolled back in a nested subtransaction.
DO $$
DECLARE v_id uuid := '7f5c78df-8888-4888-8888-888888888888'::uuid;
v_first public.ia360_superbrain_tasks_lab%ROWTYPE;
v_second public.ia360_superbrain_tasks_lab%ROWTYPE;
v_done boolean;
BEGIN
 BEGIN
  INSERT INTO public.ia360_superbrain_tasks_lab
   (id,owner_id,idempotency_hash,intent,specialist,approval_required,status,attempt_count,max_attempts)
   VALUES(v_id,'radar-lab-recovery-rollback',repeat('8',64),'synthetic recovery','radar',true,'queued',0,3);
  SELECT * INTO v_first FROM public.ia360_claim_task_lab('radar-lab-recovery-rollback','worker-old',60);
  IF v_first.id IS DISTINCT FROM v_id OR v_first.lease_token<>1 THEN RAISE EXCEPTION 'first claim failed'; END IF;
  UPDATE public.ia360_superbrain_tasks_lab SET lease_until=now()-interval '1 second' WHERE id=v_id;
  SELECT * INTO v_second FROM public.ia360_claim_task_lab('radar-lab-recovery-rollback','worker-new',60);
  IF v_second.id IS DISTINCT FROM v_id OR v_second.lease_token<>2 OR v_second.attempt_count<>2 THEN RAISE EXCEPTION 'recovery claim failed'; END IF;
  SELECT public.ia360_finish_task_lab(v_id,'radar-lab-recovery-rollback','worker-old',1,'succeeded',NULL,NULL) INTO v_done;
  IF v_done THEN RAISE EXCEPTION 'old worker incorrectly finished'; END IF;
  SELECT public.ia360_finish_task_lab(v_id,'radar-lab-recovery-rollback','worker-new',2,'needs_approval',NULL,'synthetic_recovery') INTO v_done;
  IF NOT v_done THEN RAISE EXCEPTION 'new worker failed to finish'; END IF;
  RAISE EXCEPTION USING ERRCODE='ZX002',MESSAGE='rollback recovery test';
 EXCEPTION WHEN SQLSTATE 'ZX002' THEN NULL;
 END;
 IF EXISTS (SELECT 1 FROM public.ia360_superbrain_tasks_lab WHERE id=v_id) THEN RAISE EXCEPTION 'recovery test left row'; END IF;
END $$;
