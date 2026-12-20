import assert from "node:assert/strict";
import {test} from "node:test";
import {createRadarReader} from "./radar-reader-adapter.mjs";
test("passes authenticated owner and bounded filters to existing reader",async()=>{
 let args;
 const reader=createRadarReader({readForOwner:async a=>(args=a,{records:[{id:"sample"}],total:1})});
 const result=await reader({ownerId:"owner-a",query:{limit:"999",offset:"2",status:"pending"}});
 assert.deepEqual(args,{ownerId:"owner-a",limit:100,offset:2,status:"pending"});
 assert.equal(result.total,1);
});
test("rejects absent owner and malformed backend",async()=>{
 const reader=createRadarReader({readForOwner:async()=>({})});
 await assert.rejects(()=>reader({ownerId:"",query:{}}),/UNAUTHORIZED/);
 await assert.rejects(()=>reader({ownerId:"owner-a",query:{}}),/RADAR_BACKEND_UNAVAILABLE/);
});
