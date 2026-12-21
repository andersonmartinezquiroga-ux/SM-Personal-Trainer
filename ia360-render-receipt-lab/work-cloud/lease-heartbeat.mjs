/**
 * Lab-only heartbeat for long-running tasks. Each call is conditional on the
 * current lease owner AND an unexpired lease. A lost worker cannot renew it.
 * The caller must heartbeat before lease expiry; this is not a scheduler.
 */
export function createLeaseHeartbeat(db){
 if(!db||typeof db.query!=="function")throw Error("DB_CLIENT_REQUIRED");
 return async function heartbeat({workerId,taskId,attemptCount}){
  if(typeof workerId!=="string"||!workerId.trim()||
     typeof taskId!=="string"||!taskId.trim()||
     !Number.isInteger(attemptCount)||attemptCount<1)throw Error("LEASE_IDENTITY_REQUIRED");
  const r=await db.query(`UPDATE ia360_superbrain_tasks_lab
   SET lease_until=now()+interval '5 minutes',updated_at=now()
   WHERE id=$1 AND lease_owner=$2 AND status='running'
     AND lease_until>now() AND attempt_count=$3
   RETURNING id`,[taskId,workerId,attemptCount]);
  return r.rowCount===1;
 };
}
