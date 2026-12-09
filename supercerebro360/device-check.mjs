// No persistent storage, identifying fields, network calls, or model downloads.
export function capabilities(w,n){
  const ram=typeof n.deviceMemory==='number'&&Number.isFinite(n.deviceMemory)&&n.deviceMemory>0?n.deviceMemory:null;
  return {secure:w.isSecureContext===true,wasm:typeof w.WebAssembly==='object',ram_estimate_gb:ram,webgpu:!!n.gpu,microphone_api:typeof n.mediaDevices?.getUserMedia==='function',dictation_api:!!(w.SpeechRecognition||w.webkitSpeechRecognition),local_spanish_voice:Array.from(w.speechSynthesis?.getVoices?.()||[]).some(v=>v.localService===true&&/^es(?:-|$)/i.test(v.lang))};
}
export async function microphoneProbe(n,allowed){
  if(!allowed)return 'not_authorized';
  if(typeof n.mediaDevices?.getUserMedia!=='function')return 'unsupported';
  let stream;
  try{
    stream=await n.mediaDevices.getUserMedia({audio:true,video:false});
    return stream.getAudioTracks().some(t=>t.readyState==='live')?'access_granted':'no_live_track';
  }catch(e){return e?.name==='NotAllowedError'?'permission_denied':e?.name==='NotFoundError'?'not_found':'unavailable';}
  finally{if(stream)for(const t of stream.getTracks())try{t.stop()}catch{}}
}
export function report(cap,mic,heard){
  return {version:'043',scope:'device_capabilities_only_not_model_inference',secure:cap.secure===true,wasm:cap.wasm===true,ram_estimate_gb:typeof cap.ram_estimate_gb==='number'&&Number.isFinite(cap.ram_estimate_gb)&&cap.ram_estimate_gb>0?cap.ram_estimate_gb:null,webgpu:cap.webgpu===true,microphone_api:cap.microphone_api===true,dictation_api:cap.dictation_api===true,local_spanish_voice:cap.local_spanish_voice===true,microphone:['not_tested','not_authorized','unsupported','access_granted','no_live_track','permission_denied','not_found','unavailable'].includes(mic)?mic:'not_tested',speaker_user_confirmed:['yes','no'].includes(heard)?heard:'not_tested',inference:'not_tested'};
}
