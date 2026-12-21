// Read-only presentation of documented receipts; never submits or revalidates an application.
const STATE='Postulación enviada con acuse';
const normalize=v=>String(v??'').normalize('NFKC').trim().replace(/\s+/g,' ').toLocaleLowerCase('es');
const digest=async v=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(v))),b=>b.toString(16).padStart(2,'0')).join('');
// A review date, import date or record-creation time is NOT the receipt time.
// Only explicit receipt timestamps with an ISO offset are eligible.
export function receiptTime(evidence){
 const m=String(evidence??'').match(/(?:acuse recibido(?: el)?|fecha(?: y hora)? (?:del|de) acuse|receipt received)\s*[:=]?\s*(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,3})?)?(?:Z|[+-]\d{2}:\d{2}))/i);
 return m&&Number.isFinite(Date.parse(m[1]))?Date.parse(m[1]):null;
}
export async function receiptFeed(records){
 const byId=new Set(),byEvidence=new Set(),rows=[];let incomplete=0;
 for(const r of records??[]){
  if(r?.source!=='opportunity'||r.fields?.Estado!==STATE)continue;
  const f=r.fields,evidence=String(f['Prueba o referencia']??'').trim();
  if(!evidence||/\b(?:sin acuse|no (?:hay|tiene|obtuvo|se obtuvo) acuse|no (?:fue|se ha) enviad[oa])\b/i.test(evidence)){incomplete++;continue;}
  const identity=await digest('opportunity:'+r.id),proof=await digest(normalize(f.Entidad)+'|'+normalize(evidence));
  if(byId.has(identity)||byEvidence.has(proof))continue;
  byId.add(identity);byEvidence.add(proof);
  rows.push({identity,proof,record:r,entity:f.Entidad||'Entidad sin nombre',title:f['Convocatoria o trabajo']||'Oportunidad',next:f['Acción siguiente']||'No consta',at:receiptTime(evidence)});
 }
 return {rows,incomplete};
}
export function reported(row,seen){return Boolean(seen[row.identity]||seen[row.proof]);}
export function selectReceipts(rows,seen,mode,now=Date.now()){
 return rows.filter(r=>mode==='all'||(mode==='new'&&!reported(r,seen))||(mode==='hour'&&r.at!==null&&r.at<=now&&r.at>=now-3600000));
}
export function appendReported(seen,rows,now=new Date().toISOString()){
 const next={...seen};for(const r of rows){if(!reported(r,next)){next[r.identity]=now;next[r.proof]=now;}}return next;
}
const fmt=new Intl.DateTimeFormat('es-CO',{timeZone:'America/Bogota',dateStyle:'medium',timeStyle:'short'});
const key='sjm.ia360.radar.reported-receipts.v1';
function readLedger(){const value=JSON.parse(localStorage.getItem(key)||'{}');if(!value||typeof value!=='object'||Array.isArray(value))throw Error('INVALID_LEDGER');return Object.fromEntries(Object.entries(value).filter(([id,at])=>/^[a-f0-9]{64}$/.test(id)&&typeof at==='string'&&Number.isFinite(Date.parse(at))));}
export function mountRadarNews({doc=document,showDetail}={}){
 const $=id=>doc.getElementById(id);if(!$('radar-news-list'))return null;
 let seen={},storageOK=true,rows=[],incomplete=0,hasSnapshot=false,mode='new',serial=0,busy=false;
 try{seen=readLedger()}catch{storageOK=false;}
 const node=(tag,text,cls)=>{const e=doc.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
 const btn=(text,fn)=>{const b=node('button',text);b.type='button';b.onclick=fn;return b;};
 const status=text=>{$('radar-news-status').textContent=text;};
 function render(){
  const filtered=selectReceipts(rows,seen,mode);
  $('radar-news-count').textContent=hasSnapshot?(rows.length+' acuses registrados con referencia · '+selectReceipts(rows,seen,'new').length+' sin reportar en este navegador'):'Aún no hay copia privada cargada.';
  $('radar-news-incomplete').textContent=incomplete?incomplete+' registros con evidencia incompleta o contradictoria requieren revisión; no se cuentan como buenas noticias.':'';
  $('radar-news-load').hidden=hasSnapshot;$('radar-news-copy').disabled=!storageOK||busy||!filtered.some(x=>!reported(x,seen));
  doc.querySelectorAll('[data-news-filter]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.newsFilter===mode)));
  const list=$('radar-news-list');list.replaceChildren();
  if(!filtered.length){list.append(node('p',!hasSnapshot?'Carga la copia privada desde Gestión para ver los acuses originales.':mode==='hour'?'No hay acuses con hora de recepción explícita en los últimos 60 minutos. Una fecha de revisión no demuestra una llegada nueva.':mode==='new'?'No hay acuses pendientes de reportar en la copia cargada.':'No hay acuses con referencia suficiente en la copia.','radar-empty-card'));return;}
  for(const r of filtered){const card=node('article',undefined,'radar-card radar-news-card');const done=reported(r,seen);card.append(node('h3',r.entity),node('p',r.title),node('p',done?'✓ Reportado en este navegador':'● Por reportar','radar-meta'),node('p','Acuse registrado en Airtable · referencia disponible · no revalidado. '+(r.at===null?'Hora de recepción no consta.':fmt.format(new Date(r.at))),'radar-meta'),node('p','Siguiente paso: '+r.next),btn('Ver prueba original',()=>showDetail(r.record)));list.append(card);}
 }
 async function update(snapshot){const ticket=++serial;hasSnapshot=true;status('Comprobando referencias y duplicados…');const result=await receiptFeed(snapshot.records);if(ticket!==serial)return;rows=result.rows;incomplete=result.incomplete;status(storageOK?'Copia local del '+fmt.format(new Date(snapshot.capturedAt))+'. No es un flujo en vivo.':'El registro local de reportados no está disponible. No se puede copiar sin riesgo de repetición.');render()}
 doc.querySelectorAll('[data-news-filter]').forEach(b=>b.addEventListener('click',()=>{mode=b.dataset.newsFilter;render();}));
 async function copyReport(){
  if(busy||!storageOK)return;busy=true;
  try{seen=readLedger()}catch{storageOK=false;busy=false;status('Registro de reportados no disponible; no se copió.');render();return}
  const batch=selectReceipts(rows,seen,mode).filter(r=>!reported(r,seen));render();if(!batch.length){busy=false;status('No quedan acuses por reportar en esta selección.');render();return}
  const text='RADAR MUNDIAL · Acuses registrados con fuente (no revalidados)\n'+batch.map((r,i)=>(i+1)+'. '+r.entity+' — '+r.title+'\n   Estado: postulación enviada con acuse registrado.\n   Hora: '+(r.at===null?'no consta':fmt.format(new Date(r.at)))+'\n   Siguiente: '+r.next+'\n   Referencia: https://airtable.com/appICJbEpxE2Cvpbr/tblw3SvLnnGpvsPdy/'+r.record.id).join('\n');
  try{await navigator.clipboard.writeText(text);}catch{busy=false;status('No se pudo copiar. No se marcaron acuses como reportados.');render();return;}
  try{const next=appendReported(seen,batch);localStorage.setItem(key,JSON.stringify(next));seen=next;status(batch.length+' acuses copiados y marcados como reportados en este navegador. No equivale a un envío externo.');}
  catch{storageOK=false;status('Reporte copiado, pero no se confirmó el registro local. No se garantiza evitar repeticiones.');}
  finally{busy=false;render();}
 }
 $('radar-news-copy').addEventListener('click',async()=>{
  if(busy||!storageOK)return;
  if(navigator.locks?.request){
   try{await navigator.locks.request(key,{ifAvailable:true},async lock=>{if(lock)await copyReport();else status('Otra pestaña está preparando el reporte. Intenta cuando termine.');});}catch{status('No se pudo reservar el reporte; no se marcó una nueva entrega.');}
  }else{await copyReport();}
 });
 window.addEventListener('storage',e=>{if(e.key===key){try{seen=readLedger();render()}catch{storageOK=false;render()}}});
 $('radar-news-load').addEventListener('click',()=>{doc.dispatchEvent(new CustomEvent('sjm-radar-view',{detail:'applications'}));});
 render();return {update};
}
