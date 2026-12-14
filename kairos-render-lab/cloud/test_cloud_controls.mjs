import assert from 'node:assert/strict';
import {inspectOperations} from './operations_evidence.mjs';
import {createCloudControls,SLOTS} from './cloud_controls.mjs';
const now=()=>Date.parse('2026-12-14T04:00:00Z');
const owner={fecha:'2026-12-14T04:00:00Z',radares:[]};
const make=({deny=false,paused=false,dispatch='dispatched',old='stale',delay=false,badReceipt=false,badSlot=null,replyFault=null}={})=>{
 const calls=[];let release;let serial=0;
 const rpc=async(name,args)=>{
  calls.push({name,args});
  if(name==='sjm_c360_mobile_read_v1'){
    if(delay)await new Promise(r=>{release=r});
    return deny?{error:{code:'28000'}}:{data:owner};
  }
  if(name==='sjm_control_diagnostic_pilot_v1')return {data:{request_key:badReceipt?'wrong':args.p_key,command_id:203,scope:'internal_diagnostic_only',state:args.p_action==='receipt'?'completed':'queued',receipt_verified:args.p_action==='receipt'}};
  const pilot=name==='sjm_radar19_panel_v1',slot=pilot?'RADAR-19':args.p_slot;
  const reply=(state,id,extra)=>pilot?{radar:19,status:state,orderId:id,...extra}:{slot,state,id,...extra};
  if(args.p_action==='status'){
    if(slot===badSlot&&replyFault==='wrong-slot')return {data:{slot:'AFR-03',state:'idle',id:null,paused:false}};
    if(slot===badSlot&&replyFault==='unknown-state')return {data:reply('unknown',null,{paused:false})};
    if(slot===badSlot&&replyFault==='future')return {data:reply('sources_checked',1,{paused:false,completedAt:'2026-12-14T05:00:00Z'})};
    if(slot===badSlot&&replyFault==='zero-id')return {data:reply('working',0,{paused:false})};
    if(slot===badSlot&&replyFault==='rpc-status-loss')return {error:{code:'ETIMEDOUT'}};
    return {data:reply(old==='working'?'working':'sources_checked',1,{paused,completedAt:old==='fresh'?'2026-12-14T03:59:00Z':'2026-12-12T10:00:00Z'})};
  }
  if(args.p_action==='buscar'){
    if(slot===badSlot&&replyFault==='rpc-write-loss')return {error:{code:'ETIMEDOUT'}};
    if(slot===badSlot&&replyFault==='wrong-receipt')return {data:{slot:'AFR-03',state:'queued',id:2,paused:false}};
    return {data:reply('queued',2,{paused:false})};
  }
  throw new Error('Unexpected RPC');
 };
 return {calls,release:()=>release(),c:createCloudControls({rpc,now,makeId:()=>String(++serial),brain:async()=>({state:'configured_cost_unverified',inference_verified:false}),operations:async()=>({state:'audit_only',verified:3,total:3,autonomy_verified:false})})};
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
for(const [badSlot,replyFault] of [['AFR-02','wrong-slot'],['RADAR-19','unknown-state'],['AFR-02','future'],['AFR-02','zero-id'],['AFR-02','rpc-status-loss'],['AFR-02','rpc-write-loss'],['AFR-02','wrong-receipt']]){
 await check('Radar isolated '+replyFault,async()=>{
  const t=make({badSlot,replyFault}),r=await t.c.perform('radar');
  const target=r.results.find(x=>x.slot===badSlot);
  assert.equal(target.state,'unverified');
  assert.equal(r.results.filter(x=>x.accepted).length,23);
  const sent=t.calls.filter(x=>x.args.p_action==='buscar'&&(badSlot==='RADAR-19'?x.name==='sjm_radar19_panel_v1':x.args.p_slot===badSlot));
  const attempted=['wrong-receipt','rpc-write-loss'].includes(replyFault);
  assert.equal(sent.length,attempted?1:0);
  assert.equal(target.needs_readback,attempted?true:undefined);
  if(attempted)assert.equal(target.request,sent[0].args.p_request);
 });
}
await check('Activate all blocks every route, with no partial effects',async()=>{const t=make();const r=await t.c.perform('all');assert.equal(r.state,'blocked');assert.deepEqual(t.calls,[]);});
await check('brain diagnostic only',async()=>{const t=make();const r=await t.c.perform('brain',{});assert.equal(r.state,'diagnostic_only');assert.equal(r.details.inference_verified,false);});
await check('Operations inspection requires owner and does not write',async()=>{const t=make();const r=await t.c.perform('operations');assert.equal(r.state,'audit_only');assert.equal(r.autonomy_verified,false);assert.deepEqual(t.calls.map(x=>x.name),['sjm_c360_mobile_read_v1']);const d=make({deny:true});await assert.rejects(d.c.perform('operations'));assert.equal(d.calls.length,1);});
await check('Operations uses only public GitHub GET without credentials and rejects false receipts',async()=>{
 const jobs={
  151399452976:[49213808515,'Inference and receipt once in the cloud'],
  151356691529:[49200495652,'Run real inference, encrypted recall and document execution'],
  151299599309:[49182847865,'Run only the new reload acceptance'],
 };
 const dest='https://api.github.com/repos/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/jobs/';
 let calls=0;
 const run=await inspectOperations({request:async(url,o)=>{
   assert.ok(url.startsWith(dest));assert.equal(o.method,'GET');assert.equal(o.credentials,'omit');
   assert.equal(o.redirect,'error');assert.equal(Object.keys(o.headers).join(','),'Accept');assert.equal(o.body,undefined);calls++;
   const id=Number(url.slice(dest.length));const [run_id,step]=jobs[id];
   if(id===151299599309)return new Response(null,{status:429});
   return Response.json({id,run_id,status:'completed',conclusion:'success',
      html_url:'https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/'+run_id+'/job/'+id,
      steps:[{name:step,status:'completed',conclusion:id===151399452976?'success':'skipped'}]});
 }});
 assert.equal(calls,3);assert.equal(run.verified,1);assert.equal(run.total,3);assert.equal(run.autonomy_verified,false);
});
await check('arbitrary command denied',async()=>{const t=make();await assert.rejects(t.c.perform('pay'));assert.equal(t.calls.length,0);});
await check('double tap',async()=>{const t=make({delay:true});const p=t.c.perform('brain',{});assert.equal((await t.c.perform('brain',{})).state,'busy');t.release();await p;assert.equal(t.calls.length,1);});
console.log('CLOUD_CONTROLS_PASS cases='+cases.length+' synthetic_transport=1 real_submissions=0');

const coverageCalls=[];
const coverage=await createCloudControls({now,rpc:async(name,body)=>{
  coverageCalls.push([name,body]);
  if(name==='sjm_c360_mobile_read_v1')return {data:{fecha:'lab',radares:Array.from({length:18},(_,i)=>({id:i+1,estado:i<6?'existing_regional':'registered_pending_integration'}))}};
  const base={id:1,state:'sources_checked',completedAt:'2026-12-14T03:59:00Z'};
  if(name==='sjm_radar19_panel_v1') return {data:{...base,radar:19}};
  if(body.p_slot==='AFR-07')return {data:{...base,slot:body.p_slot,state:'partial'}};
  return {data:{...base,slot:body.p_slot}};
}}).perform('coverage');
assert.equal(coverage.configured_total,42);
assert.equal(coverage.expansion.fullyChecked,23);
assert.equal(coverage.expansion.partiallyChecked,1);
assert.equal(coverage.original.pendingIntegration,12);
assert.equal(coverage.all_agents_verified,false);
assert.ok(coverageCalls.slice(1).every(([,x])=>x.p_action==='status'&&x.p_request===null));
console.log('RADAR_COVERAGE_PASS: scoped reads, no searches');
