import test from "node:test";
import assert from "node:assert/strict";
import {runSyntheticAcceptance} from "./synthetic-acceptance.mjs";

test("full synthetic queue lifecycle: idempotent submit, scoped claim, lease, receipt",async()=>{
 const id="123e4567-e89b-42d3-a456-426614174000";
 const tasks=new Map();
 const calls=[];
 const db={query:async(sql,params=[])=>{
  calls.push({sql,params});
  if(sql.includes("INSERT INTO ia360_superbrain_tasks_lab")){
   const existing=[...tasks.values()].find(t=>t.ownerId===params[1]&&t.hash===params[2]);
   const t=existing??{id,ownerId:params[1],hash:params[2],specialist:params[4],status:params[6],resultRef:null};
   tasks.set(t.id,t);
   return {rows:[{id:t.id,ownerId:t.ownerId,idempotencyHash:t.hash,specialist:t.specialist,status:t.status}],rowCount:1};
  }
  if(sql.includes("SELECT id,owner_id AS")){
   const t=tasks.get(params[0]);
   return {rows:t?[{id:t.id,ownerId:t.ownerId,status:t.status,resultRef:t.resultRef}]:[],rowCount:t?1:0};
  }
  if(sql.includes("LEASE_EXPIRED_REVIEW")){
   assert.match(sql,/WHERE id=\$1::uuid AND owner_id=\$2 AND status='running' AND lease_until < now\(\)/);
   assert.deepEqual(params,[id,"synthetic-acceptance"]);
   return {rows:[],rowCount:0};
  }
  if(sql.includes("SKIP LOCKED")){
   assert.equal(params[1],id);
   assert.equal(params[2],"synthetic-acceptance");
   const t=tasks.get(id);
   if(t.status!=="queued")return {rows:[],rowCount:0};
   t.status="running";
   return {rows:[{id:t.id,ownerId:t.ownerId,intent:"synthetic kairos health check",specialist:"kairos",attemptCount:1}],rowCount:1};
  }
  if(sql.includes("lease_until=now()")&&sql.includes("lease_owner=$2"))
   return {rows:[{id}],rowCount:1};
  if(sql.includes("SET status=$3")){
   const t=tasks.get(params[0]);t.status=params[2];t.resultRef=params[3];
   return {rows:[{id}],rowCount:1};
  }
  throw Error("UNEXPECTED_SQL");
 }};
 const result=await runSyntheticAcceptance({db,handlers:{kairos:async task=>{
  assert.equal(task.ownerId,"synthetic-acceptance");
  return {resultRef:"synthetic-receipt-verified"};
 }}});
 assert.equal(result.id,id);
 assert.equal(result.idempotent,true);
 assert.equal(result.before,"queued");
 assert.equal(result.after,"succeeded");
 assert.equal(result.receiptPresent,true);
 assert.equal(calls.filter(x=>x.sql.includes("INSERT INTO")).length,2);
 assert.equal(calls.filter(x=>x.sql.includes("SKIP LOCKED")).length,1);
});
