import test from "node:test";
import assert from "node:assert/strict";
import {runLabWorkerTick} from "./lab-worker-tick.mjs";
import {postgresSuperbrainStore} from "./postgres-store.mjs";

const id="123e4567-e89b-42d3-a456-426614174000";
const other="123e4567-e89b-42d3-a456-426614174001";
const ownerId="synthetic-recovery";
function fixture({status="running",expired=true,owner=ownerId}={}){
 const tasks=new Map([[id,{id,ownerId:owner,status,expired}],
  [other,{id:other,ownerId:"other-owner",status:"running",expired:true}]]);
 let calls=0,handlers=0;
 const db={query:async(sql,params)=>{
  calls++;
  if(sql.includes("LEASE_EXPIRED_REVIEW")){
   assert.match(sql,/WHERE id=\$1::uuid AND owner_id=\$2 AND status='running' AND lease_until < now\(\)/);
   assert.deepEqual(params,[id,ownerId]);
   const t=tasks.get(params[0]);
   if(t.ownerId===params[1]&&t.status==="running"&&t.expired){
    Object.assign(t,{status:"failed",errorCode:"LEASE_EXPIRED_REVIEW"});
    return {rows:[{id}],rowCount:1};
   }
   return {rows:[],rowCount:0};
  }
  if(sql.includes("SKIP LOCKED")){
   assert.deepEqual(params.slice(1),[id,ownerId]);
   assert.notEqual(tasks.get(id).status,"queued");
   return {rows:[],rowCount:0};
  }
  throw Error("UNEXPECTED_SQL");
 }};
 const tick=()=>runLabWorkerTick({db,taskId:id,ownerId,workerId:"restarted-worker",
  maxTasks:1,handlers:{kairos:async()=>{handlers++;},superbrain:async()=>{handlers++;}}});
 return {tasks,tick,get handlers(){return handlers},get calls(){return calls}};
}
test("restart reconciles expired scoped lease once, without replay or touching unrelated leases",async()=>{
 const f=fixture();
 const first=await f.tick(),second=await f.tick();
 assert.deepEqual([first.exhausted,second.exhausted],[1,0]);
 assert.equal(first.processed+second.processed,0);
 assert.equal(f.handlers,0);
 assert.equal(f.tasks.get(id).status,"failed");
 assert.equal(f.tasks.get(id).errorCode,"LEASE_EXPIRED_REVIEW");
 assert.deepEqual(f.tasks.get(other),{id:other,ownerId:"other-owner",status:"running",expired:true});
});
test("recovery preserves current lease, completed task and task belonging to another owner",async()=>{
 for(const options of [{expired:false},{status:"succeeded"},{owner:"synthetic-other"}]){
  const f=fixture(options),before=structuredClone(f.tasks);
  const result=await f.tick();
  assert.equal(result.exhausted,0);
  assert.equal(result.processed,0);
  assert.equal(f.handlers,0);
  assert.deepEqual(f.tasks,before);
 }
});
test("invalid scope rejects before database query",async()=>{
 let calls=0;
 const store=postgresSuperbrainStore({query:async()=>{calls++;}});
 for(const [task,owner] of [[null,ownerId],["invalid",ownerId],[id,null],[id,"real-owner"],[id,"synthetic-"]])
  await assert.rejects(()=>store.reapExpiredScoped(task,owner));
 assert.equal(calls,0);
});
