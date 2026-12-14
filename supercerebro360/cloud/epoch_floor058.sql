-- Isolated lab schema only. Run once per epoch BEFORE admitting any dispatch.
-- All writers must hold the same transaction advisory lock before nextval.
BEGIN;
SET LOCAL lock_timeout='2s';
SELECT pg_advisory_xact_lock(580058);
DO $guard$
DECLARE high bigint; current_id bigint; called boolean; target numeric;
BEGIN
  IF current_database() <> 'sjm058_lab' OR EXISTS(SELECT FROM lab058.pending) THEN
    RAISE EXCEPTION 'not an empty isolated transport';
  END IF;
  SELECT max(request_id) INTO high FROM lab058.receipts;
  SELECT last_value,is_called INTO current_id,called FROM lab058.transport_id;
  IF high IS NULL OR current_id > high OR (current_id = high AND called) THEN RETURN; END IF;
  target := high::numeric + 1;
  IF target >= 9223372036854775807 THEN RAISE EXCEPTION 'sequence exhausted'; END IF;
  EXECUTE format('ALTER SEQUENCE lab058.transport_id RESTART WITH %s',target);
END $guard$;
COMMIT;
