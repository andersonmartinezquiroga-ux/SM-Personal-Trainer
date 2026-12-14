import {createCloudControls} from './cloud_controls.mjs';
import {BASE,PUBLIC_KEY} from './public_config.mjs';
const $=id=>document.getElementById(id);
const show=(message,details=null)=>{$('status').textContent=message;$('result').textContent=details?JSON.stringify(details,null,2):'';$('result').hidden=!details;};
let token=null,expires=0,controls=null,busy=false;
function active(){return !!token&&Date.now()<expires;}
function reset(){token=null;expires=0;controls=null;$('commands').hidden=true;$('login').hidden=false;$('password').value='';}
function setBusy(value){busy=value;document.querySelectorAll('button').forEach(x=>x.disabled=value||x.hasAttribute('data-unavailable'));}
async function request(path,body,authenticated=true){
 if(authenticated&&!active())throw new Error('Sesión vencida o no iniciada.');
 const r=await fetch(BASE+path,{method:'POST',redirect:'error',cache:'no-store',credentials:'omit',headers:{'Content-Type':'application/json',apikey:PUBLIC_KEY,...(authenticated?{Authorization:'Bearer '+token}:{})},body:JSON.stringify(body),signal:AbortSignal.timeout(25000)});
 if(!r.ok){if(authenticated&&(r.status===401||r.status===403))reset();throw new Error('Acceso o conexión no verificados (HTTP '+r.status+').');}
 return r.json();
}
async function rpc(name,args){try{return {data:await request('/rest/v1/rpc/'+name,args)}}catch(e){return {error:e}}}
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
  show(r.state==='blocked'?'Activación bloqueada: '+r.reason:r.state==='diagnostic_only'?'Diagnóstico; no se activó el motor.':r.state==='partial'?'Activación parcial: algunos sistemas no tienen ejecutor verificado.':'Resultado de la solicitud; revise estado y comprobantes.',r);
 }catch{show('No se pudo verificar la solicitud. No la repita sin consultar su estado.');}finally{setBusy(false);}
}));
$('refresh').addEventListener('click',async()=>{
 if(busy||!active()){reset();show('Inicie sesión de nuevo.');return;}setBusy(true);
 try{const r=await rpc('sjm_c360_mobile_read_v1',{});if(r.error)throw r.error;show('Estado interno recibido. No acredita ejecución autónoma.',{fecha:r.data.fecha,radares:r.data.radares?.length||0});}catch{show('Estado no disponible.');}finally{setBusy(false);}
});
$('logout').addEventListener('click',async()=>{
 if(busy)return;setBusy(true);try{if(active())await fetch(BASE+'/auth/v1/logout?scope=local',{method:'POST',headers:{apikey:PUBLIC_KEY,Authorization:'Bearer '+token},redirect:'error',cache:'no-store',signal:AbortSignal.timeout(10000)});}catch{}finally{reset();setBusy(false);show('Sesión local cerrada.');}
});
