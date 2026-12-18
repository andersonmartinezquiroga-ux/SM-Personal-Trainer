/** Read-only Neon queue preflight. Never creates, claims or changes a task. */
export async function auditSuperbrainQueue(db){
 if(!db||typeof db.query!=="function")throw Error("DB_CLIENT_REQUIRED");
 const identity=await db.query("SELECT current_database() AS database_name, to_regclass('public.ia360_superbrain_tasks_lab') AS queue_table");
 if(!identity.rows?.[0]?.queue_table)throw Error("LAB_TABLE_MISSING");
 const counts=await db.query(`SELECT status,count(*)::integer AS count
 FROM public.ia360_superbrain_tasks_lab GROUP BY status ORDER BY status`);
 const invalid=await db.query(`SELECT count(*)::integer AS count
 FROM public.ia360_superbrain_tasks_lab
 WHERE status='running' AND (lease_owner IS NULL OR lease_until IS NULL)`);
 const expired=await db.query(`SELECT count(*)::integer AS count
 FROM public.ia360_superbrain_tasks_lab
 WHERE status='running' AND lease_until<now()`);
 return {database:identity.rows[0].database_name,tablePresent:true,
  counts:counts.rows,invalidRunningLeases:invalid.rows[0]?.count??null,
  expiredRunningLeases:expired.rows[0]?.count??null,readOnly:true};
}
