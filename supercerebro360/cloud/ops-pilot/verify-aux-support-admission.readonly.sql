-- Read-only production preflight. The recorded technical packages do not become jobs automatically.
WITH expected(package_id) AS (VALUES
 ('AUX-20261214-PROG'),('AUX-20261214-INFRA'),('AUX-20261214-AUTO'),
 ('AUX-20261214-SEC'),('AUX-20261214-AUDIT'),('AUX-20261214-RECOVERY')
)
SELECT e.package_id,
       count(q.id) AS admitted_in_this_queue,
       count(q.id) FILTER (WHERE q.claimed_at IS NOT NULL) AS claimed_in_this_queue,
       count(q.id) FILTER (WHERE q.completed_at IS NOT NULL AND q.state='completed' AND NOT q.is_test) AS completed_in_this_queue
FROM expected e LEFT JOIN sjm_ops.work_queue q ON q.dedupe_key=e.package_id
GROUP BY e.package_id ORDER BY e.package_id;
