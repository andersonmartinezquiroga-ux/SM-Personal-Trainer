import test from "node:test";
import assert from "node:assert/strict";
import {SuperbrainQueue} from "./superbrain-queue.mjs";
function fakeStore(){
 const byId=new Map(),byKey=new Map();
 return {
  async insertIfAbsent(t){const k=t.ownerId+":"+t.idempotencyHash;if(byKey.has(k))return byKey.get(k);byKey.set(k,t);byId.set(t.id,t);return t;},
  async get(id){return byId.get(id);},
  async claim(){return null;},async finish(){return false;}
 };
}
test("persistent store required",()=>assert.throws(()=>new SuperbrainQueue({}),/PERSISTENT_STORE_REQUIRED/));
test("idempotent per owner",async()=>{
 const q=new SuperbrainQueue(fakeStore());
 const a=await q.submit({ownerId:"u1",intent:"Consultar radar",idempotencyKey:"req-1"});
 const b=await q.submit({ownerId:"u1",intent:"Consultar radar",idempotencyKey:"req-1"});
 assert.equal(a.id,b.id);
});
test("isolate owner on receipt read",async()=>{
 const q=new SuperbrainQueue(fakeStore());
 const t=await q.submit({ownerId:"u1",intent:"Consultar radar",idempotencyKey:"req-2"});
 assert.equal(await q.status("u2",t.id),null);
 assert.equal((await q.status("u1",t.id)).status,"queued");
});
test("sensitive operations wait approval",async()=>{
 const q=new SuperbrainQueue(fakeStore());
 const t=await q.submit({ownerId:"u1",intent:"publicar en producción",idempotencyKey:"req-3"});
 assert.equal(t.status,"needs_approval");
});
