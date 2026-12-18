import test from "node:test";
import assert from "node:assert/strict";
import {SuperbrainQueue} from "./superbrain-queue.mjs";
import {postgresSuperbrainStore} from "./postgres-store.mjs";
const id="123e4567-e89b-42d3-a456-426614174000";
test("a different owner cannot read a task status or receipt",async()=>{
 const db={query:async(sql)=>{
  assert.match(sql,/WHERE id=\$1/);
  return {rows:[{id,ownerId:"synthetic-owner-a",status:"succeeded",
   resultRef:"synthetic-secret-receipt",errorCode:null}]};
 }};
 const queue=new SuperbrainQueue(postgresSuperbrainStore(db));
 assert.equal(await queue.status("synthetic-owner-b",id),null);
 assert.deepEqual(await queue.status("synthetic-owner-a",id),{
  id,status:"succeeded",resultRef:"synthetic-secret-receipt",errorCode:null
 });
});
test("synthetic worker cannot claim another owner's scoped task",async()=>{
 let queryCount=0;
 const db={query:async(sql,params)=>{
  queryCount++;
  assert.match(sql,/id=\$2::uuid AND owner_id=\$3/);
  assert.deepEqual(params,["synthetic-worker",id,"synthetic-owner-b"]);
  return {rows:[],rowCount:0};
 }};
 const store=postgresSuperbrainStore(db);
 assert.equal(await store.claim("synthetic-worker",id,"synthetic-owner-b"),null);
 assert.equal(queryCount,1);
});
