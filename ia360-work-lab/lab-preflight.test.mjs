import test from "node:test";
import assert from "node:assert/strict";
import {preflightSuperbrainLab} from "./lab-preflight.mjs";
test("preflight reads diagnostic and closes database",async()=>{
 let closed=0;
 const result=await preflightSuperbrainLab({env:{},connect:async()=>({end:async()=>{closed++;}}),
  inspect:async()=>({ready:true,byStatus:{queued:2},expiredLeases:1})});
 assert.deepEqual(result,{ok:true,ready:true,counts:{queued:2},expiredLeases:1,code:"LAB_READY"});
 assert.equal(closed,1);
});
test("preflight sanitizes credential-bearing connection errors",async()=>{
 const result=await preflightSuperbrainLab({connect:async()=>{throw Error("password=very-secret");}});
 assert.deepEqual(result,{ok:false,ready:false,counts:{},expiredLeases:0,code:"LAB_CONNECTION_FAILED"});
 assert.equal(JSON.stringify(result).includes("very-secret"),false);
});
test("preflight never starts worker and reports absent table",async()=>{
 let closed=0;
 const result=await preflightSuperbrainLab({connect:async()=>({end:async()=>{closed++;}}),
  inspect:async()=>({ready:false,reason:"LAB_TABLE_MISSING"})});
 assert.equal(result.ok,false);
 assert.equal(result.code,"LAB_TABLE_MISSING");
 assert.equal(closed,1);
});
