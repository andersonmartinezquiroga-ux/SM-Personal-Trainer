-- Laboratory/read-only contract for public-source collector correlation. No DDL.
WITH fixture(test,epoch,sent,received,id_used,wanted) AS (VALUES
 ('same epoch',timestamp '2026-12-14 00:00',timestamp '2026-12-14 00:01',timestamp '2026-12-14 00:02',false,'accept'),
 ('old dispatch',timestamp '2026-12-14 00:00',timestamp '2026-12-13 23:59',timestamp '2026-12-14 00:02',false,'reconcile_after_restart'),
 ('old reply',timestamp '2026-12-14 00:00',timestamp '2026-12-14 00:02',timestamp '2026-12-14 00:01',false,'reject_stale_response'),
 ('id already used',timestamp '2026-12-14 00:00',timestamp '2026-12-14 00:01',timestamp '2026-12-14 00:02',true,'reconcile_reused_id'),
 ('no reply',timestamp '2026-12-14 00:00',timestamp '2026-12-14 00:01',NULL,false,'wait'),
 ('no dispatch time',timestamp '2026-12-14 00:00',NULL,timestamp '2026-12-14 00:02',false,'reconcile_after_restart')
), classified AS (
SELECT test,wanted,CASE WHEN sent IS NULL OR sent<epoch THEN 'reconcile_after_restart'
 WHEN id_used THEN 'reconcile_reused_id'
 WHEN received IS NULL THEN 'wait'
 WHEN received<sent THEN 'reject_stale_response'
 ELSE 'accept' END AS result FROM fixture)
SELECT test, result = wanted AS passed FROM classified ORDER BY test;
