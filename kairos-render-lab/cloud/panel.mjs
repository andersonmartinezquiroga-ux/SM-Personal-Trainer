import {mountRadar19Pilot} from './panel-pilot.mjs';
import {createCloudControls} from './cloud_controls.mjs';
import {BASE,PUBLIC_KEY} from './public_config.mjs';
const $=id=>document.getElementById(id);
const show=(message,details=null)=>{$('status').textContent=message;$('result').textContent=details?JSON.stringify(details,null,2):'';$('result').hidden=!details;};
let token=null,expires=0,controls=null,busy=false,pollTimer=null;
function active(){return !!token&&Date.now()<expires;}
function reset(){clearTimeout(pollTimer);token=null;expires=0;controls=null;$('commands').hidden=true;$('login').hidden=false;$('password').value='';}
function setBusy(value){busy=value;document.querySelectorAll('button').forEach(x=>x.disabled=value||x.hasAttribute('data-unavailable'));}
async function request(path,body,authenticated=true){
 if(authenticated&&!active())throw new Error('Sesión vencida o no iniciada.');
 const r=await fetch(BASE+path,{method:'POST',redirect:'error',cache:'no-store',credentials:'omit',headers:{'Content-Type':'application/json',apikey:PUBLIC_KEY,...(authenticated?{Authorization:'Bearer '+token}:{})},body:JSON.stringify(body),signal:AbortSignal.timeout(25000)});
 if(!r.ok){if(authenticated&&(r.status===401||r.status===403))reset();throw new Error('Acceso o conexión no verificados (HTTP '+r.status+').');}
 return r.json();
}
function showPilot(r,remaining=72){
  clearTimeout(pollTimer);
  if(r.receipt_verified){
    show('Diagnóstico verificado. Comprobante n.º '+r.command_id+'.');return;
  }
  if(r.state==='not_found'){show('Todavía no hay diagnóstico. Puede pulsar Probar Control una vez.');return;}
  if(r.state==='pilot_already_used'){show('Ya hay una prueba registrada. No se creó otra orden.');return;}
  if(['queued','running'].includes(r.state)){
    show('Orden n.º '+r.command_id+' recibida. Esperando comprobante de ejecución.');
    if(remaining>0)pollTimer=setTimeout(async()=>{
      if(!active()||!controls)return;
      if(busy){showPilot(r,remaining-1);return;}
      try{showPilot(await controls.controlReceipt(),remaining-1);}
      catch{show('No pude verificar el comprobante ahora. Use Consultar comprobante; no hace falta repetir la prueba.');}
    },5000);
    return;
  }
  show('La prueba no está confirmada. Estado: '+r.state+'.');
}
async function rpc(name,args){try{return {data:await request('/rest/v1/rpc/'+name,args)}}catch(e){return {error:e}}}

const pilotButtons=['radar19-start','radar19-receipt'].map($);
const pilotState=$('radar19-result');
function pilotConnection(){return active()&&controls!==null;}
const singleRadar=mountRadar19Pilot({
 start:pilotButtons[0],read:pilotButtons[1],output:pilotState,
 rpc,isAuthenticated:pilotConnection,
 storage:{getItem:k=>localStorage.getItem(k),setItem:(k,v)=>localStorage.setItem(k,v)},
 requestId:'ed9ad791-60ac-4405-9464-1616fcc29bcb',enabled:true
});

