/** Isolated Cloud lab adapter; requires authorized pg-compatible db.query. */
export function fencedWorkStore(db) {
 if(typeof db?.query!=='function')throw Error('DB_CLIENT_REQUIRED');
 const table='ia360_superbrain_tasks_lab';
 return {
  async claim(workerId){
   if(!workerId)throw Error('WORKER_REQUIRED');
   const r=await db.query(`WITH candidate AS (
    SELECT id FROM ${table} WHERE approval_required=false AND attempt_count<max_attempts
    AND ((status='queued' AND (lease_until IS NULL OR lease_until<=now()))
      OR (status='running' AND lease_until<now()))
    ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
   ) UPDATE ${table} t SET status='running',lease_owner=$1,
     lease_until=now()+interval '5 minutes',attempt_count=t.attempt_count+1,
     fencing_token=t.fencing_token+1,updated_at=now()
     FROM candidate WHERE t.id=candidate.id
     RETURNING t.id,t.owner_id AS "ownerId",t.intent,t.specialist,
       t.attempt_count AS "attemptCount",t.fencing_token AS "fencingToken"`,[workerId]);
   return r.rows[0]??null;
  },
  async finish(workerId,taskId,fencingToken,outcome){
   if(!Number.isSafeInteger(fencingToken)||fencingToken<1)throw Error('FENCING_TOKEN_REQUIRED');
   if(!['succeeded','failed'].includes(outcome?.status))throw Error('INVALID_OUTCOME');
   if(outcome.status==='succeeded'&&!outcome.resultRef?.trim())throw Error('RECEIPT_REQUIRED');
   const r=await db.query(`UPDATE ${table} SET status=$4,result_ref=$5,error_code=$6,
     lease_owner=NULL,lease_until=NULL,updated_at=now()
     WHERE id=$1 AND lease_owner=$2 AND fencing_token=$3 AND status='running'
     AND lease_until>now() RETURNING id`,
     [taskId,workerId,fencingToken,outcome.status,outcome.resultRef??null,outcome.errorCode??null]);
   return r.rowCount===1;
  },
  async retry(workerId,taskId,fencingToken,errorCode){
   if(!Number.isSafeInteger(fencingToken)||fencingToken<1)throw Error('FENCING_TOKEN_REQUIRED');
   const r=await db.query(`UPDATE ${table} SET
     status=CASE WHEN attempt_count>=max_attempts THEN 'failed' ELSE 'queued' END,
     error_code=$4,lease_owner=NULL,
     lease_until=CASE WHEN attempt_count>=max_attempts THEN NULL
       ELSE now()+make_interval(secs=>LEAST(300,5*power(2,attempt_count-1))::int) END,
     updated_at=now()
     WHERE id=$1 AND lease_owner=$2 AND fencing_token=$3 AND status='running'
     AND lease_until>now() RETURNING status`,[taskId,workerId,fencingToken,errorCode]);
   return r.rows[0]?.status??null;
  },
  async reapExhausted(){
   const r=await db.query(`UPDATE ${table} SET status='failed',error_code='RETRIES_EXHAUSTED',
     lease_owner=NULL,lease_until=NULL,updated_at=now()
     WHERE status='running' AND lease_until<now() AND attempt_count>=max_attempts RETURNING id`);
   return r.rowCount;
  }
 };
}
