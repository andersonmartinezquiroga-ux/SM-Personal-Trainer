import test from "node:test";
import assert from "node:assert/strict";
import {createLabWorkerScheduler} from "./lab-worker-scheduler.mjs";
test("rejects intervals below ten seconds and invalid handlers",()=>{
 const db={query:async()=>({rows:[],rowCount:0})};
 assert.throws(()=>createLabWorkerScheduler({db,handlers:{},workerId:"w",intervalMs:1000}),/INVALID_INTERVAL/);
 assert.throws(()=>createLabWorkerScheduler({db,workerId:"w"}),/HANDLERS_REQUIRED/);
});
test("starts only one interval and cancels it on stop",()=>{
 let added=0,removed=0,interval;
 const scheduler=createLabWorkerScheduler({db:{query:async()=>({rows:[],rowCount:0})},handlers:{},workerId:"lab",
  timers:{setInterval(fn,ms){added++;interval=ms;return 42;},clearInterval(id){assert.equal(id,42);removed++;}}});
 assert.equal(scheduler.start(),true);
 assert.equal(scheduler.start(),false);
 assert.equal(added,1);
 assert.equal(interval,60000);
 assert.equal(scheduler.stop(),true);
 assert.equal(scheduler.stop(),false);
 assert.equal(removed,1);
});
test("serializes overlapping ticks without duplicate claims",async()=>{
 let release;
 const gate=new Promise(resolve=>{release=resolve;});
 let claims=0;
 const db={query:async sql=>{
  if(sql.includes("LEASE_EXPIRED_REVIEW")){await gate;return {rowCount:0,rows:[]};}
  if(sql.includes("SKIP LOCKED")){claims++;return {rows:[],rowCount:0};}
  throw Error("UNEXPECTED_SQL");
 }};
 const scheduler=createLabWorkerScheduler({db,handlers:{},workerId:"lab"});
 const first=scheduler.tick();
 const second=await scheduler.tick();
 assert.deepEqual(second,{skipped:true,reason:"TICK_IN_PROGRESS"});
 release();
 const result=await first;
 assert.equal(result.processed,0);
 assert.equal(claims,1);
});
test("errors do not expose database details and future ticks can continue",async()=>{
 let n=0,errors=0;
 const db={query:async sql=>{
  if(sql.includes("LEASE_EXPIRED_REVIEW")&&n++===0)throw Error("sensitive database text");
  return {rows:[],rowCount:0};
 }};
 const scheduler=createLabWorkerScheduler({db,handlers:{},workerId:"lab",onError:()=>{errors++;}});
 assert.deepEqual(await scheduler.tick(),{error:true,code:"LAB_TICK_FAILED"});
 assert.equal(errors,1);
 assert.equal((await scheduler.tick()).processed,0);
});
