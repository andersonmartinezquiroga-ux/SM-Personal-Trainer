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
    WHERE ia360_superbrain_tasks_lab.specialist=EXCLUDED.specialist AND ia360_superbrain_tasks_lab.intent=EXCLUDED.intent
    RETURNING id,owner_id AS "ownerId",idempotency_hash AS "idempotencyHash",specialist,status`,
    [t.id,t.ownerId,t.idempotencyHash,t.intent,t.specialist,t.approvalRequired,t.status,t.attemptCount,t.maxAttempts,t.createdAt]);
   if(!r.rows[0])throw Error("TASK_IDEMPOTENCY_CONFLICT");
   return r.rows[0];
  },
  async get(id,ownerId=null){
   const r=await db.query(`SELECT id,owner_id AS "ownerId",status,result_ref AS "resultRef",
     error_code AS "errorCode" FROM ${table} WHERE id=$1 AND ($2::text IS NULL OR owner_id=$2)`,[id,ownerId]);
   return r.rows[0]??null;
  },
  // Explicit, owner-scoped approval. A task must be awaiting approval;
  // no automatic approval or execution occurs during submission.
  async approve(taskId,ownerId){
   if(typeof taskId!=="string"||!taskId.trim()||typeof ownerId!=="string"||!ownerId.trim())
    throw Error("APPROVAL_IDENTITY_REQUIRED");
   const r=await db.query(`UPDATE ${table} SET approval_required=false,status='queued',updated_at=now()
    WHERE id=$1 AND owner_id=$2 AND status IN ('queued','needs_approval') AND approval_required=true
    RETURNING id,owner_id AS "ownerId",status,approval_required AS "approvalRequired"`,[taskId,ownerId]);
   return r.rows[0]??null;
  },
  async claim(workerId,taskId=null,ownerId=null){
   if(taskId!==null && (typeof ownerId!=="string"||!ownerId.startsWith("synthetic-")))
    throw Error('SCOPED_SYNTHETIC_OWNER_REQUIRED');
   if(taskId!==null && !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(taskId))
    throw Error('INVALID_SCOPED_TASK_ID');
   const r=await db.query(`WITH candidate AS (
    SELECT id FROM ${table}
    WHERE status='queued'
      AND ($2::uuid IS NULL OR (id=$2::uuid AND owner_id=$3))
      AND approval_required=false AND attempt_count < max_attempts
    ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
   ) UPDATE ${table} t SET status='running',lease_owner=$1,
    lease_until=now()+interval '5 minutes',attempt_count=t.attempt_count+1,updated_at=now()
    FROM candidate WHERE t.id=candidate.id
    RETURNING t.id,t.owner_id AS "ownerId",t.intent,t.specialist,t.attempt_count AS "attemptCount"`,[workerId,taskId,ownerId]);
   return r.rows[0]??null;
  },
  // Fail closed on ALL expired leases: previous handler may have completed an external action.
  // Never automatically replay a potentially ambiguous external action.
  async reapExhausted(){
   const r=await db.query(`UPDATE ${table} SET status='failed',
    error_code='LEASE_EXPIRED_REVIEW',lease_owner=NULL,lease_until=NULL,updated_at=now()
    WHERE status='running' AND lease_until < now()
    RETURNING id`);
   return r.rowCount;
  },
  async finish(workerId,taskId,outcome,attemptCount){
   if(!Number.isInteger(attemptCount)||attemptCount<1)throw Error('FENCING_ATTEMPT_REQUIRED');
   if(!outcome || !['succeeded','failed'].includes(outcome.status))throw Error('INVALID_OUTCOME');
   const r=await db.query(`UPDATE ${table} SET status=$3,result_ref=$4,error_code=$5,
    lease_owner=NULL,lease_until=NULL,updated_at=now()
    WHERE id=$1 AND lease_owner=$2 AND attempt_count=$6 AND status='running' AND lease_until>now()
    RETURNING id`,[taskId,workerId,outcome.status,outcome.resultRef??null,outcome.errorCode??null,attemptCount]);
   return r.rowCount===1;
  }
 };
}
