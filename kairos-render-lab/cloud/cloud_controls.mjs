// Owner-only client contract for the alternate CLOUD control panel.
// The caller must supply the existing authenticated Supabase RPC client.
// No credentials, service-role access, new users, payment or arbitrary RPC names.
import {radarCoverage} from './radar_coverage.mjs';
import {inspectOperations} from './operations_evidence.mjs';
import {inspectBrain} from './brain_readiness.mjs';
export const SLOTS=Object.freeze(['AFR-02','AFR-03','AFR-04','AFR-05','AFR-06','AFR-07','APAC-02','APAC-03','APAC-04','APAC-05','APAC-06','APAC-07','EUR-04','EUR-07','LAT-05','LAT-06','MENA-02','MENA-03','MENA-05','MENA-06','NAM-03','NAM-05','NAM-06']);
export function createCloudControls({rpc,brain=inspectBrain,operations=inspectOperations,makeId=()=>crypto.randomUUID(),now=()=>Date.now()}){
 let busy=false;
 const pilotKey='91e6f6a2-7d11-4b23-8c0b-494f8bb18035';
 async function pilot(p_action){
   const r=await invoke('sjm_control_diagnostic_pilot_v1',{p_action,p_key:pilotKey});
   if(['not_found','pilot_already_used'].includes(r.state))return {state:r.state,scope:'internal_diagnostic_only'};
   if(r.request_key!==pilotKey||r.scope!=='internal_diagnostic_only'||
      !Number.isSafeInteger(r.command_id)||r.command_id<=0||
      !['queued','running','completed','unconfirmed','failed','blocked','cancelled','needs_authorization'].includes(r.state))
     throw new Error('Comprobante fuera de alcance');
   if(r.state==='completed'&&r.receipt_verified!==true)throw new Error('Comprobante sin verificar');
   return {state:r.state,command_id:r.command_id,scope:r.scope,receipt_verified:r.state==='completed'&&r.receipt_verified===true};
 }
 async function controlReceipt(){await owner();return pilot('receipt');}
 async function invoke(name,args={}){
   const r=await rpc(name,args);
   if(!r||r.error||!r.data||typeof r.data!=='object')throw new Error('Respuesta no autorizada o no verificable');
   return r.data;
 }
 async function owner(){const s=await invoke('sjm_c360_mobile_read_v1');if(!s.fecha||!Array.isArray(s.radares))throw new Error('Acceso de propietario no comprobado');return s;}
 const activeStates=new Set(['queued','working','waiting']);
 const finalStates=new Set(['sources_checked','partial']);
 function radarReply(r,slot){
   const pilot=slot==='RADAR-19';
   const state=pilot?r.status:r.state;
   const id=pilot?r.orderId:r.id;
   if(pilot?r.radar!==19:r.slot!==slot)throw new Error('Posición no verificable');
   if(!pilot&&state==='not_enabled')return {state,id:null,paused:false};
   if(typeof r.paused!=='boolean'||(!activeStates.has(state)&&!finalStates.has(state)&&state!=='idle'))
     throw new Error('Estado no verificable');
   if(state==='idle'?id!==null:(!Number.isSafeInteger(id)||id<=0))
     throw new Error('Comprobante no verificable');
   const stamp=finalStates.has(state)&&typeof r.completedAt==='string'?Date.parse(r.completedAt):NaN;
   if(finalStates.has(state)&&(!Number.isFinite(stamp)||stamp>now()))
     throw new Error('Fecha del comprobante no verificable');
   return {state,id,paused:r.paused,stamp};
 }
 async function radar(){
   const results=[];
   for(const slot of ['RADAR-19',...SLOTS]){
     const pilot=slot==='RADAR-19',name=pilot?'sjm_radar19_panel_v1':'sjm_radar42_slot_v1',args=pilot?{}:{p_slot:slot};
     let request;
     try{
       const old=radarReply(await invoke(name,{...args,p_action:'status',p_request:null}),slot);
       if(old.paused||old.state==='not_enabled'){results.push({slot,state:old.paused?'paused':'not_enabled'});continue;}
       if(activeStates.has(old.state)||(finalStates.has(old.state)&&now()-old.stamp<86400000)){
         results.push({slot,state:old.state,id:old.id,reused:true});continue;
       }
       request=makeId();
       const r=radarReply(await invoke(name,{...args,p_action:'buscar',p_request:request}),slot);
       results.push({slot,state:r.paused?'paused':r.state,id:r.id,request,accepted:!r.paused&&activeStates.has(r.state)});
     }catch{
       // A write may have happened even when its response was lost. Never retry here.
       results.push({slot,state:'unverified',...(request?{request,needs_readback:true}:{})});
     }
   }
   return {state:'batch_report',results,all_agents_verified:false,external_submissions_verified:false};
 }
 async function perform(action,credentials){
   if(!['control','radar','brain','operations','all','coverage','control_state'].includes(action))throw new Error('Acción no permitida');
   // Do not reuse the legacy SIGA: it can also run discovery and follow-up.
   if(action==='all')return {state:'blocked',reason:'Los cuatro sistemas necesitan ejecutores y comprobantes independientes.'};
   if(busy)return {state:'busy'};
   busy=true;
   try{
     const authorized=await owner();
     if(action==='coverage')return await radarCoverage({rows:authorized.radares,slots:SLOTS,invoke,now:now()});
     if(action==='control_state'){
       const r=await invoke('sjm_control_diagnostic_pilot_v1',{p_action:'snapshot',p_key:null});
       const states=['ok','stale','review','unknown'];
       const t=Date.parse(r.checked_at),last=r.last_orchestration_at;
       if(r.scope!=='read_only_status_snapshot'||r.activation_verified!==false||!states.includes(r.last_orchestration_status)||
          !Number.isFinite(t)||Math.abs(now()-t)>120000||Object.hasOwn(r,'command_id')||
          (last!==null&&!Number.isFinite(Date.parse(last)))) throw new Error('Estado no verificable');
       return {state:'read_only_snapshot',checked_at:r.checked_at,last_orchestration_at:last,last_orchestration_status:r.last_orchestration_status};
     }
     if(action==='control')return await pilot('request');
     if(action==='radar')return await radar();
     if(action==='operations')return await operations();
     return {state:'diagnostic_only',details:await brain(credentials)};
   }finally{busy=false;}
 }
 return Object.freeze({perform,controlReceipt});
}
