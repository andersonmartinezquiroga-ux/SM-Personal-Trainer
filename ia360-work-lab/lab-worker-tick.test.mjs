import test from "node:test";
import assert from "node:assert/strict";
import {runLabWorkerTick} from "./lab-worker-tick.mjs";
test("refuses missing database and unbounded work",async()=>{
 await assert.rejects(()=>runLabWorkerTick({db:null,handlers:{},workerId:"lab"}),/DB_CLIENT_REQUIRED/);
 await assert.rejects(()=>runLabWorkerTick({db:{query:async()=>({rows:[],rowCount:0})},handlers:{},workerId:"lab",maxTasks:100}),/INVALID_TICK_LIMIT/);
});
test("reaps expired leases and safely exits empty queue",async()=>{
 const queries=[];
 const db={query:async(sql)=>{queries.push(sql);return {rows:[],rowCount:2};}};
 const result=await runLabWorkerTick({db,handlers:{},workerId:"lab-worker"});
 assert.equal(result.exhausted,2);
 assert.equal(result.processed,0);
 assert.equal(result.liveSchedulerEnabled,false);
 assert.match(queries[0],/LEASE_EXPIRED_REVIEW/);
 assert.match(queries[1],/SKIP LOCKED/);
});
test("executes reviewed handler and verifies receipt was saved",async()=>{
 const queries=[];
 const db={query:async(sql)=>{
 queries.push(sql);
 if(sql.includes("SKIP LOCKED"))return {rows:queries.filter(q=>q.includes("SKIP LOCKED")).length===1?[{id:"test-1",ownerId:"test-owner",intent:"synthetic",specialist:"kairos",attemptCount:1}]:[],rowCount:1};
 if(sql.includes("lease_owner=$2")&&sql.includes("lease_until=now()"))return {rows:[{id:"test-1"}],rowCount:1};
 if(sql.includes("SET status=$3"))return {rows:[{id:"test-1"}],rowCount:1};
 return {rows:[],rowCount:0};
 }};
 const result=await runLabWorkerTick({db,handlers:{kairos:async()=>({resultRef:"synthetic-receipt-1"})},workerId:"lab",maxTasks:2});
 assert.equal(result.processed,1);
 assert.equal(result.outcomes[0].status,"succeeded");
 assert.equal(result.outcomes[0].resultRef,"synthetic-receipt-1");
 assert.equal(result.liveSchedulerEnabled,false);
});
