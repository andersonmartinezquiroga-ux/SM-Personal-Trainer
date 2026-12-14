-- Isolated transactional integration, no network, no real requests, no permanent schema.
BEGIN;
CREATE TEMP TABLE sc360_jobs(
 id uuid PRIMARY KEY, task text NOT NULL CHECK(task='synthetic-checklist-v1'),
 input_digest text NOT NULL CHECK(input_digest ~ '^[a-f0-9]{64}$'),
 state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','reserved','running','completed','uncertain','blocked')),
 lease uuid UNIQUE, provider text, cost_units integer CHECK(cost_units BETWEEN 1 AND 1000),
 receipt jsonb, result_digest text, claimed_at timestamptz,
 CHECK((state='completed')=(receipt IS NOT NULL AND result_digest IS NOT NULL))
) ON COMMIT DROP;
CREATE TEMP TABLE sc360_quota(
 provider text PRIMARY KEY, plan text NOT NULL, enabled boolean NOT NULL,
 verified_until timestamptz NOT NULL, max_requests int NOT NULL CHECK(max_requests>=0),
 used_requests int NOT NULL DEFAULT 0, max_units int NOT NULL CHECK(max_units>=0),
 used_units int NOT NULL DEFAULT 0, CHECK(used_requests BETWEEN 0 AND max_requests),
 CHECK(used_units BETWEEN 0 AND max_units)
) ON COMMIT DROP;
CREATE FUNCTION pg_temp.sc360_claim(p_id uuid,p_lease uuid,p_provider text,p_cost int,p_now timestamptz)
RETURNS text LANGUAGE plpgsql AS $$
DECLARE j pg_temp.sc360_jobs%ROWTYPE; q pg_temp.sc360_quota%ROWTYPE;
BEGIN
 IF p_id IS NULL OR p_lease IS NULL OR p_now IS NULL OR p_cost IS NULL OR p_cost NOT BETWEEN 1 AND 1000 THEN RETURN 'invalid'; END IF;
 SELECT * INTO j FROM pg_temp.sc360_jobs WHERE id=p_id FOR UPDATE;
 IF NOT FOUND THEN RETURN 'missing'; END IF;
 IF j.state<>'queued' THEN RETURN 'already_'||j.state; END IF;
 SELECT * INTO q FROM pg_temp.sc360_quota WHERE provider=p_provider FOR UPDATE;
 IF NOT FOUND OR NOT q.enabled OR q.plan<>'free' OR q.verified_until<=p_now THEN RETURN 'cost_unverified'; END IF;
 IF q.used_requests>=q.max_requests OR q.used_units+p_cost>q.max_units THEN RETURN 'budget_exhausted'; END IF;
 UPDATE pg_temp.sc360_jobs SET state='reserved',lease=p_lease,provider=p_provider,cost_units=p_cost,claimed_at=p_now WHERE id=p_id;
 UPDATE pg_temp.sc360_quota SET used_requests=used_requests+1,used_units=used_units+p_cost WHERE provider=p_provider;
 RETURN 'reserved';
END $$;
CREATE FUNCTION pg_temp.sc360_start(p_id uuid,p_lease uuid)
RETURNS boolean LANGUAGE sql AS $$
 WITH started AS (UPDATE pg_temp.sc360_jobs SET state='running' WHERE id=p_id AND lease=p_lease AND state='reserved' RETURNING 1) SELECT EXISTS(SELECT 1 FROM started)
$$;
CREATE FUNCTION pg_temp.sc360_finish(p_id uuid,p_lease uuid,p_result jsonb,p_input_digest text)
RETURNS boolean LANGUAGE sql AS $$
 WITH finished AS (
 UPDATE pg_temp.sc360_jobs SET state='completed',receipt=jsonb_build_object('id',id,'task',task,'input_digest',input_digest,'provider',provider,'result',p_result),
 result_digest=encode(sha256(convert_to(jsonb_build_object('id',id,'task',task,'input_digest',input_digest,'provider',provider,'result',p_result)::text,'UTF8')),'hex')
 WHERE id=p_id AND lease=p_lease AND state='running' AND input_digest=p_input_digest
 AND p_result='{"total":11}'::jsonb
 RETURNING 1) SELECT EXISTS(SELECT 1 FROM finished)
