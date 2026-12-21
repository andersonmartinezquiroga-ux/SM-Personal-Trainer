import test from "node:test";
import assert from "node:assert/strict";
import {CLOUD_SCHEDULE,runCloudScheduledTick} from "./cloud-scheduled-tick.mjs";
const taskId="123e4567-e89b-42d3-a456-426614174000";
const env={VERCEL_ENV:"preview",IA360_SUPERBRAIN_LAB_ENABLED:"true",IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"true",IA360_SUPERBRAIN_LAB_TASK_ID:taskId,IA360_SUPERBRAIN_LAB_OWNER_ID:"synthetic-cloud-test"};
const metadata={name:CLOUD_SCHEDULE.name,executionId:"test-run"};
function fixture(){
 let closed=0,claims=0,connected=0;const db={query:async()=>({rows:[]}),end:async()=>closed++};
 const options={env,metadata,handlers:{kairos:async()=>({resultRef:"test-only"})},connect:async()=>{connected++;return db},inspect:async()=>({ready:true}),tick:async o=>{assert.equal(o.db,db);assert.equal(o.maxTasks,1);assert.equal(o.taskId,taskId);assert.equal(o.ownerId,"synthetic-cloud-test");claims++;return {processed:1,exhausted:0}}};
 return {options,counts:()=>({closed,claims,connected})}
}
test("15 minute Hobby config; single work unit",()=>{assert.equal(CLOUD_SCHEDULE.cron,"*/15 * * * *");assert.equal(CLOUD_SCHEDULE.maxTasks,1);assert.equal(96*31,2976)});
test("reject non-preview, unapproved, foreign owner, missing metadata and handlers before connecting",async()=>{
 for(const options of [{env:{...env,VERCEL_ENV:"production"}},{env:{...env,IA360_SUPERBRAIN_LAB_WORKER_APPROVED:"false"}},{env:{...env,IA360_SUPERBRAIN_LAB_OWNER_ID:"real-user"}},{metadata:{name:"other",executionId:"id"}},{handlers:{}}]){
  const f=fixture();await assert.rejects(()=>runCloudScheduledTick({...f.options,...options}));assert.equal(f.counts().connected,0);
 }
});
test("a scheduled run delegates once to existing tick and closes DB",async()=>{const f=fixture();const r=await runCloudScheduledTick(f.options);assert.deepEqual(r,{processed:1,exhausted:0,scheduled:true});assert.deepEqual(f.counts(),{closed:1,claims:1,connected:1})});
test("failed preflight or handler failure releases connection",async()=>{for(const extra of [{inspect:async()=>({ready:false})},{tick:async()=>{throw Error("tick error")}}]){const f=fixture();await assert.rejects(()=>runCloudScheduledTick({...f.options,...extra}));assert.equal(f.counts().closed,1)}});
