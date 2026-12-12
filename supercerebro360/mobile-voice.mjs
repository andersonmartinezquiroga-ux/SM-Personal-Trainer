// Mobile voice controls. Microphone and speech playback require separate user consent.
export function appendDictation(old,spoken,limit=1200){
  return [String(old||'').trim(),String(spoken||'').trim()].filter(Boolean).join(' ').slice(0,limit);
}
export function localSpanishVoice(voices){
  return Array.from(voices||[])
    .filter(v=>v.localService===true&&/^es(?:-|$)/i.test(v.lang))
    .sort((a,b)=>Number(/^es-CO$/i.test(b.lang))-Number(/^es-CO$/i.test(a.lang)))[0]||null;
}
export function bindVoice(win,doc){
  const $=id=>doc.getElementById(id);
  const input=$('input'),mic=$('dictate'),stop=$('stopdictate');
  const speak=$('speak'),quiet=$('quiet'),state=$('voice-status');
  const Recognition=win.SpeechRecognition||win.webkitSpeechRecognition;
  let active=null;
  const say=s=>{if(state)state.textContent=s};
  const setPressed=value=>mic?.setAttribute?.('aria-pressed',String(!!value));
  if(mic)mic.disabled=!Recognition;
  setPressed(false);
  if(!Recognition)say('Dictado web no disponible. Puedes usar el micrófono del teclado Android.');
  function reset(r){
    if(active!==r)return;
    active=null;
    if(mic)mic.disabled=!Recognition;
    if(stop)stop.disabled=true;
    setPressed(false);
  }
  mic?.addEventListener('click',()=>{
    if(!Recognition||active)return;
    if(input?.disabled){say('Activa el motor antes de dictar.');return;}
    if(!win.confirm('¿Autorizar dictado? El reconocimiento del navegador puede enviar el audio a su proveedor. No dictes datos sensibles.'))return;
    try{
      const r=new Recognition();active=r;r.lang='es-CO';r.continuous=false;r.interimResults=false;
      r.onresult=e=>{
        if(active!==r||input.disabled)return;
        const t=Array.from(e.results||[]).slice(e.resultIndex||0)
          .filter(x=>x.isFinal).map(x=>x[0]?.transcript||'').join(' ');
        if(t){input.value=appendDictation(input.value,t);say('Dictado recibido. Revisa y corrige el texto antes de enviarlo.');}
      };
      r.onerror=()=>{
        say('No se pudo reconocer la voz. Revisa el permiso o usa el teclado.');
        reset(r);
      };
      r.onend=()=>reset(r);
      mic.disabled=true;if(stop)stop.disabled=false;setPressed(true);
      say('Escuchando. Pulsa Detener dictado cuando quieras.');
      r.start();
    }catch{
      if(active)reset(active);
      say('No se pudo iniciar el micrófono. Puedes usar el teclado.');
    }
  });
  stop?.addEventListener('click',()=>{
    if(!active)return;
    const r=active;reset(r);
    try{r.abort()}catch{}
    say('Dictado detenido.');
  });
  const hasSpeech=!!(win.speechSynthesis&&win.SpeechSynthesisUtterance);
  if(speak)speak.disabled=!hasSpeech;
  speak?.addEventListener('click',()=>{
    const answer=doc.querySelector('#history .assistant:last-of-type p')?.textContent||'';
    if(!answer.trim()){say('Todavía no hay respuesta para leer.');return;}
    const synth=win.speechSynthesis;
    const v=localSpanishVoice(synth?.getVoices?.());
    if(!v){say('No se encontró una voz local en español. No se usará una voz de red.');return;}
    if(!win.confirm('¿Autorizar la lectura en voz alta? Se usará únicamente la voz española marcada como local en este dispositivo.'))return;
    try{
      synth.cancel();
      const u=new win.SpeechSynthesisUtterance(answer.slice(0,5000));
      u.voice=v;u.lang=v.lang;
      u.onend=()=>say('Lectura terminada.');
      u.onerror=()=>say('No se pudo reproducir la voz.');
      synth.speak(u);say('Leyendo respuesta. Pulsa Detener lectura cuando quieras.');
    }catch{say('No se pudo reproducir la voz.')}
  });
  quiet?.addEventListener('click',()=>{
    win.speechSynthesis?.cancel();
    say('Lectura detenida.');
  });
  win.addEventListener('pagehide',()=>{
    if(active){const r=active;reset(r);try{r.abort()}catch{}}
    win.speechSynthesis?.cancel();
  });
}
if(typeof window!=='undefined'&&typeof document!=='undefined')bindVoice(window,document);
