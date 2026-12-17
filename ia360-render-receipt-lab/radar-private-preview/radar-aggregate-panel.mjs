// IA 360 Mando additive component. One user-initiated GET, no polling, storage or dispatch.
const statuses=new Set(['Archivada','Bloqueada','Consulta enviada','Identificada','No elegible','Pendiente respuesta','Postulación enviada con acuse','Requiere autorización','Respuesta recibida','Verificando requisitos']);
const keys=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===k.length&&k.every(x=>Object.hasOwn(v,x));
const number=v=>Number.isSafeInteger(v)&&v>=0;
const fail=()=>{throw new Error('unconfirmed')};
export async function validateSnapshot(body, now=Date.now()){
 if(!keys(body,['state','snapshot_sha256','captured_at','summary'])||body.state!=='complete'||! /^[a-f0-9]{64}$/.test(body.snapshot_sha256)||typeof body.captured_at!=='string')fail();
 const captured=Date.parse(body.captured_at);
 if(!Number.isFinite(captured)||captured>now+300000)fail();
 const s=body.summary;
 if(!keys(s,['schema','source','historical_records','opportunities_total','opportunity_statuses','scope','individual_receipts_verified','dispatchAuthorized'])||s.schema!==1||s.source!=='Airtable'||s.scope!=='aggregate_only'||s.individual_receipts_verified!==false||s.dispatchAuthorized!==false||!number(s.historical_records)||!number(s.opportunities_total)||!Array.isArray(s.opportunity_statuses)||s.opportunity_statuses.length>statuses.size)fail();
 let total=0;const seen=new Set();
 for(const item of s.opportunity_statuses){
  if(!keys(item,['status','count'])||!statuses.has(item.status)||seen.has(item.status)||!number(item.count))fail();
  seen.add(item.status);total+=item.count;
 }
 if(!number(total)||total!==s.opportunities_total)fail();
 const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(s)));
 if(Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('')!==body.snapshot_sha256)fail();
 return {captured,stale:now-captured>86400000,summary:s};
}
export function mountRadarAggregate({document:doc,fetch:request,clock=Date.now,window:win}){
 const titles=[...doc.querySelectorAll('h2')].filter(x=>x.textContent.trim()==='Radar Mundial');
 if(titles.length!==1||doc.getElementById('sjm-radar-aggregate-panel'))return null;
 const anchor=titles[0];
 const el=(tag,text)=>{const node=doc.createElement(tag);if(text!==undefined)node.textContent=text;return node;};
 const panel=el('section');panel.id='sjm-radar-aggregate-panel';panel.setAttribute('aria-label','Resumen privado de Radar');
 const heading=el('h3','Resumen de la base de datos');
 const status=el('p','Consulta manual. Sin actualización automática.');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
 const button=el('button','Consultar resumen');button.type='button';
 button.style.cssText='font:inherit;min-height:48px;max-width:100%;padding:.6rem 1rem;border:1px solid currentColor;border-radius:.65rem;background:transparent;color:inherit;cursor:pointer';
 const data=el('div');data.hidden=true;
 panel.style.cssText='margin:1rem 0;padding:1rem;border:1px solid currentColor;border-radius:.8rem;overflow-wrap:anywhere';
 panel.append(heading,status,button,data);anchor.after(panel);
 let active=null,sequence=0;
 function clear(){data.replaceChildren();data.hidden=true;}
 function reset(){sequence++;active?.abort();active=null;button.disabled=false;clear();status.textContent='Consulta manual. Sin actualización automática.';}
 async function load(){
  if(active)return;
  clear();const ticket=++sequence;const controller=new AbortController();active=controller;button.disabled=true;
  status.textContent='Consultando copia almacenada…';
  const timer=setTimeout(()=>controller.abort(),18000);
  try{
   const response=await request('/api/radar-aggregate',{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',signal:controller.signal,headers:{Accept:'application/json'}});
   if(ticket!==sequence)return;
   if(response.status===401||response.status===403){status.textContent='Sesión sin autorización. Ingrese nuevamente a la vista privada.';return;}
   if(!response.ok||!response.headers.get('content-type')?.includes('application/json'))fail();
   const raw=await response.text();if(raw.length>20000)fail();
   const v=await validateSnapshot(JSON.parse(raw),clock());if(ticket!==sequence)return;
   const s=v.summary, fmt=new Intl.NumberFormat('es-CO');
   const date=new Intl.DateTimeFormat('es-CO',{dateStyle:'medium',timeStyle:'short',timeZone:'America/Bogota'}).format(new Date(v.captured));
   data.append(el('p',`Oportunidades registradas: ${fmt.format(s.opportunities_total)}`),el('p',`Históricos separados: ${fmt.format(s.historical_records)} (no sumar como casos únicos).`));
   const list=el('ul');for(const row of s.opportunity_statuses)list.append(el('li',`${row.status}: ${fmt.format(row.count)}`));
   data.append(list,el('p','Acuses individuales no verificados. Esta vista no envía candidaturas ni órdenes.'));
   data.hidden=false;status.textContent=`Copia verificada del ${date} (Bogotá). ${v.stale?'Tiene más de 24 horas; no representa datos actuales.':'No es una consulta en vivo a Airtable.'}`;
  } catch {if(ticket===sequence){clear();status.textContent='Consulta sin confirmar. No se muestran cifras anteriores. Puede consultar de nuevo manualmente.';}}
  finally{clearTimeout(timer);if(ticket===sequence){active=null;button.disabled=false;}}
 }
 button.addEventListener('click',load);
 win?.addEventListener('pagehide',reset);
 doc.addEventListener?.('visibilitychange',()=>{if(doc.hidden)reset();});
 win?.addEventListener('pageshow',e=>{if(e.persisted)reset();});
 return {load,reset,panel,status,button,data};
}
if(typeof document!=='undefined'&&['/mando.html','/radar-resumen.html'].includes(location.pathname)){
 const start=()=>mountRadarAggregate({document,fetch:globalThis.fetch.bind(globalThis),window});
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
}
