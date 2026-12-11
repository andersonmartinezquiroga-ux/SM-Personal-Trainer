import {createSession} from './chat-session.mjs';
import {routeMessages} from './chat-role-context.mjs';
const $=id=>document.getElementById(id);
const session=createSession();
let loading=false,activeRoles=[];
function status(s){$('status').textContent=s}
function controls(){
  $('load').disabled=loading||session.ready;
  $('send').disabled=loading||!session.ready||session.busy;
  $('clear').disabled=loading||session.busy;
  $('input').disabled=loading||session.busy||!session.ready;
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
  if(loading||session.ready)return;
  if(!confirm('¿Autorizas descargar aproximadamente 618 MB de pesos más archivos auxiliares? Usa Wi-Fi. Este modelo es experimental.'))return;
  loading=true;controls();let generator;
  try{
    status('Preparando el motor local…');
    const hf=await import('https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1');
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
  if(!session.ready||session.busy)return;
  const text=$('input').value.trim();if(!text)return;
  const promise=session.ask(text);controls();status('Generando localmente…');
  try{
    await promise;$('input').value='';show();
    status('Respuesta local recibida. Perspectivas activadas: '+activeRoles.join(', ')+'. Un único modelo experimental.');
  }
  catch(e){status('No se recibió una respuesta válida: '+String(e?.message||e).slice(0,200))}
  finally{controls()}
});
$('clear').addEventListener('click',()=>{session.clear();show();activeRoles=[];status(session.ready?'Conversación borrada de esta sesión.':'Motor sin cargar.')});
controls();
