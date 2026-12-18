import test from "node:test";
import assert from "node:assert/strict";
import {startSuperbrainLabHost} from "./lab-host.mjs";

test("direct host entrypoint refuses missing worker approval before connecting",async()=>{
 let connections=0;
 const connect=async()=>{connections++;throw Error("MUST_NOT_CONNECT");};
 for(const env of [
  {IA360_SUPERBRAIN_LAB_ENABLED:"true"},
  {IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"false"}
 ]){
  await assert.rejects(()=>startSuperbrainLabHost({
   env,handlers:{kairos:async()=>({resultRef:"synthetic"})},connect
  }),/LAB_WORKER_APPROVAL_REQUIRED/);
 }
 assert.equal(connections,0);
});

test("direct host refuses disabled mode before connecting",async()=>{
 let connections=0;
 await assert.rejects(()=>startSuperbrainLabHost({
  env:{IA360_SUPERBRAIN_LAB_ENABLED:"false",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true"},
  handlers:{kairos:async()=>({resultRef:"synthetic"})},
  connect:async()=>{connections++;}
 }),/LAB_HOST_NOT_ENABLED/);
 assert.equal(connections,0);
});

test("host rejects absent scoped task before opening Neon",async()=>{
 let connected=0;
 await assert.rejects(()=>startSuperbrainLabHost({
  env:{IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true"},
  handlers:{kairos:async()=>({resultRef:"synthetic"})},
  connect:async()=>{connected++;}
 }),/SCOPED_LAB_TASK_REQUIRED/);
 assert.equal(connected,0);
});
