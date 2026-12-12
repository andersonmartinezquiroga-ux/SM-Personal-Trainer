// One owner-controlled, encrypted local snapshot; no network or implicit writes.
import {decodeHistory,MAX_BACKUP_BYTES} from './chat-backup.mjs';
export const LOCAL_HISTORY_KEY='sjm360.chat.sealed.v1';
const LIMIT=4*Math.ceil((MAX_BACKUP_BYTES+16)/3)+256;
const enc=new TextEncoder(), dec=new TextDecoder('utf-8',{fatal:true});
const aad=enc.encode(LOCAL_HISTORY_KEY);
const b64=(win,bytes)=>win.btoa(Array.from(bytes,n=>String.fromCharCode(n)).join(''));
const unb64=(win,text,max)=>{
  if(typeof text!=='string'||text.length>4*Math.ceil(max/3)||!(/^[A-Za-z0-9+/]*={0,2}$/).test(text))throw Error('Respaldo inválido');
  const bytes=Uint8Array.from(win.atob(text),x=>x.charCodeAt(0));
  if(bytes.length>max)throw Error('Respaldo inválido');
  return bytes;
};
export function supportsLocalHistory(win){
  try{return win.isSecureContext===true&&!!win.crypto?.subtle&&typeof win.localStorage?.getItem==='function'&&typeof win.btoa==='function'&&typeof win.atob==='function'}
  catch{return false}
}
function check(win,phrase){
  if(!supportsLocalHistory(win))throw Error('Se requiere un navegador con HTTPS y almacenamiento local.');
  if(typeof phrase!=='string'||Array.from(phrase).length<12||phrase.length>256||!phrase.trim())throw Error('Usa una frase de 12 a 256 caracteres.');
}
async function key(win,phrase,salt,op){
  const material=await win.crypto.subtle.importKey('raw',enc.encode(phrase),'PBKDF2',false,['deriveKey']);
  return win.crypto.subtle.deriveKey({name:'PBKDF2',hash:'SHA-256',salt,iterations:600000},material,
    {name:'AES-GCM',length:256},false,[op]);
}
export async function saveLocalHistory(win,raw,phrase){
  check(win,phrase);
  if(typeof raw!=='string'||raw.length>MAX_BACKUP_BYTES)throw Error('Historial inválido.');
  const bytes=enc.encode(raw);
  if(bytes.length>MAX_BACKUP_BYTES||!decodeHistory(raw).length)throw Error('Historial vacío o inválido.');
  const old=win.localStorage.getItem(LOCAL_HISTORY_KEY);
  const salt=win.crypto.getRandomValues(new Uint8Array(16)),iv=win.crypto.getRandomValues(new Uint8Array(12));
  const secret=await key(win,phrase,salt,'encrypt');
  const cipher=new Uint8Array(await win.crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:aad},secret,bytes));
  if(win.localStorage.getItem(LOCAL_HISTORY_KEY)!==old)throw Error('La copia cambió en otra pestaña. Revisa antes de guardar.');
  win.localStorage.setItem(LOCAL_HISTORY_KEY,JSON.stringify({v:1,s:b64(win,salt),i:b64(win,iv),c:b64(win,cipher)}));
}
export async function restoreLocalHistory(win,phrase){
  check(win,phrase);
  const item=win.localStorage.getItem(LOCAL_HISTORY_KEY);
  if(!item||item.length>LIMIT)throw Error('No hay una copia cifrada válida.');
  try{
    const {v,s,i,c}=JSON.parse(item);
    if(v!==1)throw Error('Versión desconocida.');
    const salt=unb64(win,s,16),iv=unb64(win,i,12),cipher=unb64(win,c,MAX_BACKUP_BYTES+16);
    if(salt.length!==16||iv.length!==12||cipher.length<17)throw Error('Respaldo inválido.');
    const secret=await key(win,phrase,salt,'decrypt');
    const raw=dec.decode(await win.crypto.subtle.decrypt({name:'AES-GCM',iv,additionalData:aad},secret,cipher));
    if(!decodeHistory(raw).length)throw Error('Historial vacío.');
    return raw;
  }catch{throw Error('La frase no coincide o la copia está dañada.')}
}
