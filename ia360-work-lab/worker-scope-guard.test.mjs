import test from "node:test";
import assert from "node:assert/strict";
import {runOneSuperbrainTask} from "./worker-bridge.mjs";

test("worker refuses scoped task without synthetic owner before claim",async()=>{
 let claims=0;
 const queue={claim:async()=>{claims++;return null;},finish:async()=>true};
 for(const ownerId of [null,"real-owner",""]){
  await assert.rejects(()=>runOneSuperbrainTask(queue,{},"worker",{
   taskId:"123e4567-e89b-42d3-a456-426614174000",ownerId
  }),/SCOPED_SYNTHETIC_OWNER_REQUIRED/);
 }
 assert.equal(claims,0);
});
test("worker passes allowed scoped task and owner through queue",async()=>{
 let seen;
 const queue={claim:async(...args)=>{seen=args;return null;},finish:async()=>true};
 const result=await runOneSuperbrainTask(queue,{},"worker",{
  taskId:"123e4567-e89b-42d3-a456-426614174000",ownerId:"synthetic-test"
 });
 assert.deepEqual(seen,["worker","123e4567-e89b-42d3-a456-426614174000","synthetic-test"]);
 assert.deepEqual(result,{processed:false});
});
