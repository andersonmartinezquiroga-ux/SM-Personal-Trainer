import test from "node:test";
import assert from "node:assert/strict";
import {postgresIA360AdmissionStore} from "./postgres-store.mjs";
const task={id:"123e4567-e89b-42d3-a456-426614174000",ownerId:"synthetic-owner",idempotencyHash:"a".repeat(64),intent:"synthetic",specialist:"kairos",approvalRequired:true,status:"queued"};
test("restricted admission has only seven INSERT columns, cannot approve or claim; replay reads by owner",async()=>{
 const calls=[];let inserted=false;
 const db={async query(sql,params){calls.push([sql,params]);assert.doesNotMatch(sql,/DO UPDATE|DELETE|UPDATE public/);
  if(sql.startsWith("INSERT")){assert.equal(params.length,7);assert.match(sql,/ON CONFLICT \(owner_id,idempotency_hash\) DO NOTHING/);const data=inserted?[]:[task];inserted=true;return {rows:data};}
  if(sql.includes("idempotency_hash=$2"))return {rows:[task]};
  return {rows:[{id:task.id,ownerId:task.ownerId,status:"queued"}]};
 }};
 const store=postgresIA360AdmissionStore(db);
 assert.equal(store.approve,undefined);assert.equal(store.claim,undefined);assert.equal(store.finish,undefined);
 assert.equal((await store.insertIfAbsent(task)).id,task.id);
 assert.equal((await store.insertIfAbsent(task)).id,task.id);
 await assert.rejects(store.insertIfAbsent({...task,intent:"changed"}),/TASK_IDEMPOTENCY_CONFLICT/);
 await assert.rejects(store.insertIfAbsent({...task,approvalRequired:false}),/INVALID_TASK/);
 await assert.rejects(store.get(task.id,null),/UNAUTHORIZED/);
 assert.equal(await store.get(task.id,"other"),null);
 assert.deepEqual(calls[2][1],[task.ownerId,task.idempotencyHash]);
});
test("only a separately injected approval adapter can approve",async()=>{
 const store=postgresIA360AdmissionStore({query:async()=>{throw Error("writer must not update");}},
 {approveTask:async(id,ownerId)=>({id,ownerId})});
 assert.deepEqual(await store.approve(task.id,task.ownerId),{id:task.id,ownerId:task.ownerId});
});
