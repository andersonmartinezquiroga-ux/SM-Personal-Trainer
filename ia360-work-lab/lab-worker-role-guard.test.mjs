import test from "node:test";
import assert from "node:assert/strict";
import {verifyLabWorkerPrivileges,workerPrivilegeQuery} from "./lab-worker-role-guard.mjs";
import {startSuperbrainLabHost} from "./lab-host.mjs";
const env={IA360_SUPERBRAIN_LAB_DATABASE_URL:"postgresql://synthetic_worker:fake@example.invalid/neondb",
 IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true",
 IA360_SUPERBRAIN_LAB_TASK_ID:"123e4567-e89b-42d3-a456-426614174000",
 IA360_SUPERBRAIN_LAB_OWNER_ID:"synthetic-owner"};
const ok={role:"synthetic_worker",login_role:"synthetic_worker",database_name:"neondb",
 target_matches:true,readable:true,allowed_update:true,unrestricted_update:false,
 extra_update:false,can_insert:false,can_delete:false,can_truncate:false,
 can_trigger:false,elevated:false,owner_member:false};
test("privilege verification accepts exactly scoped update contract and only reads metadata",async()=>{
 const db={query:async(sql,params)=>{
  assert.equal(sql,workerPrivilegeQuery);
  assert.match(sql,/^SELECT /);
  assert.deepEqual(params,["public.ia360_superbrain_tasks_lab",
   ["status","lease_owner","lease_until","attempt_count","updated_at","result_ref","error_code"]]);
  assert.match(sql,/NOT attname=ANY/);
  return {rows:[ok]};
 }};
 assert.equal(await verifyLabWorkerPrivileges(db,{env}),true);
});
test("worker refuses planner, broad update, unsafe grants and changed identity",async()=>{
 for(const mismatch of [{allowed_update:false},{unrestricted_update:true},{extra_update:true},
  {can_insert:true},{can_delete:true},{can_truncate:true},{can_trigger:true},{elevated:true},
  {owner_member:true},{login_role:"another"},{role:"another"},{database_name:"other"},
  {target_matches:false},{readable:false},{allowed_update:null}]){
  assert.equal(await verifyLabWorkerPrivileges({query:async()=>({rows:[{...ok,...mismatch}]})},{env}),false);
 }
});
test("worker host fails closed and closes connection without starting scheduler",async()=>{
 for(const outcome of [async()=>false,async()=>{throw Error("sensitive data");}]){
  let started=0,closed=0;
  await assert.rejects(()=>startSuperbrainLabHost({env,handlers:{kairos:async()=>{}},
   connect:async()=>({end:async()=>{closed++;}}),diagnostic:async()=>({ready:true}),
   verifyWorker:outcome,schedulerFactory:()=>{started++;}}),/LAB_WORKER_PRIVILEGES_UNVERIFIED/);
  assert.equal(started,0);
  assert.equal(closed,1);
 }
});
