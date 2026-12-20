import test from "node:test";
import assert from "node:assert/strict";
import {runLabWorkerTick} from "./lab-worker-tick.mjs";

test("each claimed task uses a fresh fencing identity even when worker name is reused",async()=>{
 const owners=[];
 const db={query:async(sql,params)=>{
  if(sql.includes("LEASE_EXPIRED_REVIEW"))return {rowCount:0,rows:[]};
  if(sql.includes("SKIP LOCKED")){
   owners.push(params[0]);
   return {rows:owners.length<=2?[{id:"synthetic-"+owners.length,ownerId:"synthetic",intent:"test",specialist:"kairos",attemptCount:owners.length}]:[],rowCount:1};
  }
  if(sql.includes("lease_owner=$2")&&sql.includes("lease_until=now()"))return {rowCount:1,rows:[{id:params[0]}]};
  if(sql.includes("SET status=$3"))return {rowCount:1,rows:[{id:params[0]}]};
  throw Error("UNEXPECTED_SQL");
 }};
 const result=await runLabWorkerTick({db,handlers:{kairos:async t=>({resultRef:"receipt-"+t.id})},workerId:"stable-worker",maxTasks:3});
 assert.equal(result.processed,2);
 assert.equal(owners.length,3);
 assert.equal(new Set(owners).size,3);
 assert.ok(owners.every(v=>v.startsWith("stable-worker:")));
});
