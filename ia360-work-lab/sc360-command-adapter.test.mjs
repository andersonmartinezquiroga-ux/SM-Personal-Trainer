import test from "node:test";
import assert from "node:assert/strict";
import {commandToIA360Task, admitSC360Command} from "./sc360-command-adapter.mjs";
const cmd = {command_id:"synthetic-001",correlation_id:"trace-001",actor:"sc360-lab",
  payload:{specialist:"kairos",intent:"synthetic no-op"}};
test("stable command mapping and 64-char fingerprint",()=>{
 const a=commandToIA360Task(cmd), b=commandToIA360Task({...cmd,payload:{intent:"synthetic no-op",specialist:"kairos"}});
 assert.deepEqual(a,b);assert.match(a.id,/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-8[0-9a-f]{3}-[0-9a-f]{12}$/);
 assert.equal(a.idempotencyHash.length,64);
 assert.equal(Object.hasOwn(a,"ownerId"),false);
});
test("collision on same command ID changes fingerprint, not task ID",()=>{
 const a=commandToIA360Task(cmd),b=commandToIA360Task({...cmd,payload:{...cmd.payload,intent:"different"}});
 assert.equal(a.id,b.id);assert.notEqual(a.idempotencyHash,b.idempotencyHash);
});
test("correlation changes fingerprint without losing identity",()=>{
 const a=commandToIA360Task(cmd),b=commandToIA360Task({...cmd,correlation_id:"trace-002"});
 assert.equal(a.id,b.id);assert.notEqual(a.idempotencyHash,b.idempotencyHash);
});
test("reject unsupported specialist and malformed identity",()=>{
 assert.throws(()=>commandToIA360Task({...cmd,payload:{specialist:"shell",intent:"run"}}),/SPECIALIST_NOT_ALLOWED/);
 assert.throws(()=>commandToIA360Task({...cmd,actor:""}),/INVALID_COMMAND/);
});
test("only existing authenticated bridge may admit; no fabricated receipt",async()=>{
 await assert.rejects(()=>admitSC360Command(null,"session",cmd),/AUTHENTICATED_BRIDGE_REQUIRED/);
 let called=0;
 const result=await admitSC360Command({submit:async(session,task)=>{called++;assert.equal(session,"session");assert.equal(task.specialist,"kairos");return {status:"queued",id:task.id};}},"session",cmd);
 assert.equal(called,1);assert.equal(result.status,"queued");
});
