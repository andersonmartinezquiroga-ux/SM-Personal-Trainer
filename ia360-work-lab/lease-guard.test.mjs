import test from "node:test";
import assert from "node:assert/strict";
import {withLeaseGuard} from "./lease-guard.mjs";
test("renews before handler and cleans timer",async()=>{
 let renewals=0,clears=0,callback;
 const db={query:async(sql,params)=>{
  assert.deepEqual(params,["task-1","worker-1",1]);
  renewals++;
  return {rowCount:1,rows:[{id:"task-1"}]};
 }};
 const value=await withLeaseGuard({db,workerId:"worker-1",taskId:"task-1",attemptCount:1,
  handler:async({heartbeat,isLeaseLost})=>{
   assert.equal(isLeaseLost(),false);
   await heartbeat();
   return "receipt";
  },timers:{setInterval(fn){callback=fn;return 7;},clearInterval(id){assert.equal(id,7);clears++;}}});
 assert.equal(value,"receipt");
 assert.equal(renewals,2);
 assert.equal(clears,1);
 assert.equal(typeof callback,"function");
});
test("rejects missing lease before external handler starts",async()=>{
 let ran=false;
 await assert.rejects(()=>withLeaseGuard({db:{query:async()=>({rowCount:0})},workerId:"w",taskId:"t",attemptCount:1,handler:async()=>{ran=true;}}),/LEASE_LOST/);
 assert.equal(ran,false);
});
test("detects lease loss during handler and clears timer",async()=>{
 let calls=0,cleared=false,intervalFn;
 const db={query:async()=>({rowCount:++calls===1?1:0})};
 await assert.rejects(()=>withLeaseGuard({db,workerId:"w",taskId:"t",attemptCount:1,
  handler:async({heartbeat})=>{await assert.rejects(heartbeat(),/LEASE_LOST/);return "unsafe";},
  timers:{setInterval(fn){intervalFn=fn;return 1;},clearInterval(){cleared=true;}}}),/LEASE_LOST/);
 assert.equal(cleared,true);
 assert.equal(typeof intervalFn,"function");
});
