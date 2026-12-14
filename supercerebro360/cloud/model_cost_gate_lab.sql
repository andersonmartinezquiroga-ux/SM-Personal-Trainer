-- Synthetic, rollback-only integration experiment for a future cloud model adapter.
-- No provider request, credential, account change, or production mutation.
-- The quota record is a TRUSTED server-side input. Client assertions are not evidence.
BEGIN;
CREATE TEMP TABLE sc360_provider_lab (
 provider text PRIMARY KEY, verified_plan text NOT NULL, checked_at timestamptz NOT NULL,
 expires_at timestamptz NOT NULL, enabled boolean NOT NULL,
 day_utc date NOT NULL, request_limit integer NOT NULL CHECK(request_limit>=0),
 token_limit integer NOT NULL CHECK(token_limit>=0), reserved_requests integer NOT NULL DEFAULT 0,
 reserved_tokens integer NOT NULL DEFAULT 0,
 CHECK(reserved_requests BETWEEN 0 AND request_limit),
 CHECK(reserved_tokens BETWEEN 0 AND token_limit)
) ON COMMIT DROP;
CREATE TEMP TABLE sc360_model_reservations_lab (
 request_key text PRIMARY KEY, provider text NOT NULL, token_budget integer NOT NULL,
 state text NOT NULL DEFAULT 'reserved' CHECK(state IN ('reserved','uncertain','completed')),
 CHECK(token_budget BETWEEN 1 AND 1000)
) ON COMMIT DROP;
CREATE FUNCTION pg_temp.sc360_reserve(p_key text,p_provider text,p_tokens integer,p_now timestamptz)
RETURNS text LANGUAGE plpgsql AS $$
DECLARE cfg pg_temp.sc360_provider_lab%ROWTYPE; prior pg_temp.sc360_model_reservations_lab%ROWTYPE;
BEGIN
 IF p_key IS NULL OR p_key !~ '^[a-z0-9_-]{4,64}$' OR p_tokens IS NULL OR p_tokens NOT BETWEEN 1 AND 1000 OR p_now IS NULL THEN RETURN 'invalid'; END IF;
 SELECT * INTO cfg FROM pg_temp.sc360_provider_lab WHERE provider=p_provider FOR UPDATE;
 IF NOT FOUND THEN RETURN 'unverified_provider'; END IF;
 SELECT * INTO prior FROM pg_temp.sc360_model_reservations_lab WHERE request_key=p_key;
 IF FOUND THEN
   IF prior.provider IS DISTINCT FROM p_provider OR prior.token_budget IS DISTINCT FROM p_tokens THEN RETURN 'request_conflict'; END IF;
   RETURN 'existing_no_replay';
 END IF;
 IF NOT cfg.enabled OR cfg.verified_plan<>'free' OR cfg.checked_at>p_now OR cfg.expires_at<=p_now OR cfg.day_utc<>(p_now AT TIME ZONE 'UTC')::date THEN RETURN 'cost_unverified'; END IF;
 IF cfg.reserved_requests>=cfg.request_limit OR p_tokens>cfg.token_limit-cfg.reserved_tokens THEN RETURN 'local_budget_exhausted'; END IF;
 INSERT INTO pg_temp.sc360_model_reservations_lab(request_key,provider,token_budget) VALUES(p_key,p_provider,p_tokens) ON CONFLICT DO NOTHING;
 IF NOT FOUND THEN RETURN 'existing_no_replay'; END IF;
 UPDATE pg_temp.sc360_provider_lab SET reserved_requests=reserved_requests+1,reserved_tokens=reserved_tokens+p_tokens WHERE provider=p_provider;
 RETURN 'reserved_once';
END $$;
DO $$
DECLARE t timestamptz:='2026-01-01 12:00:00+00';
BEGIN
 INSERT INTO pg_temp.sc360_provider_lab(provider,verified_plan,checked_at,expires_at,enabled,day_utc,request_limit,token_limit) VALUES
 ('free-lab','free',t-interval '1 hour',t+interval '1 hour',true,'2026-01-01',2,1500),
 ('paid-lab','paid',t-interval '1 hour',t+interval '1 hour',true,'2026-01-01',2,1500),
 ('stale-lab','free',t-interval '2 hours',t-interval '1 hour',true,'2026-01-01',2,1500),
 ('disabled-lab','free',t-interval '1 hour',t+interval '1 hour',false,'2026-01-01',2,1500);
 IF pg_temp.sc360_reserve('req1','missing',500,t)<>'unverified_provider' THEN RAISE EXCEPTION 'unknown'; END IF;
 IF pg_temp.sc360_reserve('req1','paid-lab',500,t)<>'cost_unverified' THEN RAISE EXCEPTION 'paid'; END IF;
 IF pg_temp.sc360_reserve('req1','stale-lab',500,t)<>'cost_unverified' THEN RAISE EXCEPTION 'stale'; END IF;
 IF pg_temp.sc360_reserve('req1','disabled-lab',500,t)<>'cost_unverified' THEN RAISE EXCEPTION 'disabled'; END IF;
 IF pg_temp.sc360_reserve('req1','free-lab',1001,t)<>'invalid' THEN RAISE EXCEPTION 'oversize'; END IF;
 IF pg_temp.sc360_reserve('req1','free-lab',1000,t)<>'reserved_once' THEN RAISE EXCEPTION 'reserve'; END IF;
 IF pg_temp.sc360_reserve('req1','free-lab',1000,t)<>'existing_no_replay' THEN RAISE EXCEPTION 'duplicate'; END IF;
 IF pg_temp.sc360_reserve('req1','free-lab',999,t)<>'request_conflict' THEN RAISE EXCEPTION 'conflict'; END IF;
 IF pg_temp.sc360_reserve('req1','paid-lab',1000,t)<>'request_conflict' THEN RAISE EXCEPTION 'cross provider'; END IF;
 IF pg_temp.sc360_reserve('req2','free-lab',501,t)<>'local_budget_exhausted' THEN RAISE EXCEPTION 'token cap'; END IF;
 UPDATE pg_temp.sc360_model_reservations_lab SET state='uncertain' WHERE request_key='req1';
 IF pg_temp.sc360_reserve('req1','free-lab',1000,t)<>'existing_no_replay' THEN RAISE EXCEPTION 'uncertain replay'; END IF;
 IF pg_temp.sc360_reserve('req2','free-lab',500,t)<>'reserved_once' THEN RAISE EXCEPTION 'second reserve'; END IF;
 IF pg_temp.sc360_reserve('req3','free-lab',1,t)<>'local_budget_exhausted' THEN RAISE EXCEPTION 'request cap'; END IF;
 IF pg_temp.sc360_reserve('req4','free-lab',1,t+interval '1 hour')<>'cost_unverified' THEN RAISE EXCEPTION 'expired'; END IF;
 IF (SELECT reserved_requests FROM pg_temp.sc360_provider_lab WHERE provider='free-lab')<>2 OR (SELECT reserved_tokens FROM pg_temp.sc360_provider_lab WHERE provider='free-lab')<>1500 THEN RAISE EXCEPTION 'ledger mismatch'; END IF;
END $$;
SELECT 'SC360_PROVIDER_BUDGET_LAB_PASS' AS marker,14 AS decisions_checked,reserved_requests,reserved_tokens,0 AS real_provider_calls FROM pg_temp.sc360_provider_lab WHERE provider='free-lab';
ROLLBACK;
