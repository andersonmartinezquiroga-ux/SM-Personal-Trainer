// Shared, deliberately narrow catalog protocol. No data-bearing upload commands.
export const HISTORY_CATALOG_LIMITS=Object.freeze({pageSize:8,turnsPerConversation:40,turnsPerOwner:300,worksPerOwner:100});
export const HISTORY_CATALOG_SCOPE='private_saved_text_and_work_receipts_no_radar_or_upload';
export const UUID=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
export const HEX=/^[0-9a-f]{64}$/;
export const CATEGORY=['conversations','works'];
export const FORMATS=['docx','pdf','xlsx','pptx','csv'];
export const TASKS=['numbers','search','document','code'];
export const STATUS=['completo','parcial','fallido'];
export const keys=(o,k)=>!!o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).sort().join(',')===k.slice().sort().join(',');
export const isId=v=>typeof v==='string'&&UUID.test(v);
export const isHash=v=>typeof v==='string'&&HEX.test(v);
export function isAt(s){
 if(typeof s!=='string'||!/^20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$/.test(s)||!Number.isFinite(Date.parse(s)))return false;
 return new Date(s).toISOString().slice(0,19)===s.slice(0,19);
}
export function isCursor(x){return keys(x,['at','id'])&&isAt(x.at)&&isId(x.id);}
export function compareCursor(a,b){return a.at===b.at?(a.id===b.id?0:a.id<b.id?-1:1):a.at<b.at?-1:1;}
export function catalogCommand(body){
 if(keys(body,['action'])&&body.action==='history-catalog')return body;
 if(keys(body,['action','category'])&&body.action==='history-catalog'&&CATEGORY.includes(body.category))return body;
 if(keys(body,['action','category','cursor'])&&body.action==='history-catalog'&&CATEGORY.includes(body.category)&&isCursor(body.cursor))return body;
 if(keys(body,['action','thread','expectedHash'])&&body.action==='history-conversation-load'&&isId(body.thread)&&isHash(body.expectedHash))return body;
 if(keys(body,['action','jobId','expectedHash'])&&body.action==='history-work-load'&&isId(body.jobId)&&isHash(body.expectedHash))return body;
 return null;
}
export const isCatalogAction=a=>['history-catalog','history-conversation-load','history-work-load'].includes(a);
export function catalogIntent(raw,normalized){
 const route=(action,fields={})=>({kind:'cloud-work',action,...fields});
 if(/^(?:historial privado(?: unificado)?|mi historial privado|historial de kairos|biblioteca privada|mis conversaciones y trabajos|mis conversaciones y archivos|mis comprobantes y conversaciones)$/.test(normalized))return route('history-catalog');
 if(/^(?:mis conversaciones|historial de conversaciones|lista mis conversaciones|abre mis conversaciones)$/.test(normalized))return route('history-catalog',{category:'conversations'});
 if(/^(?:mis trabajos|mis comprobantes|historial de trabajos|biblioteca de trabajos|mis archivos guardados)$/.test(normalized)||/^(?:consulta|consulte|muestra|muestre|lista|liste) (?:los )?(?:trabajos|comprobantes) guardados(?: en (?:la )?nube)?$/.test(normalized))return route('history-catalog',{category:'works'});
 const more=raw.match(/^m[aá]s (conversaciones|trabajos) privad[oa]s?\s+(\S+)\s+(\S+)$/iu);
 if(more){const category=more[1].toLowerCase()==='conversaciones'?'conversations':'works',cursor={at:more[2],id:more[3]};return isCursor(cursor)?route('history-catalog',{category,cursor}):route('history-catalog-rejected');}
 const conv=raw.match(/^recupera conversaci[oó]n verificada\s+(\S+)\s+(\S+)$/iu);
 if(conv)return isId(conv[1])&&isHash(conv[2])?route('history-conversation-load',{thread:conv[1],expectedHash:conv[2]}):route('history-catalog-rejected');
 const work=raw.match(/^recupera comprobante privado\s+(\S+)\s+(\S+)$/iu);
 if(work)return isId(work[1])&&isHash(work[2])?route('history-work-load',{jobId:work[1],expectedHash:work[2]}):route('history-catalog-rejected');
 if(/^(?:m[aá]s (?:conversaciones|trabajos) privad[oa]s?|recupera conversaci[oó]n verificada|recupera comprobante privado)\b/iu.test(raw))return route('history-catalog-rejected');
 return null;
}
export function isFile(f){return keys(f,['format','filename','size','sha256'])&&FORMATS.includes(f.format)&&typeof f.filename==='string'&&/^[A-Za-z0-9._-]{1,130}$/.test(f.filename)&&Number.isSafeInteger(f.size)&&f.size>0&&f.size<2000000&&isHash(f.sha256);}
export function isConversationEntry(t){return keys(t,['thread','turns','lastHash','at'])&&isId(t.thread)&&Number.isInteger(t.turns)&&t.turns>=1&&t.turns<=HISTORY_CATALOG_LIMITS.turnsPerConversation&&isHash(t.lastHash)&&isAt(t.at);}
export function isWorkEntry(w){return keys(w,['jobId','hash','task','status','createdAt','at','files'])&&isId(w.jobId)&&isHash(w.hash)&&TASKS.includes(w.task)&&STATUS.includes(w.status)&&typeof w.createdAt==='string'&&Number.isFinite(Date.parse(w.createdAt))&&isAt(w.at)&&Array.isArray(w.files)&&w.files.length>=1&&w.files.length<=3&&w.files.every(isFile)&&new Set(w.files.map(f=>f.format)).size===w.files.length;}
export const entryCursor=(category,item)=>({at:item.at,id:category==='conversations'?item.thread:item.jobId});
export function validatePage(category,page,previous=null){
 if(!CATEGORY.includes(category)||!keys(page,['items','nextCursor'])||!Array.isArray(page.items)||page.items.length>HISTORY_CATALOG_LIMITS.pageSize)return false;
 const seen=new Set();let last=previous;
 for(const x of page.items){if(!(category==='conversations'?isConversationEntry(x):isWorkEntry(x)))return false;const c=entryCursor(category,x);if(seen.has(c.id)||(last&&compareCursor(c,last)>=0))return false;seen.add(c.id);last=c;}
 if(page.nextCursor!==null&&(!isCursor(page.nextCursor)||page.items.length!==HISTORY_CATALOG_LIMITS.pageSize||!last||compareCursor(page.nextCursor,last)!==0))return false;
 return true;
}

// File provenance is kept local. A past attachment exchange is never folded into a new provider prompt.
export function textAttachmentDraft(thread,draft=thread?.draft||''){return thread?.privateAttachmentDraft===true||/(?:^|\n)Archivo:\s*\S+/i.test(typeof draft==='string'?draft:'');}
export function safeContextThread(thread){
 const messages=[];let block=[];
 const flush=()=>{if(block.length&&!block.some(m=>m?.privateAttachment===true||m?.speechPrivate===true||m?.fileRead||m?.job==='audio-local'||m?.job==='file-read'||(m?.role==='user'&&/(?:^|\n)(?:Archivo:\s*\S+|\[Imagen enviada)/i.test(m.content||''))))messages.push(...block);block=[];};
 for(const m of thread.messages||[]){if(m?.role==='user')flush();block.push(m);}flush();
 return {...thread,messages};
}

