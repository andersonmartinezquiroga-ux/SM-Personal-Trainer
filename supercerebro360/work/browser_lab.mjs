import {propose,extractText} from './browser_plan.mjs';
const el=id=>document.getElementById(id);
let generator=null,busy=false;
function controls(){el('load').disabled=busy||!!generator;el('run').disabled=busy||!generator;el('copy').disabled=busy||!el('output').value;}
el('load').onclick=async()=>{
 if(busy||generator||!confirm('¿Autoriza descargar el modelo y dependencias desde internet?'))return;
 busy=true;controls();el('status').textContent='Cargando modelo local…';
 try{
  const hf=await import('https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1');
  hf.env.allowLocalModels=false;hf.env.backends.onnx.wasm.numThreads=1;hf.env.backends.onnx.wasm.proxy=true;
  generator=await hf.pipeline('text-generation','onnx-community/Qwen3-0.6B-ONNX',{device:'wasm',dtype:'int8',progress_callback:p=>{el('status').textContent='Cargando: '+(Number.isFinite(p?.progress)?Math.round(p.progress)+'%':'…');}});
  el('status').textContent='Modelo cargado. Falta generar y comprobar un plan.';
 }catch(e){generator=null;el('status').textContent='Carga fallida: '+String(e?.message||e).slice(0,180);}
 finally{busy=false;controls();}
};
el('run').onclick=async()=>{
 if(busy||!generator)return;
 busy=true;el('output').value='';controls();el('status').textContent='Generando propuesta local…';
 try{
  const steps=await propose(async messages=>{
    const prompt=generator.tokenizer.apply_chat_template(messages,{tokenize:false,add_generation_prompt:true,enable_thinking:false});
    return extractText(await generator(prompt,{max_new_tokens:768,do_sample:false,return_full_text:false}));
  },el('order').value);
  el('output').value=JSON.stringify(steps,null,2);el('status').textContent='Propuesta válida en formato. Revisa si satisface la orden. Todavía no se ejecutó.';
 }catch(e){el('status').textContent='Propuesta rechazada: '+String(e?.message||e).slice(0,180);}
 finally{busy=false;controls();}
};
el('copy').onclick=()=>{el('output').focus();el('output').select();el('status').textContent='Plan seleccionado. Copia con Ctrl+C o el menú del navegador.';};
controls();
