import {createSession} from './chat-session.mjs';
import {routeMessages} from './chat-role-context.mjs';
import {MAX_BACKUP_BYTES,MAX_USER_MESSAGE_CHARS} from './chat-backup.mjs';
import {LOCAL_HISTORY_KEY,supportsLocalHistory,saveLocalHistory,restoreLocalHistory} from './chat-sealed-history.mjs';
export const MAX_ATTACHMENT_BYTES=12000;
export const MAX_ATTACHMENT_CHARS=8000;
const ALLOWED_FILE_TYPES=new Set(['txt','md','csv','json','log']);
export function bindChat(win,document,loadTransformers=()=>import('https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1')){
const $=id=>document.getElementById(id);
const session=createSession();
let loading=false,restoring=false,readingAttachment=false,activeRoles=[],attachment=null;
function status(s){$('status').textContent=s}
function backupStatus(s){$('backup-status').textContent=s}
function fileStatus(s){$('file-status').textContent=s}
function controls(){
  const locked=loading||restoring||readingAttachment||session.busy;
  const secure=supportsLocalHistory(win);
  let snapshot=false;
  if(secure)try{snapshot=!!win.localStorage.getItem(LOCAL_HISTORY_KEY)}catch{}
  $('local-save').disabled=locked||!secure||!session.history.length;
  $('local-restore').disabled=locked||!snapshot;
  $('local-delete').disabled=locked||!snapshot;
  $('local-phrase').disabled=locked||!secure;
  $('export-chat').disabled=locked||!session.history.length;
  $('import-chat').disabled=locked;
  $('load').disabled=locked||session.ready;
  $('send').disabled=locked||!session.ready;
  $('clear').disabled=locked;
  $('input').disabled=locked||!session.ready;
  $('attach-file').disabled=locked;
  $('remove-file').disabled=locked||!attachment;
}
function show(){
  $('history').replaceChildren();
  for(const m of session.history){
    const item=document.createElement('article');item.className=m.role;
    const label=document.createElement('strong');label.textContent=m.role==='user'?'Tú':'Qwen experimental';
    const body=document.createElement('p');body.textContent=m.content;item.append(label,body);$('history').append(item);
  }
}
$('load').addEventListener('click',async()=>{
  if(loading||restoring||readingAttachment||session.ready)return;
  if(!win.confirm('¿Autorizas descargar aproximadamente 618 MB de pesos más archivos auxiliares? Usa Wi-Fi. Este modelo es experimental.'))return;
  loading=true;controls();let generator;
  try{
    status('Preparando el motor local…');
    const hf=await loadTransformers();
    hf.env.allowLocalModels=false;hf.env.backends.onnx.wasm.numThreads=1;hf.env.backends.onnx.wasm.proxy=true;
    generator=await hf.pipeline('text-generation','onnx-community/Qwen3-0.6B-ONNX',{device:'wasm',dtype:'int8',progress_callback:p=>{
      status('Descargando o preparando el modelo '+(Number.isFinite(p?.progress)?Math.round(p.progress)+' % (archivo actual)':'…'));
    }});
    session.attach(async messages=>{
      const routed=routeMessages(messages);
      activeRoles=routed.roles;
      const turns=routed.messages.map((m,i)=>i===routed.messages.length-1?{...m,content:m.content+' /no_think'}:m);
      const prompt=generator.tokenizer.apply_chat_template(turns,{tokenize:false,add_generation_prompt:true,enable_thinking:false});
      const r=await generator(prompt,{max_new_tokens:224,do_sample:false,return_full_text:false});
      const g=r?.[0]?.generated_text;
      return typeof g==='string'?g:Array.isArray(g)&&g.at(-1)?.role==='assistant'?g.at(-1).content:'';
    });
    status('Motor cargado. Envía una pregunta para comprobar la respuesta.');
  }catch(e){
    if(generator)try{await generator.dispose()}catch{}
    status('No se pudo cargar el motor: '+String(e?.message||e).slice(0,200)+'. Comprueba conexión y memoria disponible; puedes volver a intentar.');
  }finally{loading=false;controls()}
});
$('form').addEventListener('submit',async e=>{
  e.preventDefault();
  if(restoring||readingAttachment||!session.ready||session.busy)return;
  const text=$('input').value.trim();if(!text)return;
  const message=attachment
    ? text+'\n\n[Archivo adjunto: '+attachment.name+']\n'+attachment.text
    : text;
  if(message.length>MAX_USER_MESSAGE_CHARS){
    status('El texto y el archivo superan el límite de 10000 caracteres. Quita el archivo o reduce su contenido.');
    return;
  }
  const promise=session.ask(message);controls();status('Generando localmente…');
  try{
    await promise;$('input').value='';attachment=null;
    fileStatus('Ningún archivo seleccionado. Máximo 12 KB por archivo.');
    show();
    status('Respuesta local recibida. Perspectivas activadas: '+activeRoles.join(', ')+'. Un único modelo experimental.');
  }
  catch(e){status('No se recibió una respuesta válida: '+String(e?.message||e).slice(0,200))}
  finally{controls()}
});
$('clear').addEventListener('click',()=>{
  if(restoring||readingAttachment||session.busy||loading)return;
  if(session.history.length&&!win.confirm('¿Borrar esta conversación temporal?'))return;
  session.clear();show();activeRoles=[];attachment=null;
  fileStatus('Adjunto quitado. Ningún archivo seleccionado.');
  status(session.ready?'Conversación borrada de esta sesión.':'Motor sin cargar.');
  backupStatus('Conversación temporal borrada. Los archivos guardados no se eliminan.');
  controls();
});
$('attach-file').addEventListener('click',()=>{
  if(loading||restoring||readingAttachment||session.busy)return;
  $('attachment-file').click();
});
$('remove-file').addEventListener('click',()=>{
  if(!attachment||loading||restoring||readingAttachment||session.busy)return;
  attachment=null;$('attachment-file').value='';
  fileStatus('Adjunto quitado. Ningún archivo seleccionado.');
  controls();
});
$('attachment-file').addEventListener('change',async()=>{
  const file=$('attachment-file').files?.[0];$('attachment-file').value='';
  if(!file||loading||restoring||readingAttachment||session.busy)return;
  const name=String(file.name||'archivo').replace(/[\u0000-\u001f]/g,'').slice(0,120);
  const extension=name.toLowerCase().split('.').pop();
  if(!ALLOWED_FILE_TYPES.has(extension)){
    fileStatus('Tipo no admitido. Selecciona TXT, MD, CSV, JSON o LOG.');
    return;
  }
  if(!Number.isFinite(file.size)||file.size>MAX_ATTACHMENT_BYTES){
    fileStatus('Archivo demasiado grande. El límite es 12 KB.');
    return;
  }
  if(!win.confirm('¿Leer localmente "'+name+'"? Su contenido se añadirá al borrador y solo se usará si después pulsas Enviar. No se subirá a un servidor.')){
    fileStatus('Lectura cancelada. No se abrió el archivo.');
    return;
  }
  readingAttachment=true;controls();fileStatus('Leyendo el archivo en este dispositivo…');
  try{
    const text=await file.text();
    if(typeof text!=='string'||!text.trim()||text.length>MAX_ATTACHMENT_CHARS||text.includes('\u0000'))
      throw Error('El archivo está vacío, no es texto válido o supera 8000 caracteres.');
    attachment={name,text};
    fileStatus('Archivo preparado localmente: '+name+'. Revisa el borrador; solo se incluirá al pulsar Enviar.');
  }catch(e){
    attachment=null;
    fileStatus('No se pudo leer el archivo: '+String(e?.message||e).slice(0,140));
  }finally{readingAttachment=false;controls()}
});
$('export-chat').addEventListener('click',()=>{
  if(loading||restoring||readingAttachment||session.busy||!session.history.length)return;
  if(!win.confirm('¿Guardar una copia JSON sin cifrar en tu dispositivo? Puede incluir texto de archivos adjuntos y contenido privado.')){
    return;
  }
  let url;
  try{
    const blob=new win.Blob([session.exportHistory()],{type:'application/json'});
    url=win.URL.createObjectURL(blob);
    const a=document.createElement('a');a.href=url;a.download='sjm360-conversacion.json';document.body.append(a);a.click();a.remove();
    backupStatus('Se solicitó guardar el archivo. Comprueba tus descargas.');
  }catch(e){backupStatus('No se pudo preparar el respaldo: '+String(e?.message||e).slice(0,160))}
  finally{if(url)win.setTimeout(()=>win.URL.revokeObjectURL(url),60000)}
});
$('import-chat').addEventListener('click',()=>{
  if(loading||restoring||readingAttachment||session.busy)return;
  if(!win.confirm('¿Restaurar un archivo propio? Reemplazará la conversación temporal actual. No se ejecutará ninguna acción ni se cargará el modelo.'))return;
  $('chat-file').click();
});
$('chat-file').addEventListener('change',async()=>{
  const file=$('chat-file').files?.[0];$('chat-file').value='';
  if(!file||loading||restoring||readingAttachment||session.busy)return;
  restoring=true;controls();
  try{
    if(file.size>MAX_BACKUP_BYTES)throw Error('Archivo demasiado grande');
    session.restoreHistory(await file.text());activeRoles=[];show();
    backupStatus('Conversación restaurada. No se ha generado ninguna respuesta.');
  }catch(e){backupStatus('No se restauró el archivo: '+String(e?.message||e).slice(0,160))}
  finally{restoring=false;controls()}
});
async function localAction(operation){
  if(loading||restoring||readingAttachment||session.busy||!supportsLocalHistory(win))return;
  const phraseControl=$('local-phrase'), notice=$('local-history-status');
  const phrase=phraseControl.value;phraseControl.value='';
  if(operation==='save'&& !session.history.length)return;
  const label={save:'¿Guardar o reemplazar la única copia cifrada? Puede contener texto de archivos adjuntos enviados.',
    restore:'¿Abrir tu copia cifrada? Reemplaza el historial de esta pestaña; no genera respuestas.',
    delete:'¿Eliminar la copia cifrada del navegador? Los respaldos descargados no cambian.'}[operation];
  if(!win.confirm(label))return;
  restoring=true;controls();
  try{
    if(operation==='save'){
      await saveLocalHistory(win,session.exportHistory(),phrase);
      notice.textContent='Copia cifrada guardada en este navegador. No se sincroniza.';
    }else if(operation==='restore'){
      session.restoreHistory(await restoreLocalHistory(win,phrase));activeRoles=[];show();
      notice.textContent='Copia abierta en esta pestaña. No se generó ninguna respuesta.';
    }else{
      win.localStorage.removeItem(LOCAL_HISTORY_KEY);
      notice.textContent='Copia del navegador eliminada. La conversación abierta no cambió.';
    }
  }catch(e){notice.textContent='No se completó la operación: '+String(e?.message||e).slice(0,160)}
  finally{restoring=false;controls()}
}
$('local-save').addEventListener('click',()=>localAction('save'));
$('local-restore').addEventListener('click',()=>localAction('restore'));
$('local-delete').addEventListener('click',()=>localAction('delete'));
controls();
}
if(typeof window!=='undefined'&&typeof document!=='undefined')bindChat(window,document);
