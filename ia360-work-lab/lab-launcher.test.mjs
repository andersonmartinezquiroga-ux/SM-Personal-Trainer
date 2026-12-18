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
 await assert.rejects(()=>launchSuperbrainLab({env:{IA360_SUPERBRAIN_LAB_MODE:"worker",IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true"},
 handlers:{kairos:()=>{}},preflight:async()=>({ok:false}),start:async()=>{started=true;}}),/LAB_PREFLIGHT_FAILED/);
 assert.equal(started,false);
});
test("authorized worker launches only after safe preflight",async()=>{
 const host={ready:true};
 const result=await launchSuperbrainLab({env:{IA360_SUPERBRAIN_LAB_MODE:"worker",IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true"},
 handlers:{kairos:()=>{}},preflight:async()=>({ok:true}),start:async()=>host});
 assert.equal(result.host,host);
 assert.equal(result.mode,"worker");
});
