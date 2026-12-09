import {capabilities,microphoneProbe,report} from './device-check.mjs';
const $=id=>document.getElementById(id);
let mic='not_tested',heard='not_tested',spoken=false;
const read=()=>capabilities(window,navigator);
function refresh(){
 const cap=read();
 const rows=[['Conexión segura',cap.secure?'Sí':'No'],['WebAssembly',cap.wasm?'Disponible':'No detectado'],['RAM aproximada',cap.ram_estimate_gb===null?'No informada':cap.ram_estimate_gb+' GB (estimación del navegador)'],['WebGPU',cap.webgpu?'API presente':'No detectada'],['Micrófono',mic==='access_granted'?'Permiso y pista activa':mic],['Dictado',cap.dictation_api?'API presente; sin prueba real':'Usa teclado Android'],['Voz local española',cap.local_spanish_voice?'Detectada':'No detectada'],['Sonido escuchado',heard==='yes'?'Confirmado por ti':heard==='no'?'No escuchado':'Sin comprobar'],['Inteligencia', 'Sin probar']];
 $('results').replaceChildren();
 for(const [name,value] of rows){const row=document.createElement('div');row.className='row';const a=document.createElement('strong'),b=document.createElement('span');a.textContent=name;b.textContent=value;row.append(a,b);$('results').append(row)}
 $('report').value=JSON.stringify(report(cap,mic,heard),null,2);
}
$('mic').onclick=async()=>{
 if(!confirm('¿Permites comprobar acceso al micrófono? No se graba, guarda ni envía audio. Se cerrará la pista inmediatamente.'))return;
 $('mic').disabled=true;$('status').textContent='Comprobando permiso…';
 try{mic=await microphoneProbe(navigator,true);$('status').textContent=mic==='access_granted'?'Acceso concedido. Pista cerrada. No se ha comprobado el reconocimiento de voz.':'No se verificó el acceso: '+mic}
 finally{$('mic').disabled=false;refresh()}
};
$('voice').onclick=()=>{
 const synth=window.speechSynthesis;
 const v=Array.from(synth?.getVoices?.()||[]).find(v=>v.localService===true&&/^es(?:-|$)/i.test(v.lang));
 if(!v||!window.SpeechSynthesisUtterance){$('status').textContent='No hay voz local española disponible.';return}
 try{synth.cancel();const u=new SpeechSynthesisUtterance('Prueba de sonido del Supercerebro SJM trescientos sesenta.');u.voice=v;u.lang=v.lang;
 u.onend=()=>{$('status').textContent='Lectura terminada. Confirma si la escuchaste.'};u.onerror=()=>{$('status').textContent='Error de reproducción. Intenta nuevamente.'};
 heard='not_tested';spoken=true;$('yes').disabled=$('no').disabled=false;synth.speak(u);refresh();}
 catch{$('status').textContent='No se pudo iniciar el sonido.'}
};
for(const id of ['yes','no'])$(id).onclick=()=>{if(spoken){heard=id;refresh()}};
$('stop').onclick=()=>window.speechSynthesis?.cancel();
$('copy').onclick=async()=>{refresh();try{await navigator.clipboard.writeText($('report').value);$('status').textContent='Informe copiado. Pégalo en este chat si deseas compartirlo.'}catch{$('report').focus();$('report').select();$('status').textContent='Selecciona y copia el informe manualmente.'}};
window.addEventListener('pagehide',()=>window.speechSynthesis?.cancel());
window.speechSynthesis?.addEventListener('voiceschanged',refresh);
refresh();
