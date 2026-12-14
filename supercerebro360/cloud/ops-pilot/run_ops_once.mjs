import {verifyEvidenceForOps} from './verify_ci.mjs';
// The queue is deliberately a lab database. Never call an existing applicant worker.
const KIND='verify_ci_evidence';
export function initializeLabQueue(db){
 db.exec(`CREATE TABLE IF NOT EXISTS operations_pilot (
 request_id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind='verify_ci_evidence'),
 state TEXT NOT NULL CHECK(state IN ('queued','completed')),
 receipt TEXT, digest TEXT,
 CHECK ((state='queued' AND receipt IS NULL AND digest IS NULL) OR
        (state='completed' AND receipt IS NOT NULL AND digest IS NOT NULL)))`);
}
export function enqueueLabAudit(db,requestId){
 if(typeof requestId!=='string'||!/^ops-ci-[0-9a-f]{16}$/.test(requestId))throw Error('Unknown pilot request');
 db.prepare("INSERT OR IGNORE INTO operations_pilot(request_id,kind,state) VALUES(?,?,'queued')").run(requestId,KIND);
}
export function runLabAudit(db,{requestId,readVerifiedSource}){
 // All verification here is on an immutable, already collected set of CI facts.
 // No outbound calls or hosted work are made inside this database transaction.
 db.exec('BEGIN IMMEDIATE');
 try {
   const row=db.prepare('SELECT state,receipt FROM operations_pilot WHERE request_id=? AND kind=?').get(requestId,KIND);
   if(!row){db.exec('COMMIT');return {state:'not_found'};}
   if(row.state==='completed'){db.exec('COMMIT');return {state:'completed',reused:true,receipt:JSON.parse(row.receipt)};}
   const receipt=verifyEvidenceForOps({requestId,verifiedSource:readVerifiedSource()});
   const result=db.prepare("UPDATE operations_pilot SET state='completed',receipt=?,digest=? WHERE request_id=? AND state='queued'").run(JSON.stringify(receipt),receipt.digest,requestId);
   if(result.changes!==1)throw Error('Unmatched Operations receipt');
   db.exec('COMMIT');return {state:'completed',reused:false,receipt};
 } catch(error){db.exec('ROLLBACK');throw error;}
}