$('auth').addEventListener('submit',async e=>{
 e.preventDefault();if(busy)return;setBusy(true);show('Verificando la cuenta de propietario…');
 try{
  if(!PUBLIC_KEY.startsWith('sb_publishable_')||BASE!=='https://dfqjwlsgqetyxdrsuviy.supabase.co')throw new Error('Configuración pública no disponible.');
  const email=$('email').value.trim(),password=$('password').value;
  const a=await request('/auth/v1/token?grant_type=password',{email,password},false);
  if(typeof a.access_token!=='string'||!Number.isFinite(a.expires_in)||a.expires_in<=0)throw new Error('Sesión inválida.');
  token=a.access_token;expires=Date.now()+a.expires_in*1000;
  const gate=await rpc('sjm_c360_mobile_read_v1',{});
  if(gate.error||!gate.data?.fecha||!Array.isArray(gate.data.radares))throw new Error('Cuenta de propietario no autorizada.');
  controls=createCloudControls({rpc});$('login').hidden=true;$('commands').hidden=false;
  show('Sesión de propietario comprobada. Elija una acción.');
 }catch{reset();show('No se pudo verificar el acceso. Ninguna orden enviada.');}finally{$('password').value='';setBusy(false);}
});
document.querySelectorAll('[data-action]').forEach(b=>b.addEventListener('click',async()=>{
 if(busy||!active()||!controls){reset();show('Inicie sesión de nuevo.');return;}
 const action=b.dataset.action;setBusy(true);show('Comprobando autorización y solicitud…');
 try{
  const r=await controls.perform(action,{base:BASE,accessToken:token,publicKey:PUBLIC_KEY});
  if(action==='control'){showPilot(r);return;}
  if(action==='operations'){show('Operaciones: '+r.verified+' de '+r.total+' comprobantes verificados. No se activaron auxiliares.',r.evidence);return;}
  show(r.state==='blocked'?'Activación bloqueada: '+r.reason:r.state==='diagnostic_only'?'Diagnóstico; no se activó el motor.':r.state==='partial'?'Activación parcial: algunos sistemas no tienen ejecutor verificado.':'Resultado de la solicitud; revise estado y comprobantes.',r);
 }catch{show('No se pudo verificar la solicitud. No la repita sin consultar su estado.');}finally{setBusy(false);}
}));
$('control-state').addEventListener('click',async()=>{
 if(busy||!active()||!controls){reset();show('Inicie sesión de nuevo.');return;}
 setBusy(true);
 try {
   const r=await controls.perform('control_state');
   const label={ok:'Último ciclo correcto.',stale:'Último ciclo sin evidencia reciente.',review:'Último ciclo por revisar.',unknown:'Último ciclo sin estado confirmado.'}[r.last_orchestration_status];
   if(!label)throw new Error('Unverified snapshot');
   show('Control: '+label+' Consulta directa; no se creó ninguna orden.',{consulta:r.checked_at,ultimoCiclo:r.last_orchestration_at});
 }catch{show('No se pudo verificar el estado. No se creó ninguna orden.');}finally{setBusy(false);}
});
$('coverage').addEventListener('click',async()=>{
 if(busy||!active()||!controls){reset();show('Inicie sesión de nuevo.');return;}
 setBusy(true);show('Consultando los comprobantes de Radar. No se inicia ninguna búsqueda…');
 try{
   const r=await controls.perform('coverage');
   show(r.configured_total+' posiciones registradas. '+r.expansion.fullyChecked+' rutas con consulta completa y '+r.expansion.partiallyChecked+' parcial en las últimas 24 horas. Los '+r.original.registered+' radares originales se muestran aparte: su registro no acredita ejecución.', {originales:{regionales:r.original.regional,pendientesDeIntegrar:r.original.pendingIntegration},detalle:r.details});
 }catch{show('No se pudo verificar la cobertura. No se inició ninguna búsqueda.');}finally{setBusy(false);}
});
$('refresh').addEventListener('click',async()=>{
 if(busy||!active()){reset();show('Inicie sesión de nuevo.');return;}setBusy(true);
 try{showPilot(await controls.controlReceipt());}catch{show('Comprobante no disponible.');}finally{setBusy(false);}
});
$('logout').addEventListener('click',async()=>{
 if(busy)return;setBusy(true);try{if(active())await fetch(BASE+'/auth/v1/logout?scope=local',{method:'POST',headers:{apikey:PUBLIC_KEY,Authorization:'Bearer '+token},redirect:'error',cache:'no-store',signal:AbortSignal.timeout(10000)});}catch{}finally{reset();setBusy(false);show('Sesión local cerrada.');}
});

