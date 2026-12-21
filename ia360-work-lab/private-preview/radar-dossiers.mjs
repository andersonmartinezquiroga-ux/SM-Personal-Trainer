import {mountRadarNews} from "./radar-news.mjs";
/** Private, explicit import of a read-only Airtable snapshot. Nothing is uploaded
 * or embedded in this deployment. Record evidence is rendered as text only. */
const FIELDS={
 opportunity:['Clave','Frente','Proyecto','Entidad','Convocatoria o trabajo','Enlace oficial','Estado','Acción siguiente','Prueba o referencia','Requisitos y alertas','Última revisión','Fecha límite'],
 historical:['ID histórico','Proyecto','Entidad o programa','País y alcance','Apoyo o monto','Estado documentado','Novedad verificada','Prueba o gestión','Siguiente acción','Responsable','Fecha límite','Fuente URL','Historial anterior','Tipo']
};
const SOURCES={opportunity:['appICJbEpxE2Cvpbr','tblw3SvLnnGpvsPdy'],historical:['appsulOQQirjOha6e','tblsn4KIMks31nxZr']};
const REGIONS=[['LAT','América Latina y Caribe'],['NAM','Estados Unidos y Canadá'],['EUR','Europa'],['MENA','Oriente Medio y Norte de África'],['APAC','Asia y Oceanía'],['AFR','África subsahariana'],['unknown','Sin región documentada']];
export const GROUPS=[
 ['red','Bloqueos'],['blue','En proceso'],['yellow','Seguimiento'],['green','Con acuse'],['gray','Archivo']
];
const groupName=g=>GROUPS.find(x=>x[0]===g)?.[1]||'Sin clasificar';
const fmt=new Intl.NumberFormat('es-CO');
const formatDate=v=>{try{return new Intl.DateTimeFormat('es-CO',{dateStyle:'medium',timeStyle:'short',timeZone:'America/Bogota'}).format(new Date(v));}catch{return v||'No consta';}};
function findRegion(r){
 // Use explicit original radar labels only. Do not infer geography from
 // a Colombian applicant's eligibility or from an organisation's name.
 const txt=[r.fields.Clave,r.fields.Proyecto].filter(Boolean).join(' ');
 const matches=[...txt.matchAll(/(?:^|[^a-z0-9])radar[\s_-]*([1-6])(?!\d)/gi)].map(m=>Number(m[1]));
 const unique=[...new Set(matches)];return unique.length===1?REGIONS[unique[0]-1][0]:'unknown';
}
export function classify(r){
 const status=r.fields[r.source==='opportunity'?'Estado':'Estado documentado']||'Sin estado';
 if(r.source==='historical'){
  if(/bloquead|rebotad/i.test(status))return 'red';
  if(/no elegible|archivo|histórico|histÓrico|revalidar/i.test(status))return 'gray';
  if(/no enviada|no enviado|borrador|identificada|estudio|ruta futura/i.test(status))return 'blue';
  // Historical status remains reported, never promotes itself to verified receipt.
  if(/consulta|respuesta|postulaci|formulario|confirmad|radicado/i.test(status))return 'yellow';
  return 'gray';
 }
 if(status==='Bloqueada')return 'red';
 if(status==='Postulación enviada con acuse')return 'green';
 if(['Consulta enviada','Pendiente respuesta','Respuesta recibida'].includes(status))return 'yellow';
 if(['Identificada','Verificando requisitos','Requiere autorización'].includes(status))return 'blue';
 return 'gray';
}
export async function validateSnapshot(s){
 if(!s||s.format!=='sjm-radar-dossiers-v1'||s.source!=='Airtable'||typeof s.capturedAt!=='string'||!Number.isFinite(Date.parse(s.capturedAt))||!Array.isArray(s.records)||s.records.length>15000||!/^[a-f0-9]{64}$/.test(s.sha256||''))throw Error('El archivo no es una copia válida de Radar Mundial.');
 let opp=0,hist=0;const ids=new Set(),keys=new Set();
 for(const r of s.records){
  if(!r||!Object.hasOwn(FIELDS,r.source)||typeof r.id!=='string'||!/^rec[A-Za-z0-9]{14}$/.test(r.id)||!r.fields||typeof r.fields!=='object'||Object.keys(r.fields).length!==FIELDS[r.source].length||FIELDS[r.source].some(f=>typeof r.fields[f]!=='string'||r.fields[f].length>200000)||typeof r.created!=='string')throw Error('Hay una ficha con datos incompatibles.');
  const id=r.source+':'+r.id;if(ids.has(id))throw Error('La copia contiene un ID duplicado.');ids.add(id);
  if(r.source==='opportunity')opp++;else hist++;
  const sourceKey=r.fields[r.source==='opportunity'?'Clave':'ID histórico'];if(sourceKey){const k=r.source+':'+sourceKey;if(keys.has(k))throw Error('La copia contiene una clave original repetida.');keys.add(k);}
 }
 if(s.opportunities!==opp||s.historical!==hist)throw Error('No coinciden los conteos de fichas.');
 const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(s.records)))),x=>x.toString(16).padStart(2,'0')).join('');
 if(digest!==s.sha256)throw Error('La huella de la copia no coincide. No se cargaron datos.');
 return s;
}
export function amountText(r){
 const f=r.fields;
 if(r.source==='historical'&&(f['Apoyo o monto']||'').trim())return f['Apoyo o monto'].trim();
 // These are citations only, never amounts received, income or approvals.
 const texts=[f['Convocatoria o trabajo'],f['Requisitos y alertas']].filter(Boolean);
 const currency=/(?:USD|COP|EUR|GBP|AUD|CAD|MXN|CHF|BRL|SGD|AED|JPY|NZD|US\$|A\$|€|£)\s*\d[\d.,]*(?:\s*(?:mil|millones?|million|k))?|\d[\d.,]*\s*(?:USD|COP|EUR|GBP|AUD|CAD|MXN|CHF|BRL|SGD|AED|JPY|NZD)/gi;
 const found=[...new Set(texts.flatMap(t=>[...t.matchAll(currency)].map(m=>m[0].trim())))];
 if(found.length===1)return found[0]+' · valor citado; ver condiciones';
 if(found.length>1)return found.slice(0,3).join(' / ')+' · valores citados; ver condiciones';
 return 'No consta monto';
}
function concise(v,max){const t=String(v||'').trim().replace(/\s+/g,' ');if(!t)return 'No consta';if(t.length<=max)return t;const clipped=t.slice(0,max),i=clipped.lastIndexOf(' ');return (i>max*.65?clipped.slice(0,i):clipped)+'…';}
export function toCard(r){
 const f=r.fields,historical=r.source==='historical';
 return {raw:r,id:r.id,source:r.source,entity:f[historical?'Entidad o programa':'Entidad']||'Entidad sin nombre',title:f[historical?'Tipo':'Convocatoria o trabajo']||f.Proyecto||'Expediente',amount:amountText(r),key:f[historical?'ID histórico':'Clave']||r.id,state:f[historical?'Estado documentado':'Estado']||'Sin estado',region:findRegion(r),group:classify(r),front:f[historical?'Proyecto':'Frente']||'Sin frente',review:f[historical?'Novedad verificada':'Última revisión']||'',deadline:f['Fecha límite']||'',next:f[historical?'Siguiente acción':'Acción siguiente']||'',evidence:f[historical?'Prueba o gestión':'Prueba o referencia']||'',country:historical?f['País y alcance']||'No consta':'No hay un campo de país en esta tabla'};
}
export function filterCards(cards,{source='opportunity',region='all',front='all',query=''}={}){
 const q=query.trim().toLocaleLowerCase('es');
 return cards.filter(c=>c.source===source&&(region==='all'||c.region===region)&&(front==='all'||c.front===front)&&(!q||[c.entity,c.title,c.key,c.state,c.front,c.country,c.next,c.evidence,c.raw.fields.Proyecto].join(' ').toLocaleLowerCase('es').includes(q)));
}
// Archive is deliberately absent from the operational list; explicit Archive remains searchable.
export function visibleGroupCards(cards,group='all',source='opportunity'){
 return cards.filter(c=>group==='all'?(source==='historical'||c.group!=='gray'):c.group===group);
}
const dbName='sjm.ia360.radar.dossiers.v1';
function openDB(){return new Promise((resolve,reject)=>{const req=indexedDB.open(dbName,1);req.onupgradeneeded=()=>req.result.createObjectStore('snapshots');req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);req.onblocked=()=>reject(Error('Almacenamiento bloqueado'));});}
async function loadSaved(){const db=await openDB();try{return await new Promise((resolve,reject)=>{const tx=db.transaction('snapshots','readonly'),req=tx.objectStore('snapshots').get('current');req.onsuccess=()=>resolve(req.result||null);req.onerror=()=>reject(req.error);});}finally{db.close();}}
async function saveSnapshot(s){const db=await openDB();try{await new Promise((resolve,reject)=>{const tx=db.transaction('snapshots','readwrite');tx.objectStore('snapshots').put(s,'current');tx.oncomplete=resolve;tx.onabort=()=>reject(tx.error||Error('No guardado'));tx.onerror=()=>reject(tx.error);});}finally{db.close();}}
export function mountDossiers(doc=document){
 const $=id=>doc.getElementById(id),root=$('radar-dossiers');if(!root||root.dataset.mounted)return;root.dataset.mounted='1';
 const state={snapshot:null,cards:[],source:'opportunity',region:'all',front:'all',query:'',group:'all',page:0,list:false,loading:false};
 const n=(tag,txt,cls)=>{const node=doc.createElement(tag);if(txt!==undefined)node.textContent=txt;if(cls)node.className=cls;return node;};
 const button=(label,fn,cls)=>{const b=n('button',label,cls);b.type='button';b.addEventListener('click',fn);return b;};
 const notice=(msg,kind='')=>{$('dossier-status').textContent=msg;$('dossier-status').dataset.kind=kind;};
 const updateSelect=()=>{const f=$('dossier-front');f.replaceChildren(n('option','Todos los frentes / proyectos'));f.firstChild.value='all';for(const name of [...new Set(state.cards.filter(x=>x.source===state.source).map(x=>x.front))].sort((a,b)=>a.localeCompare(b,'es'))){const opt=n('option',name);opt.value=name;f.append(opt);}f.value=state.front;};
 const selectSource=source=>{state.source=source;state.front='all';state.group='all';state.page=0;state.region='all';$('dossier-region').value='all';updateSelect();render();};
 function showDetail(card){
  const dialog=$('dossier-detail');$('dossier-detail-title').textContent=card.entity;$('dossier-detail-state').textContent=card.state+' · '+(card.source==='historical'?'Histórico, no revalidado':'Estado registrado en Airtable; no comprobación nueva');$('dossier-detail-state').dataset.group=card.group;
  const content=$('dossier-detail-fields');content.replaceChildren();for(const [name,value] of Object.entries(card.raw.fields)){if(!value)continue;const term=n('dt',name),description=n('dd',value);content.append(term,description);}
  $('dossier-detail-original').href='https://airtable.com/'+SOURCES[card.source].join('/')+'/'+card.id;dialog.showModal();
 }
 const news=mountRadarNews({doc,showDetail:r=>showDetail(toCard(r))});
 function card(c){
  const a=n('article',undefined,'dossier-card');a.dataset.group=c.group;
  const h=n('div',undefined,'dossier-card-head');h.append(n('span',undefined,'dossier-dot'),n('h3',c.entity));a.append(h);
  const dl=n('dl',undefined,'dossier-brief');
  const add=(name,value,max,cls='')=>{const row=n('div',undefined,'dossier-brief-row');row.append(n('dt',name),n('dd',concise(value,max),cls));dl.append(row);};
  add('Qué pide / ofrece',c.title,135);
  add('Cuánto',c.amount,120);
  add('En qué estamos',c.state,145,'dossier-state-inline');
  add('Qué falta',c.next,170);
  a.append(dl,button('Ver detalle y prueba',()=>showDetail(c),'dossier-open'));return a;
 }
 function ball(label,count,selected,fn,group='all',small=''){
  const b=button('',fn,'dossier-ball');b.dataset.group=group;b.setAttribute('aria-pressed',String(selected));b.setAttribute('aria-label',label+' · '+fmt.format(count));const orb=n('span',undefined,'dossier-orb');if(small)orb.append(n('span',small,'dossier-orb-code'));orb.append(n('strong',fmt.format(count)));b.append(orb,n('span',label,'dossier-ball-label'));return b;
 }
 function render(){
  const s=state.snapshot,has=!!s;
  $('dossier-filters').hidden=!has;$('dossier-results').hidden=!has;$('dossier-empty').hidden=has;
  $('dossier-opportunities').textContent=has?'Sin archivar · '+fmt.format(visibleGroupCards(state.cards.filter(c=>c.source==='opportunity')).length):'Oportunidades';
  $('dossier-historical').textContent=has?'Históricos · '+fmt.format(s.historical):'Históricos';
  $('dossier-opportunities').setAttribute('aria-pressed',String(state.source==='opportunity'));$('dossier-historical').setAttribute('aria-pressed',String(state.source==='historical'));
  if(!has)return;
  $('dossier-capture').textContent='Copia del '+formatDate(s.capturedAt)+' · lectura local';$('dossier-import').textContent='Actualizar copia';
  const regions=$('dossier-regions'),rs=regions.scrollLeft;regions.replaceChildren();
  const regionItems=visibleGroupCards(filterCards(state.cards,{...state,region:'all'}),state.group,state.source);
  const shortNames={all:'Mundo',LAT:'Latinoamérica',NAM:'EE. UU. / Canadá',EUR:'Europa',MENA:'Oriente Medio',APAC:'Asia / Oceanía',AFR:'África',unknown:'Sin región'};
  for(const [r,fullName] of [['all','Todas las regiones'],...REGIONS]){
   const num=r==='all'?regionItems.length:regionItems.filter(x=>x.region===r).length;
   const b=ball(shortNames[r],num,state.region===r,()=>{state.region=r;state.page=0;$('dossier-region').value=r;render();},'region',r==='all'?'◎':r==='unknown'?'?':r);
   b.title=fullName;regions.append(b);
  }
  regions.scrollLeft=rs;
  const items=filterCards(state.cards,state),groups=$('dossier-groups'),gs=groups.scrollLeft;groups.replaceChildren();
  for(const [g,name] of [['all',state.source==='historical'?'Todos los históricos':'Sin archivar'],...GROUPS]){
   const num=visibleGroupCards(items,g,state.source).length;groups.append(ball(name,num,state.group===g,()=>{state.group=g;state.page=0;render();},g));
  }
  groups.scrollLeft=gs;
  const matched=visibleGroupCards(items,state.group,state.source).sort((a,b)=>b.raw.created.localeCompare(a.raw.created));
  const pageSize=12,pages=Math.max(1,Math.ceil(matched.length/pageSize));state.page=Math.min(state.page,pages-1);
  const rail=$('dossier-rail');rail.dataset.layout=state.list?'list':'swipe';rail.replaceChildren();
  for(const c of matched.slice(state.page*pageSize,(state.page+1)*pageSize))rail.append(card(c));
  if(!matched.length)rail.append(n('p','No hay fichas con estos filtros.','dossier-small'));
  rail.scrollTo({left:0,top:0,behavior:'instant'});
  $('dossier-page').textContent=matched.length?fmt.format(state.page*pageSize+1)+'–'+fmt.format(Math.min((state.page+1)*pageSize,matched.length))+' de '+fmt.format(matched.length):'0 fichas';
  $('dossier-prev-page').disabled=state.page===0;$('dossier-next-page').disabled=state.page>=pages-1;
  $('dossier-layout').textContent=state.list?'Ver tarjetas laterales':'Ver lista vertical';
  $('dossier-prev-card').hidden=state.list;$('dossier-next-card').hidden=state.list;
 }
 function useSnapshot(s){news?.update(s).catch(()=>{$('radar-news-status').textContent='No se pudieron verificar las referencias locales.';});state.snapshot=s;state.cards=s.records.map(toCard);state.page=0;state.group='all';state.region='all';state.front='all';state.query='';$('dossier-region').value='all';$('dossier-query').value='';updateSelect();render();}
 for(const [v,label] of REGIONS){const o=n('option',label);o.value=v;$('dossier-region').append(o);}
 $('dossier-source-link').href='https://airtable.com/'+SOURCES.opportunity.join('/');
 $('dossier-history-link').href='https://airtable.com/'+SOURCES.historical.join('/');
 $('dossier-opportunities').addEventListener('click',()=>selectSource('opportunity'));$('dossier-historical').addEventListener('click',()=>selectSource('historical'));
 $('dossier-region').addEventListener('change',()=>{state.region=$('dossier-region').value;state.page=0;render();});
 $('dossier-front').addEventListener('change',()=>{state.front=$('dossier-front').value;state.page=0;render();});
 $('dossier-query').addEventListener('input',()=>{state.query=$('dossier-query').value;state.page=0;render();});
 $('dossier-prev-page').addEventListener('click',()=>{state.page--;render();});$('dossier-next-page').addEventListener('click',()=>{state.page++;render();});
 $('dossier-layout').addEventListener('click',()=>{state.list=!state.list;render();});
 const scroll=dir=>{const rail=$('dossier-rail');const c=rail.querySelector('.dossier-card');rail.scrollBy({left:dir*((c?.getBoundingClientRect().width||rail.clientWidth)+12),behavior:doc.documentElement.dataset.motion==='off'?'instant':'smooth'});};
 $('dossier-prev-card').addEventListener('click',()=>scroll(-1));$('dossier-next-card').addEventListener('click',()=>scroll(1));
 $('dossier-close-detail').addEventListener('click',()=>$('dossier-detail').close());
 $('dossier-import').addEventListener('click',()=>$('dossier-file').click());
 $('dossier-file').addEventListener('change',async e=>{
  const file=e.target.files?.[0];if(!file||state.loading)return;state.loading=true;$('dossier-import').disabled=true;
  try{
   if(file.size>20_000_000)throw Error('El archivo supera 20 MB. No se modificó la copia existente.');
   notice('Comprobando la identidad y huella de las fichas…');
   const s=await validateSnapshot(JSON.parse(await file.text()));
   if(state.snapshot&&s.sha256===state.snapshot.sha256){notice('Esta copia ya está cargada; no se duplicaron fichas.','ok');return;}
   if(state.snapshot&&Date.parse(s.capturedAt)<Date.parse(state.snapshot.capturedAt))throw Error('La copia es anterior a la que ya está cargada. No se reemplazó.');
   await saveSnapshot(s);useSnapshot(s);notice(fmt.format(s.opportunities)+' oportunidades y '+fmt.format(s.historical)+' históricos guardados en este dispositivo.','ok');
  }catch(err){notice(err?.message||'No se pudo guardar la copia.','error');}
  finally{state.loading=false;$('dossier-import').disabled=false;e.target.value='';}
 });
 let comfort='soft';try{if(localStorage.getItem('sjm.ia360.radar.comfort')==='theme')comfort='theme';}catch{}
 function applyComfort(){doc.documentElement.dataset.radarComfort=comfort;const b=$('radar-comfort');b.setAttribute('aria-pressed',String(comfort==='soft'));b.textContent=comfort==='soft'?'◐ Descanso visual':'◐ Tema original';try{localStorage.setItem('sjm.ia360.radar.comfort',comfort);}catch{}}
 $('radar-comfort').addEventListener('click',()=>{comfort=comfort==='soft'?'theme':'soft';applyComfort();});applyComfort();
 render();
 loadSaved().then(async s=>{if(s){await validateSnapshot(s);if(!state.loading&&!state.snapshot){useSnapshot(s);notice('Copia local recuperada.','ok');}}}).catch(()=>notice('No se pudo recuperar la copia. Importa el archivo privado de nuevo.','error'));
}
if(typeof document!=='undefined'){if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>mountDossiers());else mountDossiers();}
