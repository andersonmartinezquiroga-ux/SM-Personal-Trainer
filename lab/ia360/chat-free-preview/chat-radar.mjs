import {readSnapshot,fetchRadarSummary} from './radar-fusion.mjs';

const normalize = value => String(value ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[¿?¡!.,]/g,'').trim().replace(/\s+/g,' ');
const commands = new Set(['radar','radar mundial','estado de radar','estado de radar mundial','estado radar mundial','resumen de radar','resumen de radar mundial','buenas noticias','buenas noticias de radar','buenas noticias de radar mundial','deme buenas noticias','deme buenas noticias de radar mundial']);
export const radarCommand = value => commands.has(normalize(value));
export function freeModelContext(thread) {
 const history=thread.messages;
 const pairs=[];
 // A local Radar pair never goes into the external provider, even in a later turn.
 for(let i=0;i+1<history.length;i+=2) {
  const a=history[i],b=history[i+1];
  if(a.role!=='user'||b.role!=='assistant'||a.local||b.local)continue;
  pairs.push({role:'user',content:a.content},{role:'assistant',content:b.content});
 }
 const draft=thread.draft.trim();
 let messages=[...pairs.slice(-10),{role:'user',content:draft}];
 while(new TextEncoder().encode(JSON.stringify({messages})).length>64000&&messages.length>1)messages=messages.slice(2);
 return messages;
}
export async function consultRadar({fetcher=globalThis.fetch,signal,lastDigest,now=Date.now(),wait,onRetry}={}) {
 const r=await fetchRadarSummary({fetcher,signal,wait,onRetry});
 if(r.status===401||r.status===403)throw Error('Esta vista privada aún no tiene autorización para consultar Radar. No se enviaron datos a ningún motor.');
 if(r.status===503)throw Error('El lector aún no está disponible tras un intento adicional. Su instrucción sigue guardada.');
 if(!r.ok||!r.headers.get('content-type')?.includes('application/json'))throw Error('El lector Radar no está disponible. No se mostrarán cifras antiguas como actuales.');
 const raw=await r.text();
 if(raw.length>20000)throw Error('El lector devolvió un resumen inválido.');
 const verified=await readSnapshot(JSON.parse(raw),now);
 const s=verified.summary,fmt=new Intl.NumberFormat('es-CO');
 const date=new Intl.DateTimeFormat('es-CO',{dateStyle:'medium',timeStyle:'short',timeZone:'America/Bogota'}).format(new Date(verified.date));
 const lines=['Radar Mundial · copia verificada del '+date+(verified.stale?' (más de 24 horas de antigüedad).':'.')];
 if(lastDigest===verified.digest)lines.push('La misma copia ya fue consultada: no la presentaré como nuevas noticias.');
 lines.push('Oportunidades: '+fmt.format(s.opportunities_total),'Expedientes históricos: '+fmt.format(s.historical_records));
 for(const item of s.opportunity_statuses)lines.push(item.status+': '+fmt.format(item.count));
 lines.push('Estos son datos agregados, no acuses individuales verificados. No se realizó búsqueda nueva ni se enviaron candidaturas.');
 return {text:lines.join('\n'),digest:verified.digest};
}
