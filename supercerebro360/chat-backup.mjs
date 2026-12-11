// Explicit portable history: no network, credentials, or automatic storage.
export const MAX_BACKUP_BYTES=160000;\nexport const MAX_USER_MESSAGE_CHARS=10000;
export function validateHistory(value){
  if(!Array.isArray(value)||value.length>6||value.length%2!==0)throw Error('Historial inválido');
  return value.map((m,i)=>{
    const role=i%2===0?'user':'assistant';
    const limit=role==='user'?MAX_USER_MESSAGE_CHARS:5000;
    if(!m||typeof m!=='object'||Object.keys(m).sort().join(',')!=='content,role'||
      m.role!==role||typeof m.content!=='string'||!m.content.trim()||m.content.length>limit||
      (role==='assistant'&&/<\/?think>/i.test(m.content)))throw Error('Mensaje inválido');
    return {role,content:m.content};
  });
}
export function encodeHistory(history){
  const raw=JSON.stringify({format:'sjm360-chat-history',version:1,messages:validateHistory(history)},null,2);
  if(new TextEncoder().encode(raw).length>MAX_BACKUP_BYTES)throw Error('Archivo demasiado grande');
  return raw;
}
export function decodeHistory(raw){
  if(typeof raw!=='string'||new TextEncoder().encode(raw).length>MAX_BACKUP_BYTES)throw Error('Archivo demasiado grande o inválido');
  let parsed;try{parsed=JSON.parse(raw)}catch{throw Error('Archivo JSON inválido')}
  if(!parsed||typeof parsed!=='object'||Object.keys(parsed).sort().join(',')!=='format,messages,version'||
    parsed.format!=='sjm360-chat-history'||parsed.version!==1)throw Error('Formato de respaldo no admitido');
  return validateHistory(parsed.messages);
}
