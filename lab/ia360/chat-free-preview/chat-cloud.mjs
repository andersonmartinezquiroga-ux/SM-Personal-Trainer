import {radarCommand, consultRadar, freeModelContext} from './chat-radar.mjs';
// Keep the previous preview and its local history intact. Only this module's local storage changes.
const KEY='sjm.ia360.free-chat.v1';
const $=id=>document.getElementById(id);
const SpeechAPI=window.SpeechRecognition||window.webkitSpeechRecognition;
const state={threads:[],active:null,radarDigest:null};
let pending=false,configured=false,storageOK=true;
const id=()=>globalThis.crypto?.randomUUID?.()||Date.now()+'-'+Math.random().toString(36).slice(2);
function valid(t){return t&&typeof t.id==='string'&&typeof t.draft==='string'&&Array.isArray(t.messages)&&t.messages.length%2===0&&t.messages.every((m,i)=>m.role===(i%2?'assistant':'user')&&typeof m.content==='string');}
try{const stored=JSON.parse(localStorage.getItem(KEY)||'null');if(stored&&Array.isArray(stored.threads)){state.threads=stored.threads.filter(valid);state.active=stored.active;state.radarDigest=/^[a-f0-9]{64}$/.test(stored.radarDigest||'')?stored.radarDigest:null;}}catch{storageOK=false;}
const current=()=>state.threads.find(t=>t.id===state.active);
function save(){try{localStorage.setItem(KEY,JSON.stringify(state));storageOK=true;return true;}catch{$('notice').textContent='No se pudo guardar el historial en este dispositivo. No cierre la página hasta copiar sus mensajes.';storageOK=false;return false;}}
function create(){if(pending)return;if(!current()||current().messages.length||current().draft.trim()){const t={id:id(),messages:[],draft:''};state.threads.unshift(t);state.active=t.id;save();}render();}
if(!current())create();
function buttonState(){$('send').disabled=pending||(!configured&&!radarCommand($('draft').value))||!$('draft').value.trim();$('draft').disabled=pending;$('newTop').disabled=pending;$('attach').disabled=pending;$('mic').disabled=pending||!SpeechAPI;$('radar').disabled=pending;}
function render(){
 const thread=current();if(!thread)return;
 $('draft').value=thread.draft;$('messages').replaceChildren();$('threads').replaceChildren();
 if(!thread.messages.length){const intro=document.createElement('div');intro.className='intro';const h=document.createElement('h1');h.textContent='¿Qué quiere hacer hoy?';const p=document.createElement('p');p.textContent='Escriba una pregunta, prepare un texto o continúe una conversación.';intro.append(h,p);$('messages').append(intro);}
 for(const m of thread.messages){const node=document.createElement('div');node.className='msg '+m.role;node.textContent=m.content;$('messages').append(node);}
 for(const t of state.threads){const b=document.createElement('button');b.type='button';const title=t.messages[0]?.content.slice(0,65)||t.draft.slice(0,65)||'Nueva conversación';b.textContent=title;b.setAttribute('aria-label','Abrir conversación: '+title);b.setAttribute('aria-current',String(t.id===state.active));b.disabled=pending;b.addEventListener('click',()=>{state.active=t.id;save();render();});$('threads').append(b);}
 $('messages').scrollTop=$('messages').scrollHeight;buttonState();
}
$('newTop').onclick=create;
$('radar').onclick=()=>{if(pending)return;if($('draft').value.trim()&&!radarCommand($('draft').value)){ $('notice').textContent='Guarde o envíe su borrador antes de consultar Radar.';return;} $('draft').value='Buenas noticias de Radar Mundial';$('draft').oninput();$('composer').requestSubmit();};
$('draft').oninput=()=>{current().draft=$('draft').value;save();buttonState();};
$('attach').onclick=()=>$('file').click();
$('file').onchange=async()=>{const f=$('file').files[0];$('file').value='';if(!f||pending)return;if(f.size>20000){$('notice').textContent='El archivo de texto supera 20 KB.';return;}try{const s=await f.text();const combined=$('draft').value+'\nArchivo: '+f.name+'\n'+s;if(combined.length>20000){$('notice').textContent='El texto excede 20.000 caracteres.';return;}$('draft').value=combined;$('draft').oninput();}catch{$('notice').textContent='No se pudo leer el archivo.';}};
$('mic').onclick=()=>{if(!SpeechAPI)return;try{const recognition=new SpeechAPI();recognition.lang='es-CO';recognition.onresult=e=>{$('draft').value=($('draft').value+' '+e.results[0][0].transcript).slice(0,20000);$('draft').oninput();};recognition.onerror=()=>{$('notice').textContent='No se pudo activar el micrófono.';};recognition.start();}catch{$('notice').textContent='No se pudo activar el micrófono.';}};
$('voice').onclick=()=>{const m=current()?.messages.at(-1);if(m?.role!=='assistant'||!window.speechSynthesis)return;const utterance=new SpeechSynthesisUtterance(m.content);utterance.lang='es-CO';speechSynthesis.cancel();speechSynthesis.speak(utterance);};
$('composer').onsubmit=async event=>{
 event.preventDefault();if(pending||!current().draft.trim())return;
 const thread=current(),draft=thread.draft.trim(),local=radarCommand(draft);if(!configured&&!local)return;const messages=freeModelContext(thread);if(!save())return;
 pending=true;render();$('notice').textContent=local?'Consultando Radar mediante el lector privado…':'IA 360 está respondiendo…';
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),local?35000:29000);
 try{
  if(local){const r=await consultRadar({signal:controller.signal,lastDigest:state.radarDigest,onRetry:()=>{$('notice').textContent='El lector puede estar iniciando. Reintentando una sola consulta…';}});thread.messages.push({role:'user',content:draft,local:true},{role:'assistant',content:r.text,local:true});state.radarDigest=r.digest;thread.draft='';if(save())$('notice').textContent='Respuesta de Radar guardada en el navegador. No se envió al motor de IA.';return;}
  const res=await fetch('/api/chat-free-preview',{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',headers:{'Content-Type':'application/json'},body:JSON.stringify({messages}),signal:controller.signal});
  if(res.status===429)throw Error('El cupo del motor gratuito se agotó temporalmente. Su mensaje sigue guardado.');
  if(res.status===401||res.status===403)throw Error('La sesión privada venció. Vuelva a entrar; su borrador sigue guardado.');
  if(res.status===413)throw Error('El texto es demasiado largo. Redúzcalo; su borrador sigue guardado.');
  if(!res.ok)throw Error('El motor no está disponible. Su borrador sigue guardado; no se reenvió automáticamente.');
  const data=await res.json();if(data.status!=='ok'||typeof data.text!=='string'||!data.text.trim())throw Error('El motor no devolvió una respuesta válida. Su borrador sigue guardado.');
  thread.messages.push({role:'user',content:draft},{role:'assistant',content:data.text});thread.draft='';
  if(save())$('notice').textContent='Respuesta recibida y conversación guardada.';
 }catch(e){$('notice').textContent=e.name==='AbortError'?'Se agotó el tiempo de espera. Su borrador sigue guardado.':(e.message||'No se pudo conectar. Su borrador sigue guardado.');}
 finally{clearTimeout(timer);pending=false;render();}
};
async function check(){
 try{const r=await fetch('/api/chat-free-preview',{cache:'no-store',credentials:'same-origin',redirect:'error'});const data=await r.json();configured=r.ok&&data.configured===true;$('status').textContent=configured?'Motor gratuito configurado':'Motor pendiente de configuración';}
 catch{$('status').textContent='No se pudo comprobar la conexión';}
 buttonState();
}
render();check();
