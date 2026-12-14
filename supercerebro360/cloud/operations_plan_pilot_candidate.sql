-- CANDIDATE ONLY. Do not apply to production as-is.
-- No GRANT or REVOKE included. Exposing a new owner RPC needs reviewed deployment.
-- One bounded internal Operations planning pilot; never a generic command or submission.
CREATE FUNCTION public.sjm_operations_plan_pilot_v1(p_action text,p_key uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO '' AS $fn$
DECLARE
 owner_id uuid:=auth.uid();
 sid text:=auth.jwt()->>'session_id';
 prefix text;
 k text;
 j sjm_ops.command_jobs%ROWTYPE;
 paused boolean;
 verified boolean;
BEGIN
 IF owner_id IS NULL OR sid IS NULL OR NOT EXISTS(
   SELECT 1 FROM auth.sessions s WHERE s.user_id=owner_id AND s.id::text=sid
   AND (s.not_after IS NULL OR s.not_after>pg_catalog.now())
 ) OR NOT EXISTS(
   SELECT 1 FROM auth.users u JOIN sjm_ops.kairos_mentor_allowed_v1 a
   ON a.email_sha256=pg_catalog.encode(extensions.digest(pg_catalog.lower(pg_catalog.btrim(u.email)),'sha256'),'hex')
   WHERE u.id=owner_id AND u.email_confirmed_at IS NOT NULL
 ) OR 1<>(SELECT count(DISTINCT u.id) FROM auth.users u JOIN sjm_ops.kairos_mentor_allowed_v1 a
   ON a.email_sha256=pg_catalog.encode(extensions.digest(pg_catalog.lower(pg_catalog.btrim(u.email)),'sha256'),'hex')
   WHERE u.email_confirmed_at IS NOT NULL) THEN
   RAISE EXCEPTION 'Cuenta o sesion no autorizada' USING ERRCODE='28000';
 END IF;
 IF p_action IS NULL OR p_action NOT IN ('request','receipt') OR p_key IS NULL OR
 p_key::text !~ '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$' THEN
   RAISE EXCEPTION 'Solicitud invalida' USING ERRCODE='22023';
 END IF;
 prefix:='sjm-ops-plan-pilot-v1-'||owner_id::text||'-';
 k:=prefix||p_key::text;
 IF p_action='request' THEN
   IF NOT pg_catalog.pg_try_advisory_xact_lock(360102051) THEN
      RETURN pg_catalog.jsonb_build_object('state','busy','scope','internal_plan_only');
   END IF;
   IF NOT EXISTS(SELECT 1 FROM sjm_ops.command_jobs WHERE request_key=k) THEN
     IF EXISTS(SELECT 1 FROM sjm_ops.command_jobs WHERE pg_catalog.left(request_key,pg_catalog.length(prefix))=prefix) THEN
       RETURN pg_catalog.jsonb_build_object('state','pilot_already_used','scope','internal_plan_only');
     END IF;
     -- Match the existing owner mando18_v3 pause semantics; no row means not paused.
     SELECT coalesce((SELECT pausa FROM sjm_ops.mando18_modo ORDER BY id DESC LIMIT 1),false) INTO paused;
     IF paused IS DISTINCT FROM false OR
       (sjm_ops.classify_authorization('sjm_internal','organize_tasks','*')->>'level') IS DISTINCT FROM 'automatic' THEN
       RETURN pg_catalog.jsonb_build_object('state','policy_blocked','scope','internal_plan_only');
     END IF;
     IF EXISTS(SELECT 1 FROM sjm_ops.command_jobs WHERE action_code='organize_tasks'
       AND status IN ('queued','running','awaiting_external','needs_authorization')) THEN
       RETURN pg_catalog.jsonb_build_object('state','existing_order','scope','internal_plan_only');
     END IF;
     PERFORM sjm_ops.submit_command('organizar tareas',k);
   END IF;
 END IF;
 SELECT * INTO j FROM sjm_ops.command_jobs WHERE request_key=k AND instruction='organizar tareas' AND action_code='organize_tasks';
 IF NOT FOUND THEN RETURN pg_catalog.jsonb_build_object('state','not_found','scope','internal_plan_only'); END IF;
 verified:=coalesce(j.status='completed' AND j.finished_at IS NOT NULL
 AND j.evidence->>'type'='internal_task_plan_and_guarded_assignment_not_execution'
 AND j.evidence->>'content_digest'=pg_catalog.md5(j.result::text)
 AND j.result->>'scope'='internal_plan_only'
 AND j.result->>'browser_execution_verified'='false',false);
 RETURN pg_catalog.jsonb_build_object('request_key',p_key,'command_id',j.id,
 'state',CASE WHEN j.status='completed' AND NOT verified THEN 'unconfirmed' ELSE j.status END,
 'receipt_verified',verified,'scope','internal_plan_only','external_execution_verified',false);
END $fn$;
-- Before any production deployment: explicit review of RPC exposure, deny anon/public,
-- test owner/non-owner sessions, cross-device duplicate handling, worker failure and rollback.
-- This candidate does not authorize submissions, launch 40 auxiliaries, or change the scheduler.
