import {radar19Pilot} from './pilot.mjs';
const states=new Set(['not_found','received','report_recorded','not_verified']);
export function mountRadar19Pilot({start, read, output, rpc, isAuthenticated, storage, requestId, enabled=false}) {
 const op=radar19Pilot({rpc,storage,requestId});
 let busy=false, seen=null;
 const set=(s)=>{output.textContent=s;};
 async function exact() {
  if(!enabled||!isAuthenticated()) throw Error('Sesión del titular no disponible');
  const r=await rpc('sjm_radar19_panel_v1',{p_action:'receipt',p_request:requestId});
  const d=r?.data;
  if(r?.error||d?.radar!==19||d.requestId!==requestId||!states.has(d.state)
    ||(d.state!=='not_found'&&(!Number.isSafeInteger(d.orderId)||d.orderId<=0))
    ||(seen!==null&&d.state!=='not_found'&&seen!==d.orderId)) throw Error('Comprobante exacto no disponible');
  if(d.state==='report_recorded' && (!Number.isFinite(Date.parse(d.completedAt)) ||
    !['checked','reachable','verified','submitted'].every(k=>Number.isSafeInteger(d.summary?.[k])&&d.summary[k]>=0) ||
    d.summary.reachable>d.summary.checked || d.summary.submitted!==0)) throw Error('Resultado no verificable');
  if(d.state!=='not_found')seen=d.orderId;
  return d;
 }
 function show(d){
  if(d.state==='not_found')set('No hay comprobante vinculado. No repita si el envío fue incierto.');
  else if(d.state==='report_recorded')set('Radar 19: informe registrado para la orden '+d.orderId+'. Fuentes revisadas: '+d.summary.checked+'; accesibles: '+d.summary.reachable+'; oportunidades verificadas: '+d.summary.verified+'. No se enviaron candidaturas.');
  else if(d.state==='received')set('Radar 19: orden '+d.orderId+' recibida. Informe pendiente.');
  else set('Radar 19: no se verificó un informe para la orden '+d.orderId+'.');
 }
 async function handle(send){
  if(busy)return;
  busy=true;start.disabled=read.disabled=true;
  try {
   const prior=await exact();
   if(!send||prior.state!=='not_found'){show(prior);return;}
   const r=await op.run();
   if(r.state==='admission_reported'||r.state==='admission_unverified_no_retry'||r.state==='read_only_after_attempt'){
    show(await exact());return;
   }
   if(r.state==='existing'){set('Radar 19 ya está ocupado. No se creó otra orden.');return;}
   set('No se creó ninguna orden de Radar 19.');
  }catch{set('No pude verificar el comprobante con su sesión. No repita la búsqueda.');}
  finally{busy=false;start.disabled=read.disabled=!enabled;}
 }
 start.disabled=read.disabled=!enabled;
 start.addEventListener('click',()=>handle(true));
 read.addEventListener('click',()=>handle(false));
 return {start:()=>handle(true),read:()=>handle(false)};
}
