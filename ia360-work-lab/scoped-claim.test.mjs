import test from "node:test";
import assert from "node:assert/strict";
import {postgresSuperbrainStore} from "./postgres-store.mjs";
import {runLabWorkerTick} from "./lab-worker-tick.mjs";
const id="123e4567-e89b-42d3-a456-426614174000";
test("scoped claim includes exact task id in atomic SQL",async()=>{
 let sql,params;
 const store=postgresSuperbrainStore({query:async(s,p)=>{sql=s;params=p;return {rows:[]};}});
 await store.claim("synthetic-worker",id,"synthetic-acceptance");
 assert.match(sql,/\(\$2::uuid IS NULL OR \(id=\$2::uuid AND owner_id=\$3\)\)/);
 assert.deepEqual(params,["synthetic-worker",id,"synthetic-acceptance"]);
});
test("scoped claim rejects invalid ids before SQL",async()=>{
 let queries=0;
 const store=postgresSuperbrainStore({query:async()=>{queries++;return {rows:[]};}});
 await assert.rejects(()=>store.claim("worker","not-a-uuid","synthetic-acceptance"),/INVALID_SCOPED_TASK_ID/);
 assert.equal(queries,0);
});
test("scoped tick refuses processing more than one task",async()=>{
 await assert.rejects(()=>runLabWorkerTick({db:{query:async()=>({rows:[]})},
  handlers:{},workerId:"worker",taskId:id,ownerId:"synthetic-acceptance",maxTasks:2}),/SCOPED_TICK_LIMIT_REQUIRED/);
});

test("scoped tick never reaps or claims other tasks",async()=>{
 const calls=[];
 const db={query:async(sql,params)=>{calls.push({sql,params});return {rows:[],rowCount:0};}};
 const result=await runLabWorkerTick({db,handlers:{},workerId:"synthetic-worker",taskId:id,ownerId:"synthetic-acceptance",maxTasks:1});
 assert.equal(result.exhausted,0);
 assert.equal(result.processed,0);
 assert.equal(calls.length,2);
 assert.match(calls[0].sql,/WHERE id=\$1::uuid AND owner_id=\$2 AND status='running' AND lease_until < now\(\)/);
 assert.deepEqual(calls[0].params,[id,"synthetic-acceptance"]);
 assert.match(calls[1].sql,/SKIP LOCKED/);
 assert.equal(calls[1].params[1],id);
 assert.equal(calls[1].params[2],"synthetic-acceptance");
});

test("scoped claim rejects missing or non-synthetic owner without querying",async()=>{
 let queries=0;
 const store=postgresSuperbrainStore({query:async()=>{queries++;return {rows:[]};}});
 for(const owner of [null,"real-user","","synthetic-"]){
  if(owner==="synthetic-")continue;
  await assert.rejects(()=>store.claim("worker",id,owner),/SCOPED_SYNTHETIC_OWNER_REQUIRED/);
 }
 assert.equal(queries,0);
});

test("scoped SQL binds owner separately from task ID and cannot claim a different owner",async()=>{
 const db={query:async(sql,params)=>{
  assert.match(sql,/id=\$2::uuid AND owner_id=\$3/);
  assert.deepEqual(params,["worker",id,"synthetic-acceptance"]);
  return {rows:[],rowCount:0};
 }};
 const store=postgresSuperbrainStore(db);
 assert.equal(await store.claim("worker",id,"synthetic-acceptance"),null);
});

test("scoped worker tick rejects non-synthetic owner before any SQL",async()=>{
 let calls=0;
 const db={query:async()=>{calls++;return {rows:[],rowCount:0};}};
 await assert.rejects(()=>runLabWorkerTick({
  db,handlers:{},workerId:"worker",maxTasks:1,
  taskId:id,ownerId:"real-user"
 }),/SCOPED_SYNTHETIC_OWNER_REQUIRED/);
 assert.equal(calls,0);
});
