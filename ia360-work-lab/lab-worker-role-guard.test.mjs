import test from "node:test";
import assert from "node:assert/strict";
import {verifyLabWorkerPrivileges,workerPrivilegeQuery} from "./lab-worker-role-guard.mjs";
import {startSuperbrainLabHost} from "./lab-host.mjs";
const env={IA360_SUPERBRAIN_LAB_DATABASE_URL:"postgresql://ia360_superbrain_worker_lab_2112:fake@example.invalid/neondb",
 IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true",
 IA360_SUPERBRAIN_LAB_TASK_ID:"123e4567-e89b-42d3-a456-426614174000",
 IA360_SUPERBRAIN_LAB_OWNER_ID:"synthetic-owner"};
const ok={role:"ia360_superbrain_worker_lab_2112",login_role:"ia360_superbrain_worker_lab_2112",database_name:"neondb",branch_id:"br-long-poetry-aw1aojd0",
 target_matches:true,allowed_select:true,unrestricted_select:false,extra_select:false,allowed_update:true,unrestricted_update:false,
 extra_update:false,can_insert:false,can_delete:false,can_truncate:false,
 can_trigger:false,elevated:false,owner_member:false};
test("privilege verification accepts exactly scoped update contract and only reads metadata",async()=>{
 const db={query:async(sql,params)=>{
  assert.equal(sql,workerPrivilegeQuery);
  assert.match(sql,/^SELECT /);
  assert.deepEqual(params,["public.ia360_superbrain_tasks_lab",
   ["status","lease_owner","lease_until","attempt_count","updated_at","result_ref","error_code"],
   ["id","owner_id","intent","specialist","status","approval_required","attempt_count","max_attempts","created_at","lease_owner","lease_until"]]);
  assert.match(sql,/NOT attname=ANY/);
  return {rows:[ok]};
 }};
 assert.equal(await verifyLabWorkerPrivileges(db,{env}),true);
});
test("worker refuses planner, broad update, unsafe grants and changed identity",async()=>{
 for(const mismatch of [{allowed_update:false},{unrestricted_update:true},{extra_update:true},
  {can_insert:true},{can_delete:true},{can_truncate:true},{can_trigger:true},{elevated:true},
  {owner_member:true},{login_role:"another"},{role:"another"},{database_name:"other"},
  {branch_id:"other-branch"},{branch_id:null},{target_matches:false},{allowed_select:false},{unrestricted_select:true},{extra_select:true},{allowed_update:null}]){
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

test("existing Radar and planner connection strings are rejected without querying",async()=>{
 let calls=0;
 const db={query:async()=>{calls++;return {rows:[ok]}}};
 for(const role of ["ia360_radar_worker_lab_1812","ia360_lab_planner_writer","neondb_owner"]){
  assert.equal(await verifyLabWorkerPrivileges(db,{env:{...env,
   IA360_SUPERBRAIN_LAB_DATABASE_URL:`postgresql://${role}:fake@example.invalid/neondb`}}),false);
 }
 assert.equal(calls,0);
});

test("staged permission manifest grants only the columns the runtime checks",async()=>{
 const {readFile}=await import("node:fs/promises");
 const staged=await readFile(new URL("./staged-worker-role.sql",import.meta.url),"utf8");
 const ddl=staged.split("\n").filter(line=>!line.startsWith("--")).join("\n");
 assert.match(ddl,/current_setting\('neon.branch_id', true\) IS DISTINCT FROM 'br-long-poetry-aw1aojd0'/);
 assert.match(ddl,/CREATE ROLE ia360_superbrain_worker_lab_2112 NOLOGIN /);
 const update=ddl.match(/GRANT UPDATE \(([^)]+)\)/)[1].split(",");
 const select=ddl.match(/GRANT SELECT \(([^)]+)\)/)[1].split(",");
 let inspected=false;
 const db={query:async(sql,params)=>{
  assert.deepEqual(params.slice(1),[update,select]);inspected=true;return {rows:[ok]};
 }};
 assert.equal(await verifyLabWorkerPrivileges(db,{env}),true);
 assert.equal(inspected,true);
 assert.doesNotMatch(ddl,/GRANT ALL|UPDATE ON|REVOKE |ALTER TABLE|PASSWORD|GRANT INSERT|GRANT DELETE|GRANT TRUNCATE/);
});
