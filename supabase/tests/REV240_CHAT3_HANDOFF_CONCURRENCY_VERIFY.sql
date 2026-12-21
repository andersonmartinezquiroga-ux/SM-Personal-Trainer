DO $concurrency_verify$
BEGIN
  IF (SELECT current_station FROM sjm_ops.factory360_items_v1
      WHERE item_key='qa-concurrent')<>5 THEN
    RAISE EXCEPTION 'primary worker did not advance the concurrent fixture to station 5';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.factory360_events_v1
      WHERE item_key='qa-concurrent' AND station_no=3 AND outcome='pass')<>1
     OR (SELECT count(*) FROM sjm_ops.factory360_events_v1
         WHERE item_key='qa-concurrent' AND station_no=4 AND outcome='pass')<>1 THEN
    RAISE EXCEPTION 'overlapping worker duplicated or omitted a confirmed stage';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.factory360_events_v1
      WHERE item_key='qa-concurrent' AND station_no=4 AND outcome='fail')<>0 THEN
    RAISE EXCEPTION 'busy concurrent call created an unexpected failure event';
  END IF;

  IF EXISTS (
    SELECT 1 FROM sjm_ops.factory360_handoff_recovery_v1
    WHERE item_key='qa-concurrent'
  ) THEN
    RAISE EXCEPTION 'successful concurrent fixture incorrectly created a recovery failure row';
  END IF;

  IF (SELECT count(*) FROM sjm_ops.official_application_receipts_v1)<>0
     OR (SELECT count(*) FROM sjm_ops.application_submission_claims_v1)<>0 THEN
    RAISE EXCEPTION 'concurrency test touched receipt or submission-claim storage';
  END IF;

  RAISE NOTICE 'PASS: overlapping worker returns busy while the primary worker holds the transaction advisory lock';
  RAISE NOTICE 'PASS: primary worker advances once and station-3/station-4 events are not duplicated';
  RAISE NOTICE 'PASS: no receipt, submission claim or recovery failure row is created by the busy worker';
END
$concurrency_verify$;
