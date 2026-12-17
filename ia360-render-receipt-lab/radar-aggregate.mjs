import {createHash} from 'node:crypto';
const allowed=new Set(['Archivada','Bloqueada','Consulta enviada','Identificada','No elegible','Pendiente respuesta','Postulación enviada con acuse','Requiere autorización','Respuesta recibida','Verificando requisitos']);
const n=x=>Number.isSafeInteger(x)&&x>=0;
const exactKeys=(x,keys)=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
export function validRadarSummary(s){
 if(!exactKeys(s,['schema','source','historical_records','opportunities_total','opportunity_statuses','scope','individual_receipts_verified','dispatchAuthorized'])||s.schema!==1||s.source!=='Airtable'||s.scope!=='aggregate_only'||s.individual_receipts_verified!==false||s.dispatchAuthorized!==false||!n(s.historical_records)||!n(s.opportunities_total)||!Array.isArray(s.opportunity_statuses)||s.opportunity_statuses.length>allowed.size)return false;
 let sum=0;const seen=new Set();
 for(const x of s.opportunity_statuses){if(!exactKeys(x,['status','count'])||!allowed.has(x.status)||seen.has(x.status)||!n(x.count))return false;seen.add(x.status);sum+=x.count;if(!n(sum))return false;}
 return sum===s.opportunities_total;
}
export async function readRadarSnapshot(pool){
 let client;
 try{
   client=await pool.connect();await client.query('BEGIN READ ONLY');
   const result=await client.query('SELECT snapshot_sha256,captured_at,payload FROM public.radar_aggregate_snapshot_lab ORDER BY captured_at DESC,snapshot_sha256 ASC LIMIT 1');
   if(result.rows.length!==1)throw Error('no confirmed snapshot');
   const row=result.rows[0], payload=row.payload;
   if(typeof payload!=='string'||Buffer.byteLength(payload)>16384||typeof row.snapshot_sha256!=='string'||createHash('sha256').update(payload).digest('hex')!==row.snapshot_sha256)throw Error('unconfirmed snapshot');
   const summary=JSON.parse(payload);
   if(!validRadarSummary(summary)||JSON.stringify(summary)!==payload)throw Error('invalid aggregate');
   const captured=new Date(row.captured_at);if(!Number.isFinite(captured.getTime()))throw Error('invalid capture time');
   await client.query('ROLLBACK');
   return {state:'complete',snapshot_sha256:row.snapshot_sha256,captured_at:captured.toISOString(),summary};
 }catch{if(client){client.release(true);client=null;}return null;}
 finally{client?.release();}
}
