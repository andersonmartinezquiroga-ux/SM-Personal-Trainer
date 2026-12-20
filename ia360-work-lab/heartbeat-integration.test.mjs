import test from "node:test";
import assert from "node:assert/strict";
import {runLabWorkerTick} from "./lab-worker-tick.mjs";
test("handler can renew its own lease with exact task and worker fencing identity",async()=>{
 let claimedWorker,renewed,finished;
 const db={async query(sql,params){
  if(sql.includes("LEASE_EXPIRED_REVIEW"))return {rowCount:0,rows:[]};
  if(sql.includes("SKIP LOCKED")){
   if(claimedWorker)return {rows:[],rowCount:0};
   claimedWorker=params[0];
   return {rows:[{id:"synthetic-heartbeat",ownerId:"synthetic",intent:"test",specialist:"kairos",attemptCount:1}],rowCount:1};
  }
  if(sql.includes("lease_until=now()+interval '5 minutes'")&&sql.includes("lease_owner=$2")){
   renewed=params;return {rows:[{id:params[0]}],rowCount:1};
  }
  if(sql.includes("SET status=$3")){finished=params;return {rows:[{id:params[0]}],rowCount:1};}
  throw Error("UNEXPECTED_SQL");
 }};
 const result=await runLabWorkerTick({db,handlers:{kairos:async task=>{
  assert.equal(await task.heartbeat(),true);
  return {resultRef:"synthetic-receipt"};
 }},workerId:"worker",maxTasks:1});
 assert.equal(result.processed,1);
 assert.deepEqual(renewed,["synthetic-heartbeat",claimedWorker,1]);
 assert.equal(finished[1],claimedWorker);
 assert.equal(result.outcomes[0].status,"succeeded");
});
