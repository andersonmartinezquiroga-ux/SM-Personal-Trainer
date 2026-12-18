import test from "node:test";
import assert from "node:assert/strict";
import {launchSuperbrainLab} from "./lab-launcher.mjs";
test("defaults to safe read-only preflight",async()=>{
 let starts=0,checks=0;
 const result=await launchSuperbrainLab({env:{},preflight:async()=>{checks++;return {ok:false,code:"LAB_CONNECTION_NOT_CONFIGURED"};},start:async()=>{starts++;}});
 assert.equal(result.mode,"preflight");
 assert.equal(checks,1);
 assert.equal(starts,0);
});
test("rejects worker mode without both explicit approvals",async()=>{
 let started=false;
 await assert.rejects(()=>launchSuperbrainLab({env:{IA360_SUPERBRAIN_LAB_MODE:"worker",IA360_SUPERBRAIN_LAB_ENABLED:"true"},
 handlers:{kairos:()=>{}},start:async()=>{started=true;}}),/LAB_WORKER_APPROVAL_REQUIRED/);
 assert.equal(started,false);
});
test("worker requires successful preflight before host start",async()=>{
 let started=false;
 await assert.rejects(()=>launchSuperbrainLab({env:{IA360_SUPERBRAIN_LAB_MODE:"worker",IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true",IA360_SUPERBRAIN_LAB_TASK_ID:"123e4567-e89b-42d3-a456-426614174000",IA360_SUPERBRAIN_LAB_OWNER_ID:"synthetic-owner"},
 handlers:{kairos:()=>{}},preflight:async()=>({ok:false}),start:async()=>{started=true;}}),/LAB_PREFLIGHT_FAILED/);
 assert.equal(started,false);
});
test("authorized worker launches only after safe preflight",async()=>{
 const host={ready:true};
 const result=await launchSuperbrainLab({env:{IA360_SUPERBRAIN_LAB_MODE:"worker",IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true",IA360_SUPERBRAIN_LAB_TASK_ID:"123e4567-e89b-42d3-a456-426614174000",IA360_SUPERBRAIN_LAB_OWNER_ID:"synthetic-owner"},
 handlers:{kairos:()=>{}},preflight:async()=>({ok:true}),start:async()=>host});
 assert.equal(result.host,host);
 assert.equal(result.mode,"worker");
});

test("launcher rejects unscoped worker before database preflight",async()=>{
 let checks=0,starts=0;
 await assert.rejects(()=>launchSuperbrainLab({
  env:{IA360_SUPERBRAIN_LAB_MODE:"worker",IA360_SUPERBRAIN_LAB_ENABLED:"true",
   IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true"},
  handlers:{kairos:()=>{}},
  preflight:async()=>{checks++;return {ok:true};},
  start:async()=>{starts++;}
 }),/SCOPED_LAB_TASK_REQUIRED/);
 assert.equal(checks,0);
 assert.equal(starts,0);
});
