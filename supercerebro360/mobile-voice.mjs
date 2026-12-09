// Mobile voice controls. Never starts a microphone or reads aloud automatically.
export function appendDictation(old,spoken,limit=1200){
  return [String(old||'').trim(),String(spoken||'').trim()].filter(Boolean).join(' ').slice(0,limit);
}
export function localSpanishVoice(voices){
  return Array.from(voices||[]).filter(v=>v.localService===true&&/^es(?:-|$)/i.test(v.lang)).sort((a,b)=>Number(/^es-CO$/i.test(b.lang))-Number(/^es-CO$/i.test(a.lang)))[0]||null;
}
export function bindVoice(win,doc){
  const $=id=>doc.getElementById(id),input=$('input'),mic=$('dictate'),stop=$('stopdictate'),speak=$('speak'),quiet=$('quiet'),state=$('voice-status');
  const Recognition=win.SpeechRecognition||win.webkitSpeechRecognition;
  let active=null;
  const say=s=>state.textContent=s;
  mic.disabled=!Recognition;
  if(!Recognition)say('Dictado web no disponible. Usa el micrófono de tu teclado Android.');
  function reset(r){if(active!==r)return;active=null;mic.disabled=!Recognition;stop.disabled=true;}
  mic.addEventListener('click',()=>{
    if(!Recognition||active)return;
    if(input.disabled){say('Activa el motor antes de dictar.');return;}
    if(!win.confirm('¿Autorizar dictado? El servicio de reconocimiento del navegador puede enviar tu audio a su proveedor. No dictes datos sensibles.'))return;
    try{
      const r=new Recognition();active=r;r.lang='es-CO';r.continuous=false;r.interimResults=false;
      r.onresult=e=>{if(active!==r||input.disabled)return;const t=Array.from(e.results).slice(e.resultIndex||0).filter(x=>x.isFinal).map(x=>x[0].transcript).join(' ');input.value=appendDictation(input.value,t);say('Dictado recibido. Revisa el texto antes de enviarlo.');};
      r.onerror=()=>{say('No se pudo reconocer la voz. Revisa el permiso o usa el teclado.');reset(r)};
      r.onend=()=>reset(r);mic.disabled=true;stop.disabled=false;say('Escuchando…');r.start();
    }catch{if(active)reset(active);say('No se pudo iniciar el micrófono. Usa el teclado.')}
  });
  stop.addEventListener('click',()=>{if(active){const r=active;reset(r);try{r.abort()}catch{};say('Dictado detenido.')}});
  speak.disabled=!(win.speechSynthesis&&win.SpeechSynthesisUtterance);
  speak.addEventListener('click',()=>{
    const answer=doc.querySelector('#history .assistant:last-of-type p')?.textContent||'';
    if(!answer){say('Todavía no hay respuesta para leer.');return;}
    const v=localSpanishVoice(win.speechSynthesis.getVoices());
    if(!v){say('No se encontró una voz local en español. Activa una en los ajustes de Android.');return;}
    try{win.speechSynthesis.cancel();const u=new win.SpeechSynthesisUtterance(answer.slice(0,5000));u.voice=v;u.lang=v.lang;u.onend=()=>say('Lectura terminada.');u.onerror=()=>say('No se pudo reproducir la voz.');win.speechSynthesis.speak(u);say('Leyendo respuesta…')}catch{say('No se pudo reproducir la voz.')}
  });
  quiet.addEventListener('click',()=>{win.speechSynthesis?.cancel();say('Lectura detenida.')});
  win.addEventListener('pagehide',()=>{if(active){const r=active;reset(r);try{r.abort()}catch{}}win.speechSynthesis?.cancel()});
}
if(typeof window!=='undefined'&&typeof document!=='undefined')bindVoice(window,document);
