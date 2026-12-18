/**
 * Read-only diagnostic for the existing Superbrain lab store.
 * Never creates tables, modifies permissions, or invokes workers.
 */
export async function inspectSuperbrainStore(db){
 if(!db||typeof db.query!=="function")throw Error("DB_CLIENT_REQUIRED");
 const existence=await db.query(
  "SELECT to_regclass('ia360_superbrain_tasks_lab') AS table_name");
 if(!existence.rows?.[0]?.table_name)return {ready:false,reason:"LAB_TABLE_MISSING"};
 const counts=await db.query(
  "SELECT status, count(*)::int AS total FROM ia360_superbrain_tasks_lab GROUP BY status");
 const byStatus=Object.fromEntries((counts.rows??[]).map(r=>[r.status,Number(r.total)]));
 const overdue=await db.query(
  "SELECT count(*)::int AS total FROM ia360_superbrain_tasks_lab WHERE status='running' AND lease_until < now()");
 return {ready:true,byStatus,expiredLeases:Number(overdue.rows?.[0]?.total??0)};
}
