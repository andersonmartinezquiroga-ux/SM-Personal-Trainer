import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import {once} from "node:events";
import {createIA360ConvergedMount} from "./ia360-converged-mount.mjs";
import {createIA360Client} from "./superbrain-browser-client.mjs";
import {postgresSuperbrainStore} from "./postgres-store.mjs";
import {createSuperbrainHandlers} from "./superbrain-handler-adapter.mjs";
import {runOneSuperbrainTask} from "./worker-bridge.mjs";
const ids=["123e4567-e89b-42d3-a456-426614174000","123e4567-e89b-42d3-a456-426614174001"];
const owner="synthetic-owner-a", foreign="synthetic-owner-b";
function fixtureTransactionDriver(){
 const records=new Map();
 const row=t=>({id:t.id,ownerId:t.ownerId,idempotencyHash:t.idempotencyHash,status:t.status,specialist:t.specialist,approvalRequired:t.approvalRequired,resultRef:t.resultRef??null,intent:t.intent,attemptCount:t.attemptCount});
 return {records,async query(sql,p){
  if(sql.startsWith("INSERT INTO")) {
   assert.match(sql,/ON CONFLICT \(owner_id,idempotency_hash\) DO NOTHING/);
   assert.equal(p.length,7);
   const [id,ownerId,idempotencyHash,intent,specialist,approvalRequired,status]=p;
   const attemptCount=0;
   const prior=[...records.values()].find(t=>t.ownerId===ownerId&&t.idempotencyHash===idempotencyHash);
   if(prior)return {rows:[]};
   const t={id,ownerId,idempotencyHash,intent,specialist,approvalRequired,status,attemptCount};records.set(id,t);return {rows:[row(t)]};
  }
  if(sql.includes("WHERE owner_id=$1 AND idempotency_hash=$2")){
   const t=[...records.values()].find(t=>t.ownerId===p[0]&&t.idempotencyHash===p[1]);return {rows:t?[row(t)]:[]};
  }
  if(sql.includes("SET approval_required=false")){
   const t=records.get(p[0]);if(!t||t.ownerId!==p[1]||!t.approvalRequired)return {rows:[]};t.approvalRequired=false;return {rows:[row(t)]};
  }
  if(sql.startsWith("SELECT id,owner_id")){
   const t=records.get(p[0]);return {rows:t&&t.ownerId===p[1]?[row(t)]:[]};
  }
  if(sql.startsWith("WITH candidate")){
   const t=records.get(p[1]);if(!t||t.ownerId!==p[2]||t.approvalRequired||t.status!=="queued")return {rows:[]};
   t.status="running";t.worker=p[0];t.attemptCount++;return {rows:[row(t)]};
  }
  if(sql.includes("SET status=$3")){
   const t=records.get(p[0]);if(!t||t.status!=="running"||t.worker!==p[1]||t.attemptCount!==p[5])return {rowCount:0};
   t.status=p[2];t.resultRef=p[3];return {rowCount:1};
  }
  throw Error("unexpected query");
 }};
}
test("one HTTP mount + one browser contract: Kairós, Súpercerebro and Radar with same owner",async()=>{
 const db=fixtureTransactionDriver(), receipts=new Map(), radarCalls=[], executed=[];
 const mount=createIA360ConvergedMount({db,
  approveTask:postgresSuperbrainStore(db).approve,
  verifySession:async req=>[owner,foreign].includes(req.headers["x-test-identity"])?{ownerId:req.headers["x-test-identity"]}:null,
  authenticate:async session=>session,
  readForOwner:async({ownerId,limit,offset,status})=>{radarCalls.push({ownerId,limit,offset,status});return {records:[{id:ownerId+"-radar",status}],total:1,source:"synthetic"};}
 });
 const server=http.createServer(async(req,res)=>{if(!await mount(req,res)){res.writeHead(404);res.end();}});
 server.listen(0,"127.0.0.1");await once(server,"listening");
 const base="http://127.0.0.1:"+server.address().port;
 const clientFor=identity=>createIA360Client({fetchImpl:(path,opts)=>fetch(base+path,{...opts,headers:{...opts.headers,"x-test-identity":identity}})});
 const client=clientFor(owner), other=clientFor(foreign), denied=clientFor("expired");
 const queue=postgresSuperbrainStore(db);
 const handlers={...createSuperbrainHandlers({
  executeSuperbrain:async({taskId,intent})=>{executed.push(taskId);return "synthetic:"+intent},
  saveReceipt:async({taskId,ownerId,result})=>{const ref="fixture-"+taskId;receipts.set(ref,{ownerId,result});return ref;}
 }),kairos:async({id,ownerId,intent})=>{executed.push(id);const ref="fixture-"+id;receipts.set(ref,{ownerId,result:"synthetic:"+intent});return {resultRef:ref};}};
 try{
  for(const [idx,specialist] of ["kairos","superbrain"].entries()){
   const id=ids[idx],task={id,specialist,intent:"synthetic diagnostic "+idx,idempotencyHash:String(idx).repeat(64)};
   const [a,b]=await Promise.all([client.submit(task),client.submit(task)]);
   assert.equal(a.id,b.id);assert.equal(db.records.size,idx+1);
   await assert.rejects(client.submit({...task,intent:"different"}),e=>e.status===409);
   await assert.rejects(other.approve(id),e=>e.status===404);
   await assert.rejects(other.receipt(id),e=>e.status===404);
   assert.equal((await runOneSuperbrainTask(queue,handlers,"fixture",{taskId:id,ownerId:owner})).processed,false);
   await client.approve(id);
   const result=await runOneSuperbrainTask(queue,handlers,"fixture",{taskId:id,ownerId:owner});
   assert.equal(result.status,"succeeded");
   const reopened=clientFor(owner);assert.equal((await reopened.receipt(id)).resultRef,result.resultRef);
   assert.ok(receipts.get(result.resultRef));
   assert.equal((await runOneSuperbrainTask(queue,handlers,"fixture",{taskId:id,ownerId:owner})).processed,false);
  }
  await assert.rejects(denied.receipt(ids[0]),e=>e.status===401);
  await assert.rejects(denied.radar(),e=>e.status===401);
  assert.equal(radarCalls.length,0);
  assert.equal((await client.radar({limit:10,offset:0,status:"pending"})).records[0].id,owner+"-radar");
  assert.equal((await other.radar()).records[0].id,foreign+"-radar");
  assert.deepEqual(radarCalls.map(x=>x.ownerId),[owner,foreign]);
  assert.deepEqual(executed,ids);
 }finally{server.close();await once(server,"close");}
});
test("browser fails closed on wrong receipt or false success, no auto retry",async()=>{
 let calls=0;
 const client=createIA360Client({fetchImpl:async()=>{calls++;return new Response(JSON.stringify({ok:true,task:{id:ids[1]}}),{status:200})}});
 await assert.rejects(client.receipt(ids[0]),e=>e.status===503);assert.equal(calls,1);
 const bad=createIA360Client({fetchImpl:async()=>new Response("{}",{status:200})});
 await assert.rejects(bad.radar(),e=>e.status===503);
});
