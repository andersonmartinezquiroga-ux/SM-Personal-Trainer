import assert from 'node:assert/strict';
import {createCloudControls,SLOTS} from './cloud_controls.mjs';
const now=()=>Date.parse('2026-12-14T04:00:00Z');
const owner={fecha:'2026-12-14T04:00:00Z',radares:[]};
const make=({deny=false,paused=false,dispatch='dispatched',old='stale',delay=false,badReceipt=false}={})=>{
 const calls=[];let release;let serial=0;
 const rpc=async(name,args)=>{
  calls.push({name,args});
  if(name==='sjm_c360_mobile_read_v1'){
    if(delay)await new Promise(r=>{release=r});
    return deny?{error:{code:'28000'}}:{data:owner};
  }
  if(name==='sjm_control_diagnostic_pilot_v1')return {data:{request_key:badReceipt?'wrong':args.p_key,command_id:203,scope:'internal_diagnostic_only',state:args.p_action==='receipt'?'completed':'queued',receipt_verified:args.p_action==='receipt'}};
  if(args.p_action==='status')return {data:{id:1,orderId:1,paused,state:old==='working'?'working':'sources_checked',completedAt:old==='fresh'?'2026-12-14T03:59:00Z':'2026-12-12T10:00:00Z'}};
  if(args.p_action==='buscar')return {data:{id:2,state:'queued',paused:false}};
  throw new Error('Unexpected RPC');
 };
 return {calls,release:()=>release(),c:createCloudControls({rpc,now,makeId:()=>String(++serial),brain:async()=>({state:'configured_cost_unverified',inference_verified:false})})};
};
const cases=[];
async function check(label,fn){await fn();cases.push(label);}
await check('owner denial',async()=>{const t=make({deny:true});await assert.rejects(t.c.perform('radar'));assert.equal(t.calls.length,1);});
await check('Control uses one fixed isolated pilot, no Radar or SIGA',async()=>{const t=make();const a=await t.c.perform('control');assert.equal(a.state,'queued');assert.equal(a.receipt_verified,false);const b=await t.c.controlReceipt();assert.equal(b.receipt_verified,true);assert.equal(b.command_id,a.command_id);const calls=t.calls.filter(x=>x.name!=='sjm_c360_mobile_read_v1');assert.deepEqual(calls.map(x=>x.name),['sjm_control_diagnostic_pilot_v1','sjm_control_diagnostic_pilot_v1']);assert.deepEqual(calls.map(x=>x.args.p_action),['request','receipt']);assert.equal(calls[0].args.p_key,calls[1].args.p_key);});
await check('Wrong receipt is never accepted',async()=>{const t=make({badReceipt:true});await assert.rejects(t.c.controlReceipt(),/fuera de alcance/);});
await check('all slots once',async()=>{const t=make();const r=await t.c.perform('radar');assert.equal(r.results.length,24);assert.equal(r.results.filter(x=>x.accepted).length,24);const sent=t.calls.filter(x=>x.args.p_action==='buscar');assert.equal(new Set(sent.map(x=>x.args.p_request)).size,24);assert.equal(new Set(SLOTS).size,23);});
await check('cooldown',async()=>{const t=make({old:'fresh'});const r=await t.c.perform('radar');assert.equal(r.results.filter(x=>x.reused).length,24);assert.equal(t.calls.filter(x=>x.args.p_action==='buscar').length,0);});
await check('in flight',async()=>{const t=make({old:'working'});await t.c.perform('radar');assert.equal(t.calls.filter(x=>x.args.p_action==='buscar').length,0);});
await check('pause',async()=>{const t=make({paused:true});await t.c.perform('radar');assert.equal(t.calls.filter(x=>x.args.p_action==='buscar').length,0);});
await check('Activate all blocks every route, with no partial effects',async()=>{const t=make();const r=await t.c.perform('all');assert.equal(r.state,'blocked');assert.deepEqual(t.calls,[]);});
await check('brain diagnostic only',async()=>{const t=make();const r=await t.c.perform('brain',{});assert.equal(r.state,'diagnostic_only');assert.equal(r.details.inference_verified,false);});
await check('operations blocked',async()=>{const t=make();assert.equal((await t.c.perform('operations')).state,'blocked');assert.equal(t.calls.length,0);});
await check('arbitrary command denied',async()=>{const t=make();await assert.rejects(t.c.perform('pay'));assert.equal(t.calls.length,0);});
await check('double tap',async()=>{const t=make({delay:true});const p=t.c.perform('brain',{});assert.equal((await t.c.perform('brain',{})).state,'busy');t.release();await p;assert.equal(t.calls.length,1);});
console.log('CLOUD_CONTROLS_PASS cases='+cases.length+' synthetic_transport=1 real_submissions=0');
