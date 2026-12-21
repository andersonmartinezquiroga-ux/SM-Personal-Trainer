/**
 * PostgreSQL adapter for SuperbrainQueue. Inject an existing authenticated
 * pg-compatible client with query(sql, params); this file opens no connection.
 * Requires ia360_superbrain_tasks_lab schema, isolated from Radar permissions.
 */
function assertReceiptIdentity(id,ownerId){
 if(typeof ownerId!=="string"||!ownerId.trim()||ownerId!==ownerId.trim())throw Error("UNAUTHORIZED");
 if(typeof id!=="string"||!(/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(id)))throw Error("INVALID_TASK_ID");
}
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
  // Receipt reads are always owner-scoped; worker operations use claim/finish.
  async get(id,ownerId){
   assertReceiptIdentity(id,ownerId);
   const r=await db.query(`SELECT id,owner_id AS "ownerId",status,result_ref AS "resultRef",
     error_code AS "errorCode" FROM ${table} WHERE id=$1 AND owner_id=$2`,[id,ownerId]);
   const row=r.rows[0];return row?.ownerId===ownerId&&row.id===id?row:null;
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
  // Scoped laboratory recovery: an expired lease is ambiguous, never replay it.
  // Keep the same task/owner identity and affect no unrelated row.
  async reapExpiredScoped(taskId,ownerId){
   assertReceiptIdentity(taskId,ownerId);
   if(!ownerId.startsWith("synthetic-")||ownerId.length==="synthetic-".length)
    throw Error("SCOPED_SYNTHETIC_OWNER_REQUIRED");
   const r=await db.query(`UPDATE ${table} SET status='failed',
    error_code='LEASE_EXPIRED_REVIEW',lease_owner=NULL,lease_until=NULL,updated_at=now()
    WHERE id=$1::uuid AND owner_id=$2 AND status='running' AND lease_until < now()
    RETURNING id`,[taskId,ownerId]);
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

/** Restricted intake for the existing planner role: seven permitted INSERT
 * columns, SELECT by owner, and no UPDATE/DELETE/worker privileges. The
 * current lab table supplies attempt_count, max_attempts and timestamps.
 * Actual approval is a distinct, explicitly authorized server adapter.
 */
export function postgresIA360AdmissionStore(db,{approveTask}={}){
 if(!db||typeof db.query!=="function")throw Error("DB_CLIENT_REQUIRED");
 if(approveTask!==undefined&&typeof approveTask!=="function")throw Error("APPROVAL_ADAPTER_INVALID");
 const selectTask='id,owner_id AS "ownerId",idempotency_hash AS "idempotencyHash",specialist,status,approval_required AS "approvalRequired"';
 function safeResult(row,t){
  if(row.ownerId!==t.ownerId||row.idempotencyHash!==t.idempotencyHash||row.specialist!==t.specialist)throw Error("STORE_CONTRACT_VIOLATION");
  const {id,ownerId,idempotencyHash,specialist,status,approvalRequired}=row;
  return {id,ownerId,idempotencyHash,specialist,status,approvalRequired};
 }
 return Object.freeze({
  async insertIfAbsent(t){
   if(!t||typeof t.ownerId!=="string"||!t.ownerId.trim()||typeof t.intent!=="string"||!t.intent.trim()||t.approvalRequired!==true||t.status!=="queued"||!["kairos","superbrain"].includes(t.specialist)||!(/^[a-f0-9]{64}$/i.test(t.idempotencyHash)))throw Error("INVALID_TASK");
   const r=await db.query(`INSERT INTO public.ia360_superbrain_tasks_lab
    (id,owner_id,idempotency_hash,intent,specialist,approval_required,status)
    VALUES ($1,$2,$3,$4,$5,$6,$7)
    ON CONFLICT (owner_id,idempotency_hash) DO NOTHING
    RETURNING ${selectTask}`,[t.id,t.ownerId,t.idempotencyHash,t.intent,t.specialist,true,"queued"]);
   if(r.rows[0])return safeResult(r.rows[0],t);
   // A second statement sees the committed conflicting insert under READ COMMITTED.
   // No UPDATE privilege is needed; conflicting content is never silently reused.
   const prior=await db.query(`SELECT ${selectTask},intent FROM public.ia360_superbrain_tasks_lab
    WHERE owner_id=$1 AND idempotency_hash=$2`,[t.ownerId,t.idempotencyHash]);
   if(!prior.rows[0])throw Error("IDEMPOTENCY_UNCONFIRMED");
   if(prior.rows[0].intent!==t.intent||prior.rows[0].specialist!==t.specialist)throw Error("TASK_IDEMPOTENCY_CONFLICT");
   return safeResult(prior.rows[0],t);
  },
  async get(id,ownerId){
   assertReceiptIdentity(id,ownerId);
   const r=await db.query(`SELECT id,owner_id AS "ownerId",status,result_ref AS "resultRef",
     error_code AS "errorCode" FROM public.ia360_superbrain_tasks_lab WHERE id=$1 AND owner_id=$2`,[id,ownerId]);
   const row=r.rows[0];return row?.ownerId===ownerId&&row.id===id?row:null;
  },
  ...(approveTask?{async approve(id,ownerId){
   if(typeof ownerId!=="string"||!ownerId.trim())throw Error("UNAUTHORIZED");
   const row=await approveTask(id,ownerId);
   return row?.ownerId===ownerId&&row.id===id?row:null;
  }}:{})
 });
}
