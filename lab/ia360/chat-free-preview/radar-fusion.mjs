/** Radar Mundial, native IA360 navigation layer. Uses the verified 11 Dec
 * catalog and existing read-only endpoint. No external command submission.
 * Reports/drafts explicitly saved by the operator are browser-local only. */
const regions=[
 ['LAT','América Latina y Caribe',[9,1,11,null,null,null,17]],
 ['NAM','Estados Unidos y Canadá',[8,7,null,13,null,null,2]],
 ['EUR','Europa y Eurasia europea',[3,10,12,null,14,16,null]],
 ['MENA','Oriente Medio y Norte de África',[4,null,null,15,null,null,18]],
 ['APAC','Asia y Oceanía',[5,null,null,null,null,null,null]],
 ['AFR','África subsahariana',[6,null,null,null,null,null,null]]
];
const lanes=['Empleo y contratos','Clientes de entrenamiento','Donación de tecnología','Subvenciones y premios','Patrocinios','Incubación y mentoría','Alianzas, universidades y gobierno'];
export const catalog=Object.freeze(regions.flatMap(([prefix,region,legacy])=>lanes.map((lane,i)=>Object.freeze({code:prefix+'-'+String(i+1).padStart(2,'0'),prefix,region,lane,legacy:legacy[i]}))));
const allCodes=new Set(catalog.map(x=>x.code));
const categories=new Set(['general','news','important','urgent','applications','activity']);
const labels={general:'Informe general',news:'Buenas noticias',important:'Gestiones importantes',urgent:'Urgentes',applications:'Candidaturas y respuestas',activity:'Actividad'};
const bogotaDate=d=>{const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Bogota',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(d));const get=k=>parts.find(x=>x.type===k).value;return get('year')+'-'+get('month')+'-'+get('day');};
const clean=(v,max)=>typeof v==='string'?v.trim().slice(0,max):'';
export function scopeCodes(mode,chosen=[]){
 if(mode==='all')return catalog.map(x=>x.code);
 if(mode==='existing')return catalog.filter(x=>x.legacy!==null).map(x=>x.code);
 if(typeof mode==='string'&&mode.startsWith('region:'))return catalog.filter(x=>x.prefix===mode.slice(7)).map(x=>x.code);
 if(mode==='selected')return catalog.filter(x=>chosen.includes(x.code)).map(x=>x.code);
 return [];
}
export function makeCommand(instruction,mode,chosen,now=new Date().toISOString()){
 const text=clean(instruction,12000),codes=scopeCodes(mode,chosen);
 if(!text||!codes.length)throw Error('Completa la instrucción y selecciona el alcance.');
 return {kind:'command_draft',id:crypto.randomUUID(),createdAt:now,scope:mode,codes,instruction:text,state:'draft_not_sent'};
}
export function makeReport(raw,now=new Date().toISOString()){
 const title=clean(raw.title,160),body=clean(raw.body,100000),category=categories.has(raw.category)?raw.category:'general';
 const date=typeof raw.date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(raw.date)&&Number.isFinite(Date.parse(raw.date))?raw.date:bogotaDate(now);
 if(!title||!body)throw Error('Escribe un título y el contenido del informe.');
 return {kind:'report',id:crypto.randomUUID(),createdAt:now,date,title,body,category,source:clean(raw.source,500),state:'operator_record_not_verified'};
}
export function sameRecord(a,b){
 if(a.kind!==b.kind)return false;
 return a.kind==='report'?a.title===b.title&&a.body===b.body&&a.date===b.date&&a.category===b.category&&a.source===b.source:
 a.instruction===b.instruction&&a.scope===b.scope&&JSON.stringify(a.codes)===JSON.stringify(b.codes);
}
export function addRecord(records,record){const existing=records.find(x=>sameRecord(x,record));return existing?{records,record:existing,duplicate:true}:{records:[record,...records],record,duplicate:false};}
export function validRecord(x){
 if(!x||typeof x!=='object'||!['report','command_draft'].includes(x.kind)||typeof x.id!=='string'||!/^[a-zA-Z0-9-]{1,80}$/.test(x.id)||!Number.isFinite(Date.parse(x.createdAt)))return false;
 if(x.kind==='report')return x.state==='operator_record_not_verified'&&categories.has(x.category)&&typeof x.title==='string'&&x.title.length>0&&x.title.length<=160&&typeof x.body==='string'&&x.body.length>0&&x.body.length<=100000&&typeof x.date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x.date)&&Number.isFinite(Date.parse(x.date))&&typeof x.source==='string'&&x.source.length<=500;
 return x.state==='draft_not_sent'&&typeof x.instruction==='string'&&x.instruction.length>0&&x.instruction.length<=12000&&typeof x.scope==='string'&&Array.isArray(x.codes)&&x.codes.length>0&&x.codes.length<=42&&x.codes.every(c=>allCodes.has(c))&&new Set(x.codes).size===x.codes.length&&JSON.stringify(x.codes)===JSON.stringify(scopeCodes(x.scope,x.codes));
}
const statusNames=new Set(['Archivada','Bloqueada','Consulta enviada','Identificada','No elegible','Pendiente respuesta','Postulación enviada con acuse','Requiere autorización','Respuesta recibida','Verificando requisitos']);
const isInt=x=>Number.isSafeInteger(x)&&x>=0;
// One bounded retry only for a read-only 503; Render Free may be starting.
export function waitForReader(ms,signal){
 return new Promise((resolve,reject)=>{
  if(signal?.aborted){reject(signal.reason);return;}
  const abort=()=>{clearTimeout(timer);signal?.removeEventListener('abort',abort);reject(signal.reason);};
  const timer=setTimeout(()=>{signal?.removeEventListener('abort',abort);resolve();},ms);
  signal?.addEventListener('abort',abort,{once:true});
 });
}
export async function fetchRadarSummary({fetcher=globalThis.fetch,signal,wait=waitForReader,onRetry=()=>{}}={}){
 const request=()=>fetcher('/api/radar-aggregate',{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',headers:{Accept:'application/json'},signal});
 signal?.throwIfAborted();
 let r=await request();
 if(r.status!==503)return r;
 try{await r.body?.cancel();}catch{}
 signal?.throwIfAborted();
 onRetry();
 await wait(2500,signal);
 signal?.throwIfAborted();
 return request();
}
export async function readSnapshot(payload, now=Date.now()){
 const s=payload?.summary;
 if(payload?.state!=='complete'||!/^[a-f0-9]{64}$/.test(payload?.snapshot_sha256||'')||!s||s.schema!==1||s.source!=='Airtable'||s.scope!=='aggregate_only'||s.individual_receipts_verified!==false||s.dispatchAuthorized!==false||!isInt(s.historical_records)||!isInt(s.opportunities_total)||!Array.isArray(s.opportunity_statuses)||s.opportunity_statuses.length>statusNames.size)throw Error('INVALID_SUMMARY');
 const time=Date.parse(payload.captured_at);if(!Number.isFinite(time)||time>now+300000)throw Error('INVALID_DATE');
 const statuses=new Set();let total=0;
 for(const i of s.opportunity_statuses){if(!statusNames.has(i?.status)||statuses.has(i.status)||!isInt(i.count))throw Error('INVALID_STATUS');statuses.add(i.status);total+=i.count;}
 if(total!==s.opportunities_total)throw Error('INVALID_TOTAL');
 const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(s)))),v=>v.toString(16).padStart(2,'0')).join('');
 if(digest!==payload.snapshot_sha256)throw Error('INVALID_DIGEST');
 return {summary:s,date:payload.captured_at,digest,stale:now-time>86400000};
}
const dateDisplay=d=>{try{return new Intl.DateTimeFormat('es-CO',{dateStyle:'medium',timeStyle:'short',timeZone:'America/Bogota'}).format(new Date(d));}catch{return d;}};
export function mountRadar(doc=document){
 const $=id=>doc.getElementById(id);if(!$('radar-workspace')||$('radar-workspace').dataset.mounted)return;
 $('radar-workspace').dataset.mounted='1';
 const key='sjm.ia360.radar.operator.v1';
 let records=[],draft=null,view='commands',selected=new Set(),pending=false,summary=null,queryResult=null,storageOK=true,openReport=null,controller=null;
 try{const prev=JSON.parse(localStorage.getItem(key)||'[]');if(Array.isArray(prev))records=prev.filter(validRecord).slice(0,500);}catch{storageOK=false;}
 const node=(tag,text,cls)=>{const e=doc.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
 const button=(text,fn,cls='')=>{const b=node('button',text,cls);b.type='button';b.addEventListener('click',fn);return b;};
 const info=(text,kind='')=>{$('radar-notice').textContent=text;$('radar-notice').dataset.kind=kind;};
 function persist(next){if(!storageOK)throw Error('El almacenamiento local no está disponible.');if(next.length>500)throw Error('Hay 500 registros locales; exporta un respaldo antes de añadir más.');try{localStorage.setItem(key,JSON.stringify(next));records=next;}catch{throw Error('No hay espacio local suficiente. Exporta los informes; no se confirmó el guardado.');}}
 function save(record){const result=addRecord(records,record);if(!result.duplicate)persist(result.records);renderHistory();return result;}
 function closeDrawer(){doc.dispatchEvent(new CustomEvent('sjm-radar-close-menu'));}
 function display(viewName){
  if(!['commands','news','important','urgent','reports','catalog','applications','activity','summary'].includes(viewName))return;
  view=viewName;openReport=null;
  doc.querySelectorAll('[data-radar-view]').forEach(b=>b.setAttribute('aria-current',String(b.dataset.radarView===viewName)));
  doc.querySelectorAll('[data-radar-pane]').forEach(p=>p.hidden=p.dataset.radarPane!==viewName&&!(p.dataset.radarPane==='records'&&['important','urgent','reports','activity'].includes(viewName)));
  const title={commands:'Comandos',news:'Buenas noticias',important:'Gestiones importantes',urgent:'Urgentes',reports:'Informes',catalog:'Mapa de los 42 radares',applications:'Inicio',activity:'Actividad y comandos',summary:'Resumen'}[viewName];
  $('radar-active-title').textContent=title;
  if(['important','urgent','reports','activity'].includes(viewName))renderRecords();
  if($('radar-manage'))$('radar-manage').open=false;
  if(viewName==='catalog')renderCatalog();
  if(viewName==='summary')renderSummary();
  info('');closeDrawer();$('radar-workspace').scrollTo({top:0,behavior:'instant'});
 }
 function renderHistory(){
  const list=$('radar-history-list'),q=$('radar-history-search').value.toLocaleLowerCase('es');list.replaceChildren();
  const entries=records.filter(r=>r.kind==='report'&&(!q||(r.title+' '+r.body+' '+r.source).toLocaleLowerCase('es').includes(q))).sort((a,b)=>b.date.localeCompare(a.date)||b.createdAt.localeCompare(a.createdAt));
  $('radar-record-count').textContent=String(records.filter(x=>x.kind==='report').length)+' informes locales';
  if(!entries.length){list.append(node('p',q?'Sin coincidencias.':'Aún no hay informes guardados.','radar-empty'));return;}
  let date='';for(const r of entries){if(r.date!==date){date=r.date;list.append(node('h3',date,'radar-date'));}const b=button(r.title,()=>showReport(r.id),'radar-history-item');b.title=r.title;b.setAttribute('aria-label','Abrir informe: '+r.title);list.append(b);}
 }
 function showReport(id){
  const r=records.find(x=>x.kind==='report'&&x.id===id);if(!r)return;
  const detailView=['important','urgent'].includes(view)?view:(['important','urgent'].includes(r.category)?r.category:'reports');display(detailView);openReport=id;
  const detail=$('radar-record-detail');detail.replaceChildren(node('h2',r.title),node('p',r.date+' · '+labels[r.category]+' · Registro local no verificado','radar-meta'),node('div',r.body,'radar-report-body'));
  if(r.source)detail.append(node('p','Fuente indicada: '+r.source,'radar-meta'));
  detail.append(button('Volver',()=>{openReport=null;renderRecords();}));detail.hidden=false;$('radar-record-list').hidden=true;$('radar-report-tools').hidden=false;
  closeDrawer();
 }
 function renderRecords(){
  const query=$('radar-record-search').value.toLocaleLowerCase('es');
  const filtered=records.filter(r=>{
   if(view==='activity')return r.kind==='command_draft';
   if(r.kind!=='report'||(view!=='reports'&&r.category!==view))return false;
   return !query||(r.title+' '+r.body+' '+r.source).toLocaleLowerCase('es').includes(query);
  }).sort((a,b)=>b.createdAt.localeCompare(a.createdAt));
  $('radar-record-detail').hidden=true;$('radar-record-list').hidden=false;$('radar-report-tools').hidden=view==='activity';
  $('radar-record-description').textContent=view==='news'?'Avances registrados con su fuente. Una respuesta no equivale a una aprobación, contrato, pago ni entrega.':view==='urgent'?'Novedades urgentes. Comprueba el vencimiento y vigencia antes de actuar.':view==='important'?'Gestiones, respuestas y pendientes registrados.':view==='applications'?'Registro de postulaciones y respuestas; solo un acuse real demuestra un envío.':view==='activity'?'Borradores de comandos locales; no son órdenes admitidas por el ejecutor.':'Historial local, ordenado por fecha.';
  const list=$('radar-record-list');list.replaceChildren();
  if(!filtered.length){list.append(node('div',view==='activity'?'No hay comandos guardados.':'No hay novedades guardadas en esta sección.','radar-empty-card'));return;}
  for(const r of filtered){
   const card=node('article',undefined,'radar-record-card');card.append(node('h3',r.kind==='report'?r.title:r.instruction.slice(0,100)),node('p',r.kind==='report'?r.date+' · '+labels[r.category]+' · Registro manual':dateDisplay(r.createdAt)+' · '+r.codes.length+' destinos · Borrador no enviado','radar-meta'));
   if(r.kind==='report'){card.append(node('p',r.body.slice(0,200)),button('Abrir informe',()=>showReport(r.id)));}
   else {card.append(node('p',r.instruction),button('Copiar instrucción',()=>copyCommand(r)),button('Ver alcance',()=>{display('commands');draft=r;renderDraft();}));}
   list.append(card);
  }
 }
 function renderCatalog(){
  const grid=$('radar-catalog-list');grid.replaceChildren();
  for(const [prefix,region] of regions){
   const section=node('section',undefined,'radar-region-card');section.append(node('h3',region));const row=node('div',undefined,'radar-region-actions');
   row.append(button('Seleccionar región',()=>{display('commands');$('radar-scope').value='region:'+prefix;updateScope();}));section.append(row);
   for(const item of catalog.filter(x=>x.prefix===prefix)){
    const card=node('div',undefined,'radar-slot');
    card.append(node('strong',item.code+' · '+item.lane),node('span',item.legacy?'Radar '+String(item.legacy).padStart(2,'0')+' · vinculación previa':'Sin vinculación comprobada','radar-meta'));
    const b=button('Preparar comando',()=>{selected=new Set([item.code]);display('commands');$('radar-scope').value='selected';updateScope();});card.append(b);section.append(card);
   }grid.append(section);
  }
 }
 function updateScope(){
  const mode=$('radar-scope').value,codes=scopeCodes(mode,[...selected]);$('radar-scope-count').textContent=codes.length+' destinos seleccionados';
  $('radar-select-list').hidden=mode!=='selected';
  $('radar-scope-help').textContent=mode==='all'?'Incluye las 42 posiciones del catálogo. No significa que todas estén operativas.':mode==='existing'?'18 vinculaciones recuperadas del catálogo anterior; actividad actual no confirmada.':'Selecciona el alcance exacto; no se envían mensajes ni se cambian horarios.';
  $('radar-select-list').querySelectorAll('input').forEach(c=>c.checked=selected.has(c.value));
  draft=null;$('radar-command-preview').hidden=true;
 }
 for(const [prefix,region] of regions){const o=node('option',region);o.value='region:'+prefix;$('radar-scope').append(o);}
 for(const item of catalog){
  const label=node('label',undefined,'radar-scope-option'),c=node('input');c.type='checkbox';c.value=item.code;c.addEventListener('change',()=>{if(c.checked)selected.add(c.value);else selected.delete(c.value);updateScope();});label.append(c,node('span',item.code+' · '+item.lane));$('radar-select-list').append(label);
 }
 $('radar-scope').addEventListener('change',updateScope);$('radar-instruction').addEventListener('input',()=>{draft=null;$('radar-command-preview').hidden=true;});
 function renderDraft(){
  if(!draft)return;
  const preview=$('radar-command-preview');preview.hidden=false;$('radar-draft-text').textContent=draft.instruction;$('radar-draft-scope').textContent=draft.codes.length+' destinos · '+draft.codes.join(', ');
 }
 $('radar-command-form').addEventListener('submit',event=>{
  event.preventDefault();
  try{draft=makeCommand($('radar-instruction').value,$('radar-scope').value,[...selected]);renderDraft();info('Instrucción preparada. Revísala y guárdala como borrador. No se ha enviado a ningún chat.');}catch(e){info(e.message,'error');}
 });
 $('radar-save-command').addEventListener('click',()=>{
  if(!draft)return;try{const result=save(draft);draft=result.record;renderDraft();info(result.duplicate?'Este borrador ya estaba guardado.':'Borrador guardado en este navegador. No se envió.','ok');}catch(e){info(e.message,'error');}
 });
 async function copyCommand(r){if(!r)return;const text='RADAR MUNDIAL · Instrucción preparada\nAlcance: '+r.codes.join(', ')+'\n'+r.instruction+'\nEstado: borrador no enviado; verificar permisos, vigencia y duplicados; $0 COP.';try{await navigator.clipboard.writeText(text);info('Instrucción copiada. Pégala únicamente en el panel autorizado.','ok');}catch{info('No se pudo copiar. Selecciona el texto de la instrucción y cópialo manualmente.','error');}}
 $('radar-copy-command').addEventListener('click',()=>copyCommand(draft));
 function renderSummary(){
  const pane=$('radar-summary-result');pane.replaceChildren();
  if(!summary){pane.append(node('p',queryResult||'Todavía no se ha consultado el resumen privado.','radar-meta'));return;}
  const s=summary.summary,fmt=new Intl.NumberFormat('es-CO'),metrics=node('div',undefined,'radar-metrics');
  for(const [label,value] of [['Oportunidades registradas',s.opportunities_total],['Expedientes históricos separados',s.historical_records]]){const box=node('article',undefined,'radar-metric');box.append(node('strong',fmt.format(value)),node('span',label));metrics.append(box);}pane.append(metrics,node('p','Copia del '+dateDisplay(summary.date)+(summary.stale?' · Tiene más de 24 horas.':''),'radar-meta'));
  for(const item of s.opportunity_statuses){const row=node('div',undefined,'radar-summary-row');row.append(node('span',item.status),node('strong',fmt.format(item.count)));pane.append(row);}
  pane.append(node('p','Resumen agregado, no expedientes individuales. Los acuses individuales no están verificados y esta respuesta no representa una consulta nueva a Airtable.','radar-meta'));
 }
 async function consult(){
  if(pending)return;display('summary');pending=true;summary=null;queryResult='Consultando el lector autorizado…';renderSummary();$('radar-consult-summary').disabled=true;$('radar-consult-command').disabled=true;
  controller=new AbortController();const timer=setTimeout(()=>controller.abort(),35000);
  try{
   const r=await fetchRadarSummary({signal:controller.signal,onRetry:()=>{queryResult='El lector puede estar iniciando. Reintentando una sola consulta…';renderSummary();}});
   if(r.status===401||r.status===403){queryResult='Esta vista no tiene autorización para leer el resumen privado. No se guardaron datos ni se enviaron órdenes.';return;}
   if(r.status===503){queryResult='El lector aún no está disponible. Intente consultar más tarde. No se muestran datos antiguos.';return;}
   if(!r.ok||!r.headers.get('content-type')?.includes('application/json'))throw Error('UNAVAILABLE');
   const raw=await r.text();if(raw.length>20000)throw Error('TOO_LARGE');summary=await readSnapshot(JSON.parse(raw));queryResult=null;
  }catch{summary=null;queryResult='El resumen no pudo verificarse. No se muestran cifras anteriores ni se guardan resultados.';}
  finally{clearTimeout(timer);pending=false;controller=null;$('radar-consult-summary').disabled=false;$('radar-consult-command').disabled=false;renderSummary();}
 }
 $('radar-consult-summary').addEventListener('click',consult);$('radar-consult-command').addEventListener('click',()=>{
  const command=$('radar-instruction').value.toLocaleLowerCase('es');
  if(command.includes('mapa')&&command.includes('42'))display('catalog');else consult();
 });
 function openReportForm(){closeDrawer();const dialog=$('radar-report-dialog');$('radar-report-title').value='';$('radar-report-body').value='';$('radar-report-source').value='';$('radar-report-date').value=bogotaDate(new Date());$('radar-report-category').value=categories.has(view)?view:'general';$('radar-report-error').textContent='';dialog.showModal();}
 $('radar-register-report').addEventListener('click',openReportForm);$('radar-register-side').addEventListener('click',openReportForm);
 $('radar-close-report').addEventListener('click',()=>$('radar-report-dialog').close());
 $('radar-report-form').addEventListener('submit',e=>{
  e.preventDefault();try{
   const r=makeReport({title:$('radar-report-title').value,body:$('radar-report-body').value,source:$('radar-report-source').value,date:$('radar-report-date').value,category:$('radar-report-category').value});
   const outcome=save(r);$('radar-report-dialog').close();showReport(outcome.record.id);info(outcome.duplicate?'El informe ya estaba registrado.':'Informe registrado en este navegador. No se sincronizó a la nube.','ok');
  }catch(err){$('radar-report-error').textContent=err.message;}
 });
 $('radar-history-search').addEventListener('input',renderHistory);$('radar-record-search').addEventListener('input',()=>{openReport=null;renderRecords();});
 $('radar-export').addEventListener('click',()=>{
  const data=JSON.stringify({format:'sjm-radar-local-v1',records},null,2),url=URL.createObjectURL(new Blob([data],{type:'application/json'})),a=node('a');a.href=url;a.download='radar-informes-locales-'+new Date().toISOString().slice(0,10)+'.json';doc.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);info('Respaldo local generado.','ok');
 });
 $('radar-import-open').addEventListener('click',()=>$('radar-import').click());
 $('radar-import').addEventListener('change',async e=>{
  const f=e.target.files?.[0];if(!f)return;
  try{
   if(f.size>2_000_000)throw Error('Archivo demasiado grande (máximo 2 MB).');
   const raw=await f.text();
   if(f.name.toLowerCase().endsWith('.json')){
    const val=JSON.parse(raw);if(val?.format!=='sjm-radar-local-v1'||!Array.isArray(val.records)||val.records.length>500||!val.records.every(validRecord))throw Error('El archivo no tiene el formato de respaldo de Radar.');
    let next=records;for(const r of val.records){if(next.some(x=>x.id===r.id&&!sameRecord(x,r)))throw Error('El respaldo contiene una identidad de informe en conflicto.');next=addRecord(next,r).records;}persist(next);renderHistory();display('reports');info('Respaldo importado sin duplicar registros.','ok');
   }else{openReportForm();$('radar-report-title').value=f.name.slice(0,160);$('radar-report-body').value=raw.slice(0,100000);$('radar-report-error').textContent='Revisa el texto y pulsa Guardar informe para incorporarlo.';}
  }catch(err){info(err.message,'error');}finally{e.target.value='';}
 });
 doc.querySelectorAll('[data-radar-view]').forEach(b=>b.addEventListener('click',()=>display(b.dataset.radarView)));
 doc.addEventListener('sjm-radar-view',e=>display(e.detail));
 doc.addEventListener('sjm-radar-leave',()=>{summary=null;queryResult=null;controller?.abort();});
 renderHistory();updateScope();display('news');
}
if(typeof document!=='undefined'){if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>mountRadar());else mountRadar();}
