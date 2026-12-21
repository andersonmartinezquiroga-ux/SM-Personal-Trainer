import {test} from 'node:test';import assert from 'node:assert/strict';
import {connectVerifiedIA360Planner} from './ia360-restricted-planner-host.mjs';
const env={IA360_LAB_DATABASE_URL:'postgresql://ia360_lab_planner_writer:synthetic@fixture.neon.tech/neondb?sslmode=require',IA360_LAB_BRANCH:'lab-kairos-admission-1612'};
const good={role:'ia360_lab_planner_writer',login_role:'ia360_lab_planner_writer',database_name:'neondb',readable:true,allowed_insert:true,can_update:false,can_delete:false,can_truncate:false,unrestricted_insert:false,extra_insert:false};
test('separate restricted role and existing pinned connector only; never accepts broader or substituted connection',async()=>{
 let closed=0,queries=0,row=good;
 const db={query:async(sql,params)=>{queries++;assert.match(sql,/^SELECT/);assert.equal(params[1].length,7);return{rows:[row]}},end:async()=>{closed++}};
 const connect=async({env:e})=>{assert.equal(e.IA360_SUPERBRAIN_LAB_DATABASE_URL,env.IA360_LAB_DATABASE_URL);return db};
 const host=await connectVerifiedIA360Planner({env,connect});
 assert.equal(await host.verifyPlannerTarget({}),false);assert.equal(queries,1);
 row={...good,can_update:true};assert.equal(await host.verifyPlannerTarget(db),false);
 await assert.rejects(connectVerifiedIA360Planner({env,connect}),/PLANNER_PRIVILEGES_MISMATCH/);assert.equal(closed,1);
 await assert.rejects(connectVerifiedIA360Planner({env:{...env,IA360_LAB_DATABASE_URL:'postgresql://reader:synthetic@fixture.neon.tech/neondb'},connect}),/PLANNER_ROLE_OR_DATABASE_MISMATCH/);
});

test('rejects impersonation by SET ROLE, column-level UPDATE, TRUNCATE, and unexpected INSERT columns',async()=>{
 let row=good,closed=0;
 const db={query:async(sql,params)=>{
  assert.match(sql,/session_user AS login_role/);
  assert.match(sql,/has_any_column_privilege\(current_user,\$1,'UPDATE'\)/);
  assert.match(sql,/has_table_privilege\(current_user,\$1,'TRUNCATE'\)/);
  assert.match(sql,/FROM pg_attribute/);
  assert.match(sql,/NOT attname=ANY\(\$2::text\[\]\)/);
  assert.deepEqual(params[1],['id','owner_id','idempotency_hash','intent','specialist','approval_required','status']);
  return{rows:[row]};
 },end:async()=>{closed++}};
 const connect=async()=>db;
 const host=await connectVerifiedIA360Planner({env,connect});
 for(const invalid of [
  {...good,login_role:'administrative_fixture'},
  {...good,login_role:undefined},
  {...good,can_update:true},
  {...good,can_truncate:true},
  {...good,extra_insert:true}
 ]){
  row=invalid;
  assert.equal(await host.verifyPlannerTarget(db),false);
  await assert.rejects(connectVerifiedIA360Planner({env,connect}),/PLANNER_PRIVILEGES_MISMATCH/);
 }
 assert.equal(closed,5);
 row=good;
 assert.equal(await host.verifyPlannerTarget(db),true);
});
