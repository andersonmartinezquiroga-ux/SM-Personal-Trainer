import test from "node:test";
import assert from "node:assert/strict";
import {createLeaseHeartbeat} from "./lease-heartbeat.mjs";
test("requires authorized database client",()=>assert.throws(()=>createLeaseHeartbeat(),/DB_CLIENT_REQUIRED/));
test("renews only an owned active lease",async()=>{
 let query;
 const heartbeat=createLeaseHeartbeat({query:async(sql,params)=>{query={sql,params};return {rowCount:1};}});
 assert.equal(await heartbeat({workerId:"lab-worker",taskId:"synthetic-id",attemptCount:1}),true);
 assert.match(query.sql,/lease_owner=\$2/);
 assert.match(query.sql,/lease_until>now\(\)/);
 assert.match(query.sql,/attempt_count=\$3/);
 assert.deepEqual(query.params,["synthetic-id","lab-worker",1]);
});
test("expired or reassigned lease cannot be renewed",async()=>{
 const heartbeat=createLeaseHeartbeat({query:async()=>({rowCount:0})});
 assert.equal(await heartbeat({workerId:"old-worker",taskId:"synthetic-id",attemptCount:1}),false);
});
test("rejects missing worker identity before query",async()=>{
 const heartbeat=createLeaseHeartbeat({query:async()=>{throw Error("SHOULD_NOT_QUERY");}});
 await assert.rejects(()=>heartbeat({workerId:"",taskId:"synthetic-id"}),/LEASE_IDENTITY_REQUIRED/);
});

test("stale attempt is fenced even when worker id matches",async()=>{
 let sqlSeen,paramsSeen;
 const heartbeat=createLeaseHeartbeat({query:async(sql,params)=>{
  sqlSeen=sql;paramsSeen=params;
  return {rowCount:0};
 }});
 assert.equal(await heartbeat({workerId:"reused-worker",taskId:"synthetic-id",attemptCount:1}),false);
 assert.match(sqlSeen,/attempt_count=\$3/);
 assert.deepEqual(paramsSeen,["synthetic-id","reused-worker",1]);
});
test("rejects missing fencing attempt before database query",async()=>{
 const heartbeat=createLeaseHeartbeat({query:async()=>{throw Error("SHOULD_NOT_QUERY");}});
 await assert.rejects(()=>heartbeat({workerId:"w",taskId:"synthetic-id"}),/LEASE_IDENTITY_REQUIRED/);
});
