import test from "node:test";
import assert from "node:assert/strict";
import {postgresSuperbrainStore} from "./postgres-store.mjs";
import {SuperbrainQueue} from "./superbrain-queue.mjs";

test("receipt lookup filters by owner in database query",async()=>{
 let sql,params;
 const db={query:async(s,p)=>{sql=s;params=p;return {rows:[]};}};
 const store=postgresSuperbrainStore(db);
 const queue=new SuperbrainQueue(store);
 assert.equal(await queue.status("owner-a","123e4567-e89b-42d3-a456-426614174000"),null);
 assert.match(sql,/WHERE id=\$1 AND \(\$2::text IS NULL OR owner_id=\$2\)/);
 assert.deepEqual(params,["123e4567-e89b-42d3-a456-426614174000","owner-a"]);
});
test("receipt lookup does not return a mismatched owner even if store violates filter",async()=>{
 const store={insertIfAbsent:async()=>{},get:async()=>({id:"t",ownerId:"other",status:"succeeded",resultRef:"secret"}),
  claim:async()=>null,finish:async()=>true};
 assert.equal(await new SuperbrainQueue(store).status("owner-a","t"),null);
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
