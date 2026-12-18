/**
 * PostgreSQL adapter for SuperbrainQueue. Inject an existing authenticated
 * pg-compatible client with query(sql, params); this file opens no connection.
 * Requires ia360_superbrain_tasks_lab schema, isolated from Radar permissions.
 */
export function postgresSuperbrainStore(db){
 if(!db||typeof db.query!=="function")throw Error("DB_CLIENT_REQUIRED");
 const table="ia360_superbrain_tasks_lab";
 return {
  async insertIfAbsent(t){
   const r=await db.query(`INSERT INTO ${table}
    (id,owner_id,idempotency_hash,intent,specialist,approval_required,status,attempt_count,max_attempts,created_at)
    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
    ON CONFLICT (owner_id,idempotency_hash) DO UPDATE SET idempotency_hash=EXCLUDED.idempotency_hash
    RETURNING id,owner_id AS "ownerId",idempotency_hash AS "idempotencyHash",specialist,status`,
    [t.id,t.ownerId,t.idempotencyHash,t.intent,t.specialist,t.approvalRequired,t.status,t.attemptCount,t.maxAttempts,t.createdAt]);
   return r.rows[0];
  },
  async get(id){
   const r=await db.query(`SELECT id,owner_id AS "ownerId",status,result_ref AS "resultRef",
     error_code AS "errorCode" FROM ${table} WHERE id=$1`,[id]);
   return r.rows[0]??null;
  },
  async claim(workerId){
   const r=await db.query(`WITH candidate AS (
    SELECT id FROM ${table}
    WHERE (status='queued' OR (status='running' AND lease_until < now()))
      AND approval_required=false AND attempt_count < max_attempts
    ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
   ) UPDATE ${table} t SET status='running',lease_owner=$1,
    lease_until=now()+interval '5 minutes',attempt_count=t.attempt_count+1,updated_at=now()
    FROM candidate WHERE t.id=candidate.id
    RETURNING t.id,t.owner_id AS "ownerId",t.intent,t.specialist,t.attempt_count AS "attemptCount"`,[workerId]);
   return r.rows[0]??null;
  },
  // Recover expired leases whose retry budget is exhausted.
  // Without this, a task can remain 'running' forever after worker crashes.
  async reapExhausted(){
   const r=await db.query(`UPDATE ${table} SET status='failed',
    error_code='RETRIES_EXHAUSTED',lease_owner=NULL,lease_until=NULL,updated_at=now()
    WHERE status='running' AND lease_until < now() AND attempt_count >= max_attempts
    RETURNING id`);
   return r.rowCount;
  },
  async finish(workerId,taskId,outcome){
   if(!outcome || !['succeeded','failed'].includes(outcome.status))throw Error('INVALID_OUTCOME');
   const r=await db.query(`UPDATE ${table} SET status=$3,result_ref=$4,error_code=$5,
    lease_owner=NULL,lease_until=NULL,updated_at=now()
    WHERE id=$1 AND lease_owner=$2 AND status='running' AND lease_until>now()
    RETURNING id`,[taskId,workerId,outcome.status,outcome.resultRef??null,outcome.errorCode??null]);
   return r.rowCount===1;
  }
 };
}
