import assert from 'node:assert/strict';
import {createCloudControls,SLOTS} from './cloud_controls.mjs';
const now=()=>Date.parse('2026-12-14T04:00:00Z');
const owner={fecha:'2026-12-14T04:00:00Z',radares:[]};
const make=({deny=false,paused=false,dispatch='dispatched',old='stale',delay=false}={})=>{
 const calls=[];let release;let serial=0;
 const rpc=async(name,args)=>{
  calls.push({name,args});
  if(name==='sjm_c360_mobile_read_v1'){
    if(delay)await new Promise(r=>{release=r});
    return deny?{error:{code:'28000'}}:{data:owner};
  }
  if(name==='sjm_kairos_owner_siga_v1')return {data:{ok:true,status:paused?'paused':'signal_requested',dispatch_result:{status:dispatch},new_submission_verified:false,specialized_execution_verified:false}};
  if(args.p_action==='status')return {data:{id:1,orderId:1,paused,state:old==='working'?'working':'sources_checked',completedAt:old==='fresh'?'2026-12-14T03:59:00Z':'2026-12-12T10:00:00Z'}};
  if(args.p_action==='buscar')return {data:{id:2,state:'queued',paused:false}};
  throw new Error('Unexpected RPC');
 };
 return {calls,release:()=>release(),c:createCloudControls({rpc,now,makeId:()=>String(++serial),brain:async()=>({state:'configured_cost_unverified',inference_verified:false})})};
};
const cases=[];
async function check(label,fn){await fn();cases.push(label);}
await check('owner denial',async()=>{const t=make({deny:true});await assert.rejects(t.c.perform('all'));assert.equal(t.calls.length,1);});
await check('control route',async()=>{const t=make();const r=await t.c.perform('control');assert.equal(r.state,'signal_requested');assert.equal(r.agent_execution_verified,false);assert.deepEqual(t.calls.map(x=>x.name),['sjm_c360_mobile_read_v1','sjm_kairos_owner_siga_v1']);});
await check('all slots once',async()=>{const t=make();const r=await t.c.perform('radar');assert.equal(r.results.length,24);assert.equal(r.results.filter(x=>x.accepted).length,24);const sent=t.calls.filter(x=>x.args.p_action==='buscar');assert.equal(new Set(sent.map(x=>x.args.p_request)).size,24);assert.equal(new Set(SLOTS).size,23);});
await check('cooldown',async()=>{const t=make({old:'fresh'});const r=await t.c.perform('radar');assert.equal(r.results.filter(x=>x.reused).length,24);assert.equal(t.calls.filter(x=>x.args.p_action==='buscar').length,0);});
await check('in flight',async()=>{const t=make({old:'working'});await t.c.perform('radar');assert.equal(t.calls.filter(x=>x.args.p_action==='buscar').length,0);});
await check('pause',async()=>{const t=make({paused:true});await t.c.perform('radar');assert.equal(t.calls.filter(x=>x.args.p_action==='buscar').length,0);});
await check('all blocked by pause',async()=>{const t=make({paused:true});const r=await t.c.perform('all');assert.equal(r.radar,null);assert.equal(t.calls.length,2);});
await check('all blocked by dispatch error',async()=>{const t=make({dispatch:'dispatch_failed'});const r=await t.c.perform('all');assert.equal(r.radar,null);assert.equal(t.calls.length,2);});
await check('all not falsely complete',async()=>{const t=make();const r=await t.c.perform('all');assert.equal(r.all_four_verified,false);assert.equal(r.operations.state,'blocked');assert.equal(r.brain.state,'blocked');assert.equal(r.radar.results.length,24);});
await check('brain diagnostic only',async()=>{const t=make();const r=await t.c.perform('brain',{});assert.equal(r.state,'diagnostic_only');assert.equal(r.details.inference_verified,false);});
await check('operations blocked',async()=>{const t=make();assert.equal((await t.c.perform('operations')).state,'blocked');assert.equal(t.calls.length,1);});
await check('arbitrary command denied',async()=>{const t=make();await assert.rejects(t.c.perform('pay'));assert.equal(t.calls.length,0);});
await check('double tap',async()=>{const t=make({delay:true});const p=t.c.perform('control');assert.equal((await t.c.perform('control')).state,'busy');t.release();await p;assert.equal(t.calls.length,2);});
console.log('CLOUD_CONTROLS_PASS cases='+cases.length+' synthetic_transport=1 real_submissions=0');
