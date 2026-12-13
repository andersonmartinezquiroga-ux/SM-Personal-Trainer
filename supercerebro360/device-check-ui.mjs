import {capabilities,microphoneProbe,report} from './device-check.mjs';

export function bindDeviceCheck(win,doc){
  const $=id=>doc.getElementById(id);
  let mic='not_tested',heard='not_tested',spoken=false;
  const read=()=>capabilities(win,win.navigator||{});
  const say=value=>{$('status').textContent=value};
  function refresh(){
    const cap=read();
    const micLabel=mic==='access_granted'?'Acceso concedido; pista cerrada':mic;
    const rows=[
      ['Contexto','Capacidades del navegador actual; no identifica el dispositivo físico'],
      ['Conexión segura',cap.secure?'Sí':'No'],
      ['WebAssembly',cap.wasm?'Disponible':'No detectado'],
      ['RAM aproximada',cap.ram_estimate_gb===null?'No informada':cap.ram_estimate_gb+' GB (estimación del navegador)'],
      ['WebGPU',cap.webgpu?'API presente':'No detectada'],
      ['Micrófono',micLabel],
      ['Dictado',cap.dictation_api?'API presente; sin prueba real':'Usa teclado Android'],
      ['Voz local española',cap.local_spanish_voice?'Detectada':'No detectada'],
      ['Sonido escuchado',heard==='yes'?'Confirmado por ti':heard==='no'?'No escuchado':'Sin comprobar'],
      ['Inteligencia','Sin probar']
    ];
    $('results').replaceChildren();
    for(const [name,value] of rows){
      const row=doc.createElement('div');row.className='row';
      const a=doc.createElement('strong'),b=doc.createElement('span');
      a.textContent=name;b.textContent=value;row.append(a,b);$('results').append(row);
    }
    $('report').value=JSON.stringify(report(cap,mic,heard),null,2);
  }
  $('mic').addEventListener('click',async()=>{
    if(!win.confirm('¿Autorizas comprobar el acceso al micrófono en este dispositivo? No se graba, guarda ni envía audio. La pista se cerrará inmediatamente.'))return;
    $('mic').disabled=true;say('Comprobando permiso…');
    try{
      mic=await microphoneProbe(win.navigator||{},true);
      say(mic==='access_granted'?'Acceso concedido. Pista cerrada inmediatamente. No se ha probado dictado.':'No se verificó el acceso: '+mic);
    }finally{$('mic').disabled=false;refresh()}
  });
  $('voice').addEventListener('click',()=>{
    const synth=win.speechSynthesis;
    const voice=Array.from(synth?.getVoices?.()||[])
      .find(v=>v.localService===true&&/^es(?:-|$)/i.test(v.lang));
    if(!voice||!win.SpeechSynthesisUtterance){
      say('No hay una voz local española disponible. No se usará una voz de red.');
      return;
    }
    if(!win.confirm('¿Autorizas reproducir una frase breve por el altavoz de este dispositivo? No se graba ni se envía audio.')) {
      say('Prueba de sonido cancelada. No se reprodujo audio.');
      return;
    }
    try{
      synth.cancel();heard='not_tested';spoken=false;
      $('yes').disabled=$('no').disabled=true;
      const utterance=new win.SpeechSynthesisUtterance('Prueba de sonido del Supercerebro SJM trescientos sesenta.');
      utterance.voice=voice;utterance.lang=voice.lang;
      utterance.onend=()=>{
        spoken=true;
        $('yes').disabled=$('no').disabled=false;
        say('Reproducción terminada. Confirma si la escuchaste.');
        refresh();
      };
      utterance.onerror=()=>{
        spoken=false;heard='not_tested';
        $('yes').disabled=$('no').disabled=true;
        say('Error de reproducción. No se registró confirmación de sonido.');
        refresh();
      };
      say('Reproduciendo una frase local…');
      synth.speak(utterance);
    }catch{
      spoken=false;heard='not_tested';
      $('yes').disabled=$('no').disabled=true;
      say('No se pudo iniciar el sonido.');
      refresh();
    }
  });
  for(const id of ['yes','no']){
    $(id).addEventListener('click',()=>{
      if(!spoken)return;
      heard=id;refresh();
      say(id==='yes'?'Confirmación registrada: escuchaste el sonido.':'Confirmación registrada: no escuchaste el sonido.');
    });
  }
  $('stop').addEventListener('click',()=>{
    win.speechSynthesis?.cancel();spoken=false;heard='not_tested';
    $('yes').disabled=$('no').disabled=true;
    say('Prueba de sonido detenida; no se registra confirmación.');
    refresh();
  });
  $('copy').addEventListener('click',async()=>{
    refresh();
    try{
      await win.navigator.clipboard.writeText($('report').value);
      say('Informe copiado. Pégalo aquí solo si deseas compartirlo.');
    }catch{
      $('report').focus();$('report').select();
      say('Selecciona y copia el informe manualmente.');
    }
  });
  win.addEventListener('pagehide',()=>win.speechSynthesis?.cancel());
  win.speechSynthesis?.addEventListener?.('voiceschanged',refresh);
  refresh();
  return {refresh};
}
if(typeof window!=='undefined'&&typeof document!=='undefined')bindDeviceCheck(window,document);
