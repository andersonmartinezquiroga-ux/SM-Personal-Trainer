-- Isolated PostgreSQL integration experiment; all data synthetic, transaction rolled back.
-- Candidate contract, not a migration. No networking, credentials or production writes.
BEGIN;
CREATE TEMP TABLE sc360_receipt_lab (
 operation_key text PRIMARY KEY,
 epoch timestamptz NOT NULL,
 request_id bigint NOT NULL,
 dispatched_at timestamptz NOT NULL,
 correlation text,
 state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','received','reconcile')),
 response_digest text,
 UNIQUE(epoch,request_id),
 CHECK(state<>'received' OR response_digest IS NOT NULL)
) ON COMMIT DROP;
CREATE FUNCTION pg_temp.sc360_accept(k text,e timestamptz,r bigint,t timestamptz,c text,d text)
RETURNS boolean LANGUAGE sql AS $$
 WITH changed AS (
 UPDATE pg_temp.sc360_receipt_lab l SET state='received',response_digest=d
 WHERE operation_key=k AND state='pending' AND epoch=e AND request_id=r
 AND t>=dispatched_at AND (correlation IS NULL OR correlation=c)
 AND d ~ '^[a-f0-9]{64}$' RETURNING 1
 ) SELECT EXISTS(SELECT 1 FROM changed)
$$;
DO $$
DECLARE e1 timestamptz:='2026-01-01 00:00:00+00';
 e2 timestamptz:='2026-01-02 00:00:00+00'; d text:=repeat('a',64); n integer;
BEGIN
 INSERT INTO pg_temp.sc360_receipt_lab(operation_key,epoch,request_id,dispatched_at,correlation)
 VALUES ('old',e1,1,e1,'old-nonce'),('open',e1,2,e1,'open-nonce');
 IF pg_temp.sc360_accept('old',e2,1,e2,'old-nonce',d) THEN RAISE EXCEPTION 'cross-epoch accepted'; END IF;
 IF pg_temp.sc360_accept('old',e1,1,e1-interval '1 second','old-nonce',d) THEN RAISE EXCEPTION 'stale accepted'; END IF;
 IF pg_temp.sc360_accept('old',e1,1,e1,'wrong',d) THEN RAISE EXCEPTION 'wrong correlation accepted'; END IF;
 IF pg_temp.sc360_accept('old',e1,1,e1,NULL,d) THEN RAISE EXCEPTION 'null correlation accepted'; END IF;
 IF pg_temp.sc360_accept('old',e1,1,e1,'old-nonce','bad') THEN RAISE EXCEPTION 'bad digest accepted'; END IF;
 IF NOT pg_temp.sc360_accept('old',e1,1,e1,'old-nonce',d) THEN RAISE EXCEPTION 'valid receipt rejected'; END IF;
 IF pg_temp.sc360_accept('old',e1,1,e1,'old-nonce',repeat('b',64)) THEN RAISE EXCEPTION 'replay overwrote receipt'; END IF;
 IF (SELECT response_digest FROM pg_temp.sc360_receipt_lab WHERE operation_key='old')<>d THEN RAISE EXCEPTION 'receipt mutated'; END IF;
 UPDATE pg_temp.sc360_receipt_lab SET state='reconcile' WHERE state='pending' AND epoch<>e2;
 GET DIAGNOSTICS n=ROW_COUNT;
 IF n<>1 THEN RAISE EXCEPTION 'restart reconciliation mismatch'; END IF;
 IF pg_temp.sc360_accept('open',e1,2,e2,'open-nonce',d) THEN RAISE EXCEPTION 'late receipt after reconciliation accepted'; END IF;
 INSERT INTO pg_temp.sc360_receipt_lab(operation_key,epoch,request_id,dispatched_at,correlation) VALUES ('new',e2,1,e2,'new-nonce');
 IF pg_temp.sc360_accept('new',e2,1,e2,'old-nonce',d) THEN RAISE EXCEPTION 'recycled id old nonce accepted'; END IF;
 IF NOT pg_temp.sc360_accept('new',e2,1,e2,'new-nonce',d) THEN RAISE EXCEPTION 'new epoch rejected'; END IF;
 BEGIN
 INSERT INTO pg_temp.sc360_receipt_lab(operation_key,epoch,request_id,dispatched_at) VALUES ('duplicate',e2,1,e2);
 RAISE EXCEPTION 'duplicate epoch/id allowed';
 EXCEPTION WHEN unique_violation THEN NULL; END;
 BEGIN
 INSERT INTO pg_temp.sc360_receipt_lab(operation_key,epoch,request_id,dispatched_at) VALUES ('open',e2,3,e2);
 RAISE EXCEPTION 'duplicate operation allowed';
 EXCEPTION WHEN unique_violation THEN NULL; END;
 IF (SELECT count(*) FROM pg_temp.sc360_receipt_lab WHERE state='received')<>2 OR (SELECT count(*) FROM pg_temp.sc360_receipt_lab WHERE state='reconcile')<>1 THEN RAISE EXCEPTION 'final state mismatch'; END IF;
END $$;
SELECT 'SC360_LEDGER_INTEGRATION_PASS' AS marker, count(*) AS rows, count(*) FILTER(WHERE state='received') AS received, count(*) FILTER(WHERE state='reconcile') AS reconciliation_required FROM pg_temp.sc360_receipt_lab;
ROLLBACK;
