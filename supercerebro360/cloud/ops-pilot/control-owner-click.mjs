// Private lab composition: one explicit owner request, one durable retained order,
// then the already existing private pilot. Requires an authorized native host.
// Never expose the lower-level dispatcher or accept a browser-supplied target.
import {makeSupabaseOwnerReader} from './control-supabase-owner-session.mjs';
import {createOwnerBindingReader} from './control-owner-binding.mjs';
import {retainOwnerOrderLab} from './control-owner-binding-writer.lab.mjs';
import {makePrivatePanelHandler} from './control-panel-http.mjs';

const uuid='[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}';
const keyPattern=new RegExp('^sjm-ops40-panel-pilot-v1-'+uuid+'-'+uuid+'$');
const reply=(status,estado)=>Response.json({estado,ejecucionVerificada:false,
 resultadoVerificado:false,activacionMasiva:false},{status,headers:{'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}});
async function bounded(action,ms){
 const c=new AbortController();let timer;
 try{return await Promise.race([Promise.resolve().then(()=>action(c.signal)),new Promise((_,reject)=>{timer=setTimeout(()=>{c.abort();reject(Error('timeout'));},ms);})]);}
 finally{clearTimeout(timer);}
}
async function confirmBody(req,signal){
 if(!/^application\/json(?:\s*;.*)?$/i.test(req.headers.get('content-type')??'')||!req.body)return false;
 const r=req.body.getReader();const chunks=[];let n=0;
 const cancel=()=>{void r.cancel().catch(()=>{});};signal.addEventListener('abort',cancel,{once:true});
 try{
  for(;;){const {done,value}=await r.read();if(done)break;n+=value.byteLength;if(n>128){cancel();return false;}chunks.push(Buffer.from(value));}
  if(signal.aborted)return false;
  const v=JSON.parse(Buffer.concat(chunks).toString('utf8'));
  return v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===1&&v.confirmar==='una_orden';
 }catch{return false;}finally{signal.removeEventListener('abort',cancel);r.releaseLock();}
}
export function makeOwnerClickHandler(config,host,fetcher=fetch){
 const {origin,owner,audience,panel,batch,requestKey,base,publicKey}=config;
 const target=Object.freeze({...config.target});
 const policy=Object.freeze({origin,owner,audience,panel,batch,target});
 const {db,isPilotEnabled,sendOnce,storeAdmission}=host;
 const ms=host.preflightTimeoutMs??3000;
 if(new URL(origin).origin!==origin||new URL(origin).protocol!=='https:'||
    !keyPattern.test(requestKey??'')||!requestKey.startsWith('sjm-ops40-panel-pilot-v1-'+owner+'-')||
    ![db?.query,isPilotEnabled,sendOnce,storeAdmission].every(f=>typeof f==='function')||
    !Number.isInteger(ms)||ms<1||ms>10000)throw Error('invalid private configuration');
 const readTrustedOwnerSession=makeSupabaseOwnerReader({base,publicKey,owner,audience,panel},fetcher);
 const binding=createOwnerBindingReader(db,policy,{isPilotEnabled});
 const pilot=makePrivatePanelHandler(policy,{db,sendOnce,storeAdmission,readTrustedOwnerSession,
    readHeld:binding.readHeld,confirmReservation:binding.confirmReservation,preflightTimeoutMs:ms,
    hostTimeoutMs:host.hostTimeoutMs,timeoutMs:host.timeoutMs});
 return async request=>{
  try{
   const url=new URL(request.url);
   if(url.origin!==origin||url.pathname!=='/ops/piloto/confirmar'||url.search)return reply(404,'no_disponible');
   if(request.method!=='POST')return reply(405,'no_disponible');
   if(request.headers.get('origin')!==origin)return reply(403,'no_autorizada');
   if(!await bounded(s=>confirmBody(request,s),ms))return reply(400,'solicitud_invalida');
   const session=await bounded(s=>readTrustedOwnerSession(request,s),ms);
   if(!session)return reply(403,'no_autorizada');
   // The writer receives only a server-pinned key and the verified session.
   // A timed-out or conflicting insert never advances to dispatch.
   const retained=await bounded(()=>retainOwnerOrderLab({db,policy,isPilotEnabled,
     readTrustedClick:()=>({method:'POST',origin,explicitClick:true,requestKey,session})}),ms);
   if(retained.state==='no_autorizada')return reply(403,'no_autorizada');
   if(retained.state!=='retenida')return reply(202,'por_confirmar');
   // Retain and dispatch use the same bearer; the existing pilot revalidates
   // the owner and the exact durable binding before sending once.
   const internal=new Request(origin+'/ops/piloto',{method:'POST',headers:{origin,
     authorization:request.headers.get('authorization'),'content-type':'application/json'},body:JSON.stringify({requestKey})});
   return await pilot(internal);
  }catch{return reply(503,'por_confirmar');}
 };
}
