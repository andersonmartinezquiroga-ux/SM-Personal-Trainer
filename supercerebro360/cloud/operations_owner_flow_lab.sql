BEGIN;
CREATE TEMP TABLE users(id uuid PRIMARY KEY,email text,email_confirmed_at timestamptz) ON COMMIT DROP;
CREATE TEMP TABLE sessions(id uuid PRIMARY KEY,user_id uuid,not_after timestamptz) ON COMMIT DROP;
CREATE TEMP TABLE kairos_mentor_allowed_v1(email_sha256 text PRIMARY KEY) ON COMMIT DROP;
CREATE TEMP TABLE mando18_modo(id bigint PRIMARY KEY,pausa boolean) ON COMMIT DROP;
CREATE TEMP TABLE command_jobs(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,request_key text UNIQUE NOT NULL,instruction text,action_code text,status text,finished_at timestamptz,evidence jsonb,result jsonb) ON COMMIT DROP;
CREATE TEMP TABLE fixture_context(uid uuid,sid uuid,policy text) ON COMMIT DROP;
CREATE FUNCTION pg_temp.fixture_uid() RETURNS uuid LANGUAGE sql AS $$ SELECT uid FROM pg_temp.fixture_context LIMIT 1 $$;
CREATE FUNCTION pg_temp.fixture_jwt() RETURNS jsonb LANGUAGE sql AS $$ SELECT jsonb_build_object('session_id',sid) FROM pg_temp.fixture_context LIMIT 1 $$;
CREATE FUNCTION pg_temp.classify_authorization(text,text,text) RETURNS jsonb LANGUAGE sql AS $$ SELECT jsonb_build_object('level',policy) FROM pg_temp.fixture_context LIMIT 1 $$;
CREATE FUNCTION pg_temp.submit_command(text,text) RETURNS jsonb LANGUAGE sql AS $$ INSERT INTO pg_temp.command_jobs(request_key,instruction,action_code,status) VALUES($2,$1,'organize_tasks','queued') ON CONFLICT DO NOTHING RETURNING jsonb_build_object('id',id) $$;
-- CANDIDATE ONLY. Do not apply to production as-is.
-- No GRANT or REVOKE included. Exposing a new owner RPC needs reviewed deployment.
-- One bounded internal Operations planning pilot; never a generic command or submission.
CREATE FUNCTION pg_temp.sjm_operations_plan_pilot_v1(p_action text,p_key uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO '' AS $fn$
DECLARE
 owner_id uuid:=pg_temp.fixture_uid();
 sid text:=pg_temp.fixture_jwt()->>'session_id';
 prefix text;
 k text;
 j pg_temp.command_jobs%ROWTYPE;
 paused boolean;
 verified boolean;
BEGIN
 IF owner_id IS NULL OR sid IS NULL OR NOT EXISTS(
   SELECT 1 FROM pg_temp.sessions s WHERE s.user_id=owner_id AND s.id::text=sid
   AND (s.not_after IS NULL OR s.not_after>pg_catalog.now())
 ) OR NOT EXISTS(
   SELECT 1 FROM pg_temp.users u JOIN pg_temp.kairos_mentor_allowed_v1 a
   ON a.email_sha256=pg_catalog.encode(extensions.digest(pg_catalog.lower(pg_catalog.btrim(u.email)),'sha256'),'hex')
   WHERE u.id=owner_id AND u.email_confirmed_at IS NOT NULL
 ) OR 1<>(SELECT count(DISTINCT u.id) FROM pg_temp.users u JOIN pg_temp.kairos_mentor_allowed_v1 a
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
   IF NOT pg_catalog.pg_try_advisory_xact_lock(-360102051) THEN
      RETURN pg_catalog.jsonb_build_object('state','busy','scope','internal_plan_only');
   END IF;
   IF NOT EXISTS(SELECT 1 FROM pg_temp.command_jobs WHERE request_key=k) THEN
     IF EXISTS(SELECT 1 FROM pg_temp.command_jobs WHERE pg_catalog.left(request_key,pg_catalog.length(prefix))=prefix) THEN
       RETURN pg_catalog.jsonb_build_object('state','pilot_already_used','scope','internal_plan_only');
     END IF;
     SELECT coalesce((SELECT pausa FROM pg_temp.mando18_modo ORDER BY id DESC LIMIT 1),false) INTO paused;
     IF paused IS DISTINCT FROM false OR
       (pg_temp.classify_authorization('sjm_internal','organize_tasks','*')->>'level') IS DISTINCT FROM 'automatic' THEN
       RETURN pg_catalog.jsonb_build_object('state','policy_blocked','scope','internal_plan_only');
     END IF;
     IF EXISTS(SELECT 1 FROM pg_temp.command_jobs WHERE action_code='organize_tasks'
       AND status IN ('queued','running','awaiting_external','needs_authorization')) THEN
       RETURN pg_catalog.jsonb_build_object('state','existing_order','scope','internal_plan_only');
     END IF;
     PERFORM pg_temp.submit_command('organizar tareas',k);
   END IF;
 END IF;
 SELECT * INTO j FROM pg_temp.command_jobs WHERE request_key=k AND instruction='organizar tareas' AND action_code='organize_tasks';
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

DO $$
DECLARE o uuid:='11111111-1111-4111-8111-111111111111'; n uuid:='22222222-2222-4222-8222-222222222222'; s uuid:='33333333-3333-4333-8333-333333333333'; t uuid:='44444444-4444-4444-8444-444444444444'; k uuid:='55555555-5555-4555-8555-555555555555'; k2 uuid:='66666666-6666-4666-8666-666666666666'; r jsonb; prior bigint;
BEGIN
 INSERT INTO pg_temp.users VALUES(o,'owner@example.invalid',now()),(n,'other@example.invalid',now());
 INSERT INTO pg_temp.sessions VALUES(s,o,now()+interval '1 hour'),(t,n,now()+interval '1 hour');
 INSERT INTO pg_temp.kairos_mentor_allowed_v1 VALUES(encode(extensions.digest('owner@example.invalid','sha256'),'hex'));
 INSERT INTO pg_temp.fixture_context VALUES(NULL,NULL,'automatic');
 BEGIN PERFORM pg_temp.sjm_operations_plan_pilot_v1('request',k); RAISE EXCEPTION 'anonymous accepted'; EXCEPTION WHEN SQLSTATE '28000' THEN NULL; END;
 UPDATE pg_temp.fixture_context SET uid=n,sid=t;
 BEGIN PERFORM pg_temp.sjm_operations_plan_pilot_v1('request',k); RAISE EXCEPTION 'other accepted'; EXCEPTION WHEN SQLSTATE '28000' THEN NULL; END;
 UPDATE pg_temp.fixture_context SET uid=o,sid=t;
 BEGIN PERFORM pg_temp.sjm_operations_plan_pilot_v1('request',k); RAISE EXCEPTION 'mismatched session accepted'; EXCEPTION WHEN SQLSTATE '28000' THEN NULL; END;
 UPDATE pg_temp.fixture_context SET sid=s;
 UPDATE pg_temp.sessions SET not_after=now()-interval '1 second' WHERE id=s;
 BEGIN PERFORM pg_temp.sjm_operations_plan_pilot_v1('request',k); RAISE EXCEPTION 'expired accepted'; EXCEPTION WHEN SQLSTATE '28000' THEN NULL; END;
 UPDATE pg_temp.sessions SET not_after=now()+interval '1 hour' WHERE id=s;
 BEGIN PERFORM pg_temp.sjm_operations_plan_pilot_v1('submit',k); RAISE EXCEPTION 'arbitrary command accepted'; EXCEPTION WHEN SQLSTATE '22023' THEN NULL; END;
 IF pg_temp.sjm_operations_plan_pilot_v1('receipt',k)->>'state'<>'not_found' THEN RAISE EXCEPTION 'missing receipt'; END IF;
 UPDATE pg_temp.fixture_context SET policy='express';
 IF pg_temp.sjm_operations_plan_pilot_v1('request',k)->>'state'<>'policy_blocked' THEN RAISE EXCEPTION 'empty pause registry must not bypass policy'; END IF;
 UPDATE pg_temp.fixture_context SET policy='automatic';
 INSERT INTO pg_temp.mando18_modo VALUES(1,true);
 IF pg_temp.sjm_operations_plan_pilot_v1('request',k)->>'state'<>'policy_blocked' THEN RAISE EXCEPTION 'pause ignored'; END IF;
 UPDATE pg_temp.mando18_modo SET pausa=false;
 UPDATE pg_temp.fixture_context SET policy='express';
 IF pg_temp.sjm_operations_plan_pilot_v1('request',k)->>'state'<>'policy_blocked' THEN RAISE EXCEPTION 'policy ignored'; END IF;
 UPDATE pg_temp.fixture_context SET policy='automatic';
 INSERT INTO pg_temp.command_jobs(request_key,instruction,action_code,status) VALUES('fixture-other','organizar tareas','organize_tasks','running');
 IF pg_temp.sjm_operations_plan_pilot_v1('request',k)->>'state'<>'existing_order' THEN RAISE EXCEPTION 'existing ignored'; END IF;
 UPDATE pg_temp.command_jobs SET status='cancelled' WHERE request_key='fixture-other';
 DELETE FROM pg_temp.mando18_modo; -- same state as current live registry; default is unpaused
 r:=pg_temp.sjm_operations_plan_pilot_v1('request',k); prior:=(r->>'command_id')::bigint;
 IF r->>'state'<>'queued' OR prior IS NULL THEN RAISE EXCEPTION 'queue failed'; END IF;
 IF (pg_temp.sjm_operations_plan_pilot_v1('request',k)->>'command_id')::bigint<>prior THEN RAISE EXCEPTION 'same key duplicate'; END IF;
 IF pg_temp.sjm_operations_plan_pilot_v1('request',k2)->>'state'<>'pilot_already_used' THEN RAISE EXCEPTION 'different key duplicate'; END IF;
 UPDATE pg_temp.command_jobs SET status='completed',finished_at=now(),result='{"scope":"internal_plan_only","browser_execution_verified":false}'::jsonb,evidence='{"type":"internal_task_plan_and_guarded_assignment_not_execution","content_digest":"wrong"}'::jsonb WHERE id=prior;
 IF pg_temp.sjm_operations_plan_pilot_v1('receipt',k)->>'state'<>'unconfirmed' THEN RAISE EXCEPTION 'false receipt'; END IF;
 UPDATE pg_temp.command_jobs SET evidence=jsonb_build_object('type','internal_task_plan_and_guarded_assignment_not_execution','content_digest',md5(result::text)) WHERE id=prior;
 r:=pg_temp.sjm_operations_plan_pilot_v1('receipt',k);
 IF r->>'state'<>'completed' OR r->>'receipt_verified'<>'true' OR r->>'external_execution_verified'<>'false' THEN RAISE EXCEPTION 'valid receipt rejected'; END IF;
 IF (SELECT count(*) FROM pg_temp.command_jobs WHERE request_key LIKE 'sjm-ops-plan-pilot-v1-%')<>1 THEN RAISE EXCEPTION 'duplicate row'; END IF;
END $$;
SELECT 'SC360_OPS_OWNER_FLOW_PASS' AS marker,16 AS assertions,1 AS synthetic_pilot,0 AS real_orders;
ROLLBACK;