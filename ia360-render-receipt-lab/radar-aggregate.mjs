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
// Fixed vocabulary only: never report SQL, payload, host, credentials or raw errors.
export function radarFailureCategory(error,phase){
 const code=error?.code;
 if(code==='28P01'||code==='28000')return 'database_authentication';
 if(code==='42501')return 'database_permission';
 if(code==='42P01'||code==='3D000')return 'database_schema';
 if(code==='53000'||code==='53300'||code==='53400')return 'database_capacity';
 if(['CERT_HAS_EXPIRED','UNABLE_TO_VERIFY_LEAF_SIGNATURE','ERR_TLS_CERT_ALTNAME_INVALID','SELF_SIGNED_CERT_IN_CHAIN','DEPTH_ZERO_SELF_SIGNED_CERT'].includes(code))return 'database_tls';
 if(['ENOTFOUND','EAI_AGAIN','ECONNREFUSED','ECONNRESET','ETIMEDOUT','EPIPE','08001','08003','08006','57P01','57P02','57P03','57014'].includes(code))return 'database_transport';
 return phase;
}
export async function readRadarSnapshot(pool,report=()=>{}){
 let client,phase='database_connect';
 const emit=category=>{try{report(category);}catch{}};
 try{
   client=await pool.connect();phase='database_begin';await client.query('BEGIN READ ONLY');
   phase='database_select';
   const result=await client.query('SELECT snapshot_sha256,captured_at,payload FROM public.radar_aggregate_snapshot_lab ORDER BY captured_at DESC,snapshot_sha256 ASC LIMIT 1');
   phase='snapshot_missing';
   if(result.rows.length!==1)throw Error('no confirmed snapshot');
   phase='snapshot_integrity';
   const row=result.rows[0], payload=row.payload;
   if(typeof payload!=='string'||Buffer.byteLength(payload)>16384||typeof row.snapshot_sha256!=='string'||createHash('sha256').update(payload).digest('hex')!==row.snapshot_sha256)throw Error('unconfirmed snapshot');
   phase='snapshot_format';
   const summary=JSON.parse(payload);
   if(!validRadarSummary(summary)||JSON.stringify(summary)!==payload)throw Error('invalid aggregate');
   const captured=new Date(row.captured_at);if(!Number.isFinite(captured.getTime()))throw Error('invalid capture time');
   phase='database_rollback';await client.query('ROLLBACK');
   emit('verified');
   return {state:'complete',snapshot_sha256:row.snapshot_sha256,captured_at:captured.toISOString(),summary};
 }catch(error){emit(radarFailureCategory(error,phase));if(client){client.release(true);client=null;}return null;}
 finally{client?.release();}
}
