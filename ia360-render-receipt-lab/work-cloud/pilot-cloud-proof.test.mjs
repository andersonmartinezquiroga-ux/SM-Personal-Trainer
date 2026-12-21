import test from "node:test";
import assert from "node:assert/strict";
import {runPilotCloudProof,proofOwner,proofIntent,proofReceipt} from "./pilot-cloud-proof.mjs";
import {jointOwner,jointIntent,decodeJointReceipt} from "./joint-engine-proof.mjs";
const id="123e4567-e89b-42d3-a456-426614174000";
const env={IA360_SUPERBRAIN_LAB_PROOF_ENABLED:"1",IA360_SUPERBRAIN_LAB_TASK_ID:id,
 IA360_SUPERBRAIN_LAB_OWNER_ID:proofOwner,IA360_SUPERBRAIN_LAB_ENABLED:"true",
 IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true",IA360_SUPERBRAIN_LAB_PROOF_EXPIRES_MS:"2000"};
function fixture(initial={},joint=false){
 const owner=joint?jointOwner:proofOwner,intent=joint?jointIntent:proofIntent;
 const scopedEnv=joint?{...env,IA360_SUPERBRAIN_LAB_PROOF_KIND:"joint-engine",IA360_SUPERBRAIN_LAB_OWNER_ID:owner}:env;
 let row={id,owner_id:owner,intent:intent,specialist:"superbrain",status:"queued",approval_required:false,...initial};
 let opened=0,closed=0,claimCount=0;
 const db={query:async(sql,p)=>{
  if(sql.includes("SELECT id,owner_id,intent,specialist,status,approval_required")){
   assert.deepEqual(p,[id,owner]);return {rows:[row]};
  }
  if(sql.includes("LEASE_EXPIRED_REVIEW")){
   assert.deepEqual(p,[id,owner]);return {rows:[],rowCount:0};
  }
  if(sql.includes("SKIP LOCKED")){
   assert.deepEqual(p.slice(1),[id,owner]);
   if(row.status!=="queued")return {rows:[],rowCount:0};
   row.status="running";claimCount++;
   return {rows:[{id,ownerId:owner,intent:intent,specialist:"superbrain",attemptCount:1}],rowCount:1};
  }
  if(sql.includes("SET lease_until=now()"))return {rows:[{id}],rowCount:1};
  if(sql.includes("SET status=$3")){
   assert.equal(p[0],id);assert.equal(p[2],"succeeded");if(joint)assert.equal(decodeJointReceipt(p[3],id,owner).schema,"sjm-joint-engine-v1");else assert.equal(p[3],proofReceipt(id));
   row.status=p[2];row.receipt=p[3];return {rows:[{id}],rowCount:1};
  }
  throw Error("unexpected_sql");
 },end:async()=>{closed++;}};
 const run=options=>runPilotCloudProof({env:scopedEnv,clock:()=>1000,
  connect:async()=>{opened++;return db;},verifyWorker:async()=>true,...options});
 return {run,get row(){return row},get opened(){return opened},get closed(){return closed},get claims(){return claimCount}};
}
test("real queue modules save the synthetic receipt once and do not claim after restart",async()=>{
 const f=fixture();
 assert.deepEqual(await f.run(),{state:"receipt_persisted"});
 assert.deepEqual(await f.run(),{state:"already_complete"});
 assert.equal(f.claims,1);assert.equal(f.closed,2);assert.equal(f.row.receipt,proofReceipt(id));
});
test("no connection before authorization, and no claim if scope, deadline or privilege is wrong",async()=>{
 const f=fixture();
 assert.deepEqual(await f.run({env:{...env,IA360_SUPERBRAIN_LAB_PROOF_ENABLED:"0"}}),{state:"disabled"});
 assert.deepEqual(await f.run({clock:()=>2000}),{state:"authorization_expired"});
 assert.deepEqual(await f.run({env:{...env,IA360_SUPERBRAIN_LAB_OWNER_ID:"other"}}),{state:"scope_denied"});
 assert.equal(f.opened,0);
 assert.deepEqual(await f.run({verifyWorker:async()=>false}),{state:"privileges_denied"});
 assert.equal(f.claims,0);assert.equal(f.closed,1);
});
test("does not claim a mismatched or awaiting approval task",async()=>{
 for(const initial of [{intent:"real order"},{owner_id:"synthetic-other"},{specialist:"kairos"},{approval_required:true}]){
  const f=fixture(initial);
  assert.ok(["scope_denied","approval_required"].includes((await f.run()).state));
  assert.equal(f.claims,0);assert.equal(f.closed,1);
 }
});

test("joint profile uses the same queue and saves the complete report once",async()=>{
 const f=fixture({},true);
 assert.deepEqual(await f.run(),{state:"receipt_persisted"});
 assert.deepEqual(await f.run(),{state:"already_complete"});
 assert.equal(f.claims,1);
 const r=decodeJointReceipt(f.row.receipt,id,jointOwner);
 assert.deepEqual(r.kairos.closed,["csv-analysis","receipt-check"]);
 assert.equal(r.superbrain.report.rows,4);
});