$$;
DO $$
DECLARE a uuid:='11111111-1111-4111-8111-111111111111'; b uuid:='22222222-2222-4222-8222-222222222222'; c uuid:='33333333-3333-4333-8333-333333333333';
 l1 uuid:='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'; l2 uuid:='bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'; l3 uuid:='cccccccc-cccc-4ccc-8ccc-cccccccccccc';
 t timestamptz:='2026-01-01 12:00:00+00'; d text:=repeat('a',64); original_digest text;
BEGIN
 INSERT INTO pg_temp.sc360_jobs(id,task,input_digest) VALUES(a,'synthetic-checklist-v1',d),(b,'synthetic-checklist-v1',d),(c,'synthetic-checklist-v1',d);
 INSERT INTO pg_temp.sc360_quota(provider,plan,enabled,verified_until,max_requests,max_units) VALUES('free-lab','free',true,t+interval '1 hour',2,1000),('paid-lab','paid',true,t+interval '1 hour',10,10000);
 IF pg_temp.sc360_claim(a,l1,'paid-lab',500,t)<>'cost_unverified' THEN RAISE EXCEPTION 'paid allowed'; END IF;
 IF pg_temp.sc360_claim(a,l1,'free-lab',500,t+interval '1 hour')<>'cost_unverified' THEN RAISE EXCEPTION 'expired allowed'; END IF;
 IF pg_temp.sc360_claim(a,l1,'free-lab',500,t)<>'reserved' THEN RAISE EXCEPTION 'reservation failed'; END IF;
 IF pg_temp.sc360_claim(a,l2,'free-lab',500,t)<>'already_reserved' THEN RAISE EXCEPTION 'duplicate reserve'; END IF;
 IF pg_temp.sc360_start(a,l2) THEN RAISE EXCEPTION 'wrong lease'; END IF;
 IF NOT pg_temp.sc360_start(a,l1) THEN RAISE EXCEPTION 'start failed'; END IF;
 IF pg_temp.sc360_start(a,l1) THEN RAISE EXCEPTION 'duplicate invocation'; END IF;
 IF pg_temp.sc360_finish(a,l1,'{"total":12}',d) THEN RAISE EXCEPTION 'bad result'; END IF;
 IF pg_temp.sc360_finish(a,l2,'{"total":11}',d) THEN RAISE EXCEPTION 'wrong result lease'; END IF;
 IF pg_temp.sc360_finish(a,l1,'{"total":11}',repeat('b',64)) THEN RAISE EXCEPTION 'wrong input'; END IF;
 IF NOT pg_temp.sc360_finish(a,l1,'{"total":11}',d) THEN RAISE EXCEPTION 'finish failed'; END IF;
 SELECT result_digest INTO original_digest FROM pg_temp.sc360_jobs WHERE id=a;
 IF pg_temp.sc360_finish(a,l1,'{"total":11}',d) THEN RAISE EXCEPTION 'overwrite'; END IF;
 IF pg_temp.sc360_claim(a,l1,'free-lab',500,t)<>'already_completed' THEN RAISE EXCEPTION 'replay'; END IF;
 IF pg_temp.sc360_claim(b,l2,'free-lab',500,t)<>'reserved' OR NOT pg_temp.sc360_start(b,l2) THEN RAISE EXCEPTION 'second reserve'; END IF;
 -- Crash/timeout after admission: quarantine, no automatic replay or refund.
 UPDATE pg_temp.sc360_jobs SET state='uncertain' WHERE id=b AND state='running';
 IF pg_temp.sc360_claim(b,l2,'free-lab',500,t)<>'already_uncertain' OR pg_temp.sc360_start(b,l2) OR pg_temp.sc360_finish(b,l2,'{"total":11}',d) THEN RAISE EXCEPTION 'uncertain replay'; END IF;
 IF pg_temp.sc360_claim(c,l3,'free-lab',1,t)<>'budget_exhausted' THEN RAISE EXCEPTION 'budget exceeded'; END IF;
 IF (SELECT result_digest FROM pg_temp.sc360_jobs WHERE id=a)<>original_digest OR (SELECT used_requests FROM pg_temp.sc360_quota WHERE provider='free-lab')<>2 OR (SELECT used_units FROM pg_temp.sc360_quota WHERE provider='free-lab')<>1000 THEN RAISE EXCEPTION 'integrity'; END IF;
END $$;
SELECT 'SC360_MODEL_PIPELINE_LAB_PASS' AS marker,count(*) FILTER(WHERE state='completed') AS completed,count(*) FILTER(WHERE state='uncertain') AS quarantined,count(*) FILTER(WHERE state='queued') AS not_dispatched,0 AS real_model_calls FROM pg_temp.sc360_jobs;
ROLLBACK;
