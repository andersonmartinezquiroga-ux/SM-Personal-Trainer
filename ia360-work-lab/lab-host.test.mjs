import test from "node:test";
import assert from "node:assert/strict";
import {startSuperbrainLabHost} from "./lab-host.mjs";
test("host cannot start without explicit opt-in",async()=>{
 let connected=false;
 await assert.rejects(()=>startSuperbrainLabHost({env:{},handlers:{kairos:()=>{}},connect:async()=>{connected=true;}}),/LAB_HOST_NOT_ENABLED/);
 assert.equal(connected,false);
});
test("host rejects absent reviewed handlers before connecting",async()=>{
 await assert.rejects(()=>startSuperbrainLabHost({env:{IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true"},handlers:{}}),/REVIEWED_HANDLERS_REQUIRED/);
});
test("host starts existing scheduler and closes client on stop",async()=>{
 let started=0,stopped=0,closed=0;
 const db={end:async()=>{closed++;}};
 const host=await startSuperbrainLabHost({
  env:{IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true"},handlers:{kairos:async()=>({resultRef:"synthetic"})},
  connect:async()=>db,diagnostic:async()=>({ready:true,byStatus:{}}),
  schedulerFactory:options=>{
   assert.equal(options.intervalMs,60000);
   return {start(){started++;return true;},stop(){stopped++;},get running(){return false;},tick:async()=>({processed:0})};
  }
 });
 assert.equal(host.ready,true);
 assert.equal(started,1);
 assert.equal((await host.tick()).processed,0);
 assert.equal(await host.stop(),true);
 assert.equal(await host.stop(),false);
 assert.equal(stopped,1);
 assert.equal(closed,1);
});
test("host closes database on failed readiness",async()=>{
 let closed=0;
 await assert.rejects(()=>startSuperbrainLabHost({
  env:{IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true"},handlers:{kairos:()=>{}},
  connect:async()=>({end:async()=>{closed++;}}),diagnostic:async()=>({ready:false})
 }),/LAB_STORE_NOT_READY/);
 assert.equal(closed,1);
});
