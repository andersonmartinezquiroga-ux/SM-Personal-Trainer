import test from "node:test";
import assert from "node:assert/strict";
import {postgresSuperbrainStore} from "./postgres-store.mjs";
test("requires existing DB client",()=>assert.throws(()=>postgresSuperbrainStore(null),/DB_CLIENT_REQUIRED/));
test("insert binds parameters, never interpolates intent",async()=>{
 const calls=[];
 const db={async query(sql,params){calls.push({sql,params});return {rows:[{id:"id1",ownerId:"u1",idempotencyHash:"hash",status:"queued",specialist:"radar"}]};}};
 const store=postgresSuperbrainStore(db);
 await store.insertIfAbsent({id:"id1",ownerId:"u1",idempotencyHash:"hash",
 intent:"'; DROP TABLE users; --",specialist:"radar",approvalRequired:false,
 status:"queued",attemptCount:0,maxAttempts:3,createdAt:"2026-12-18T00:00:00Z"});
 assert.equal(calls[0].params[3],"'; DROP TABLE users; --");
 assert.equal(calls[0].sql.includes("DROP TABLE"),false);
});
test("claim atomically excludes tasks awaiting approval",async()=>{
 let sql;
 const db={async query(q){sql=q;return {rows:[]};}};
 assert.equal(await postgresSuperbrainStore(db).claim("worker-1"),null);
 assert.match(sql,/approval_required=false/);
 assert.match(sql,/FOR UPDATE SKIP LOCKED/);
 assert.match(sql,/WHERE status='queued'/);
 assert.doesNotMatch(sql,/OR \(status='running'/);
});
test("finish requires active lease ownership",async()=>{
 let sql,params;
 const db={async query(q,p){sql=q;params=p;return {rowCount:0};}};
 assert.equal(await postgresSuperbrainStore(db).finish("w1","task1",{status:"succeeded",resultRef:"receipt"},1),false);
 assert.match(sql,/lease_owner=\$2/);
 assert.match(sql,/attempt_count=\$6/);
 assert.match(sql,/lease_until>now\(\)/);
 assert.deepEqual(params,["task1","w1","succeeded","receipt",null,1]);
});

test("all expired leases require review rather than automatic replay",async()=>{
 let sql;
 const db={async query(q){sql=q;return {rowCount:2};}};
 const n=await postgresSuperbrainStore(db).reapExhausted();
 assert.equal(n,2);
 assert.match(sql,/LEASE_EXPIRED_REVIEW/);
 assert.match(sql,/lease_until < now\(\)/);
 assert.doesNotMatch(sql,/attempt_count >= max_attempts/);
});

test("invalid finish status is rejected before database access",async()=>{
 const db={async query(){throw Error("DATABASE_MUST_NOT_BE_CALLED");}};
 const store=postgresSuperbrainStore(db);
 await assert.rejects(()=>store.finish("worker","task",{status:"queued"},1),/INVALID_OUTCOME/);
});

test("approval requires matching owner and queued pending state",async()=>{
 let sql,params;
 const store=postgresSuperbrainStore({async query(q,p){sql=q;params=p;return {rows:[{id:"task-1",ownerId:"synthetic-owner",status:"queued",approvalRequired:false}]};}});
 const result=await store.approve("task-1","synthetic-owner");
 assert.equal(result.approvalRequired,false);
 assert.match(sql,/owner_id=\$2/);
 assert.match(sql,/status IN \('queued','needs_approval'\)/);
 assert.match(sql,/SET approval_required=false,status='queued'/);
 assert.match(sql,/approval_required=true/);
 assert.deepEqual(params,["task-1","synthetic-owner"]);
});
test("approval rejects missing identity before database access",async()=>{
 const store=postgresSuperbrainStore({async query(){throw Error("MUST_NOT_QUERY");}});
 await assert.rejects(()=>store.approve("task-1",""),/APPROVAL_IDENTITY_REQUIRED/);
});

test("approval supports existing needs_approval rows without touching other owners",async()=>{
 let sql,params;
 const store=postgresSuperbrainStore({async query(q,p){sql=q;params=p;return {rows:[{id:"task-2",ownerId:"synthetic-owner",status:"queued",approvalRequired:false}]};}});
 const result=await store.approve("task-2","synthetic-owner");
 assert.equal(result.status,"queued");
 assert.equal(result.approvalRequired,false);
 assert.match(sql,/status IN \('queued','needs_approval'\)/);
 assert.match(sql,/owner_id=\$2/);
 assert.deepEqual(params,["task-2","synthetic-owner"]);
});