const eurSlot='EUR-04', eurRequest='551a4288-9820-4acb-b688-57dcbff7aa7a';
const eurKey='sjm-radar-eur04:' + eurRequest;
const eurActive=new Set(['queued','working']);
const eurTerminal=new Set(['sources_checked','partial','blocked']);
export function createEuropePilot(invoke,storage,authorized){
 let running=false;
 async function run(action){
  if(!authorized()||running||!['start','read'].includes(action)) return {state:'unavailable'};
  running=true;
  try{
   const known=storage.getItem(eurKey);
   if(action==='read'&&(!known||known==='attempted'))return {state:'no_linked_receipt'};
   if(action==='start'&&known)return {state:'already_attempted'};
   const old=await invoke('sjm_radar42_slot_v1',{p_slot:eurSlot,p_action:'status',p_request:null});
   if(!old||old.slot!==eurSlot||typeof old.paused!=='boolean')return {state:'unavailable'};
   if(action==='read'){
    if(String(old.id)!==known)return {state:'no_linked_receipt'};
    if(eurActive.has(old.state))return {state:'pending',id:old.id};
    if(!eurTerminal.has(old.state)||!Number.isFinite(Date.parse(old.completedAt))||
      old.report?.state!==old.state||!Array.isArray(old.report?.sources)||!Number.isInteger(old.report?.reachable)||
      old.report.reachable<0||old.report.sources.length<old.report.reachable||old.report.sources.length>3||old.report.submissions!==0)return {state:'no_linked_receipt'};
    return {state:'finished',outcome:old.state,id:old.id,checked:old.report.sources.length,reachable:old.report.reachable};
   }
   if(old.paused||eurActive.has(old.state))return {state:'wait'};
   if(old.state!=='idle'&&(!eurTerminal.has(old.state)||!Number.isSafeInteger(old.id)||old.id<=0||
      !Number.isFinite(Date.parse(old.completedAt))))return {state:'unavailable'};
   storage.setItem(eurKey,'attempted');
   if(storage.getItem(eurKey)!=='attempted')return {state:'unavailable'};
   try{
    const r=await invoke('sjm_radar42_slot_v1',{p_slot:eurSlot,p_action:'buscar',p_request:eurRequest});
    if(r?.slot!==eurSlot||r.paused!==false||!Number.isSafeInteger(r.id)||r.id<=0||
      !eurActive.has(r.state))return {state:'uncertain'};
    storage.setItem(eurKey,String(r.id));
    return {state:'admitted',id:r.id};
   }catch{return {state:'uncertain'};}
  }finally{running=false;}
 }
 return Object.freeze({run});
}
const europe=createEuropePilot(async(name,args)=>(await rpc(name,args)).data,localStorage,pilotConnection);
for(const [id,action] of [['eur04-start','start'],['eur04-read','read']]){
 $(id).addEventListener('click',async()=>{
  if(busy||!pilotConnection())return;
  setBusy(true);
  const out=$('eur04-result');
  try{
   const r=await europe.run(action);
   const messages={
    admitted:'Orden '+r.id+' recibida. Para verificarla, use Ver resultado de Europa.',
    pending:'Orden '+r.id+' en curso. No vuelva a enviarla.',
    finished:'Orden '+r.id+' finalizada: '+r.reachable+' de '+r.checked+' fuentes respondieron. No se enviaron candidaturas.',
    already_attempted:'Esta prueba ya se intentó. Consulte el resultado; no la repita.',
    no_linked_receipt:'No hay resultado exacto disponible en esta sesión. No vuelva a buscar.',
    wait:'Radar pausado o con una orden activa. No se creó otra.',
    uncertain:'No se pudo confirmar la recepción. No vuelva a buscar.'
   };
   out.textContent=messages[r.state]??'No se pudo verificar la conexión.';
  }catch{out.textContent='No se pudo verificar la conexión. No repita la búsqueda.';}
  finally{setBusy(false);}
 });
}
