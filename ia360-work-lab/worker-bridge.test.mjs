import test from "node:test";
import assert from "node:assert/strict";
import {runOneSuperbrainTask} from "./worker-bridge.mjs";
test("no pending task does nothing",async()=>{
 const q={claim:async()=>null,finish:async()=>{throw Error("must not finish")}};
 assert.deepEqual(await runOneSuperbrainTask(q,{},"w"),{processed:false});
});
test("allowlisted specialist returns receipt",async()=>{
 const calls=[];
 const q={claim:async()=>({id:"t",ownerId:"u",intent:"radar",specialist:"radar",attemptCount:1}),
 finish:async(...args)=>{calls.push(args);return true;}};
 const r=await runOneSuperbrainTask(q,{radar:async()=>({resultRef:"receipt-1"})},"w");
 assert.equal(r.status,"succeeded");
 assert.deepEqual(calls[0],["w","t",{status:"succeeded",resultRef:"receipt-1"},1]);
});
test("unknown handler fails closed",async()=>{
 const q={claim:async()=>({id:"t",specialist:"unregistered",attemptCount:1}),finish:async()=>true};
 assert.equal((await runOneSuperbrainTask(q,{},"w")).errorCode,"HANDLER_UNAVAILABLE");
});
test("missing durable receipt fails",async()=>{
 const q={claim:async()=>({id:"t",specialist:"radar",attemptCount:1}),finish:async()=>true};
 assert.equal((await runOneSuperbrainTask(q,{radar:async()=>({})},"w")).errorCode,"HANDLER_FAILED");
});
