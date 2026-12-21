import test from "node:test";
import assert from "node:assert/strict";
import {postgresSuperbrainStore,postgresIA360AdmissionStore} from "./postgres-store.mjs";
import {SuperbrainQueue} from "./superbrain-queue.mjs";

test("receipt lookup filters by owner in database query",async()=>{
 let sql,params;
 const db={query:async(s,p)=>{sql=s;params=p;return {rows:[]};}};
 const store=postgresSuperbrainStore(db);
 const queue=new SuperbrainQueue(store);
 assert.equal(await queue.status("owner-a","123e4567-e89b-42d3-a456-426614174000"),null);
 assert.match(sql,/WHERE id=\$1 AND owner_id=\$2/);
 assert.doesNotMatch(sql,/IS NULL OR owner_id/);
 assert.deepEqual(params,["123e4567-e89b-42d3-a456-426614174000","owner-a"]);
});
test("receipt lookup does not return a mismatched owner even if store violates filter",async()=>{
 const store={insertIfAbsent:async()=>{},get:async()=>({id:"123e4567-e89b-42d3-a456-426614174000",ownerId:"other",status:"succeeded",resultRef:"secret"}),
  claim:async()=>null,finish:async()=>true};
 assert.equal(await new SuperbrainQueue(store).status("owner-a","123e4567-e89b-42d3-a456-426614174000"),null);
});

test("receipt lookup rejects missing owner and task before database access",async()=>{
 let queries=0;
 const db={query:async()=>{queries++;return {rows:[]};}};
 const queue=new SuperbrainQueue(postgresSuperbrainStore(db));
 for(const ownerId of [null,undefined,"","   "]){
  await assert.rejects(()=>queue.status(ownerId,"123e4567-e89b-42d3-a456-426614174000"),/OWNER_REQUIRED/);
 }
 await assert.rejects(()=>queue.status("owner-a",""),/TASK_ID_REQUIRED/);
 assert.equal(queries,0);
});

test("invalid receipt task UUID is rejected without SQL",async()=>{
 let queries=0;
 const queue=new SuperbrainQueue(postgresSuperbrainStore({query:async()=>{queries++;return {rows:[]};}}));
 for(const id of ["not-a-uuid","123", "00000000-0000-0000-0000-000000000000"]){
  await assert.rejects(()=>queue.status("owner-a",id),/INVALID_TASK_ID/);
 }
 assert.equal(queries,0);
});

const receiptId="123e4567-e89b-42d3-a456-426614174000";
const otherId="123e4567-e89b-42d3-a456-426614174001";
for(const [kind,factory] of [["worker",postgresSuperbrainStore],["planner",postgresIA360AdmissionStore]]){
 test(kind+" store rejects direct lookup without an exact owner and valid id",async()=>{
  let queries=0;
  const store=factory({query:async()=>{queries++;return{rows:[]}}});
  for(const owner of [undefined,null,""," "," owner-a","owner-a "])await assert.rejects(store.get(receiptId,owner),/UNAUTHORIZED/);
  for(const id of [undefined,null,"","bad-id","00000000-0000-0000-0000-000000000000"])await assert.rejects(store.get(id,"owner-a"),/INVALID_TASK_ID/);
  assert.equal(queries,0);
 });
 test(kind+" store denies foreign and wrong-id receipts even if driver misbehaves",async()=>{
  let row={id:receiptId,ownerId:"owner-b",status:"succeeded",resultRef:"secret"};
  const calls=[];const store=factory({query:async(sql,params)=>{calls.push([sql,params]);return{rows:[row]}}});
  assert.equal(await store.get(receiptId,"owner-a"),null);
  row={...row,ownerId:"owner-a",id:otherId};
  assert.equal(await store.get(receiptId,"owner-a"),null);
  row={...row,id:receiptId,resultRef:"own-receipt"};
  assert.equal((await store.get(receiptId,"owner-a")).resultRef,"own-receipt");
  for(const [sql,params] of calls){assert.match(sql,/WHERE id=\$1 AND owner_id=\$2/);assert.doesNotMatch(sql,/IS NULL OR owner_id/);assert.deepEqual(params,[receiptId,"owner-a"])}
 });
}
