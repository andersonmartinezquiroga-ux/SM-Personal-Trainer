// Owner-only client contract for the alternate CLOUD control panel.
// The caller must supply the existing authenticated Supabase RPC client.
// No credentials, service-role access, new users, payment or arbitrary RPC names.
import {inspectBrain} from './brain_readiness.mjs';
export const SLOTS=Object.freeze(['AFR-02','AFR-03','AFR-04','AFR-05','AFR-06','AFR-07','APAC-02','APAC-03','APAC-04','APAC-05','APAC-06','APAC-07','EUR-04','EUR-07','LAT-05','LAT-06','MENA-02','MENA-03','MENA-05','MENA-06','NAM-03','NAM-05','NAM-06']);
export function createCloudControls({rpc,brain=inspectBrain,makeId=()=>crypto.randomUUID(),now=()=>Date.now()}){
 let busy=false;
 async function invoke(name,args={}){
   const r=await rpc(name,args);
   if(!r||r.error||!r.data||typeof r.data!=='object')throw new Error('Respuesta no autorizada o no verificable');
   return r.data;
 }
 async function owner(){const s=await invoke('sjm_c360_mobile_read_v1');if(!s.fecha||!Array.isArray(s.radares))throw new Error('Acceso de propietario no comprobado');return true;}
 async function control(){const r=await invoke('sjm_kairos_owner_siga_v1',{p_command:'SIGA'});if(r.ok!==true)throw new Error('Orden no aceptada');return {state:r.status||'unknown',dispatch:r.dispatch_result?.status||null,received:!!r.transport_ack_at,submission_verified:r.new_submission_verified===true,agent_execution_verified:r.specialized_execution_verified===true};}
 function reusable(r){const s=r.state||r.status;return ['queued','working','waiting'].includes(s)||(r.completedAt&&Number.isFinite(Date.parse(r.completedAt))&&now()-Date.parse(r.completedAt)>=0&&now()-Date.parse(r.completedAt)<86400000);}
 async function radar(){
   const results=[];
   for(const slot of ['RADAR-19',...SLOTS]){
     const pilot=slot==='RADAR-19',name=pilot?'sjm_radar19_panel_v1':'sjm_radar42_slot_v1',args=pilot?{}:{p_slot:slot};
     try{
       const old=await invoke(name,{...args,p_action:'status',p_request:null});
       if(old.paused||old.state==='not_enabled'){results.push({slot,state:old.paused?'paused':'not_enabled'});continue;}
       if(reusable(old)){results.push({slot,state:old.state||old.status,id:old.id||old.orderId,reused:true});continue;}
       const id=makeId();const r=await invoke(name,{...args,p_action:'buscar',p_request:id});
       const state=r.state||r.status;
       results.push({slot,state:r.paused?'paused':state,id:r.id||r.orderId,request:id,accepted:!r.paused&&!!(r.id||r.orderId)&&['queued','working'].includes(state)});
     }catch{results.push({slot,state:'unverified'});}
   }
   return {state:'batch_report',results,all_agents_verified:false,external_submissions_verified:false};
 }
 async function perform(action,credentials){
   if(!['control','radar','brain','operations','all'].includes(action))throw new Error('Acción no permitida');
   if(busy)return {state:'busy'};
   busy=true;
   try{
     await owner();
     if(action==='control')return await control();
     if(action==='radar')return await radar();
     if(action==='brain')return {state:'diagnostic_only',details:await brain(credentials)};
     if(action==='operations')return {state:'blocked',reason:'No existe activación independiente autorizada comprobada.'};
     const result={state:'partial',control:null,radar:null,brain:{state:'blocked',reason:'Motor de ejecución permanente no verificado.'},operations:{state:'blocked',reason:'Activación independiente no verificada.'},all_four_verified:false};
     try{result.control=await control();}catch{result.control={state:'unverified'};}
     // A failed or paused Control call is not permission to start other work.
     if(!result.control||!['signal_requested','already_signaled'].includes(result.control.state)||['dispatch_failed','credential_blocked'].includes(result.control.dispatch))return result;
     result.radar=await radar();
     return result;
   }finally{busy=false;}
 }
 return Object.freeze({perform});
}
