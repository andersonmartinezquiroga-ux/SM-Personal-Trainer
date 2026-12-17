// One-shot aggregation and publication contract. No tokens, no timer, no provider SDK.
// Host injects already-authorized source and a strictly scoped writer (if approved).
import {createHash} from 'node:crypto';
const statuses=['Archivada','Bloqueada','Consulta enviada','Identificada','No elegible','Pendiente respuesta','Postulación enviada con acuse','Requiere autorización','Respuesta recibida','Verificando requisitos'];
const allowed=new Set(statuses), nn=n=>Number.isSafeInteger(n)&&n>=0;
const reject=()=>{throw Error('incomplete or inconsistent Radar observation')};
export async function captureRadarAggregate({readOpportunityPage,readHistoricalCount,clock=Date.now,pageBudget=15}){
 if(!Number.isInteger(pageBudget)||pageBudget<1||pageBudget>50)reject();
 const start=clock();if(!Number.isFinite(start))reject();
 const historyFirst=await readHistoricalCount();if(!nn(historyFirst))reject();
 let cursor=null,total=null,pages=0;const seen=new Set(),cursors=new Set(),counts=new Map();
 do{
  if(++pages>pageBudget)reject();
  const result=await readOpportunityPage(cursor);
  if(!result||!nn(result.total)||!Array.isArray(result.records))reject();
  if(total===null)total=result.total;else if(total!==result.total)reject();
  for(const record of result.records){
   if(typeof record?.id!=='string'||!record.id||seen.has(record.id)||!allowed.has(record.status))reject();
   seen.add(record.id);counts.set(record.status,(counts.get(record.status)||0)+1);
  }
  cursor=result.nextCursor??null;
  if(cursor!==null&&(typeof cursor!=='string'||!cursor||cursors.has(cursor)||result.records.length===0))reject();
  if(cursor!==null)cursors.add(cursor);
 }while(cursor!==null);
 const historyLast=await readHistoricalCount(),end=clock();
 if(seen.size!==total||historyLast!==historyFirst||!Number.isFinite(end)||end<start||end-start>120000)reject();
 const summary={schema:1,source:'Airtable',historical_records:historyLast,opportunities_total:total,opportunity_statuses:statuses.filter(s=>counts.has(s)).map(status=>({status,count:counts.get(status)})),scope:'aggregate_only',individual_receipts_verified:false,dispatchAuthorized:false};
 const payload=JSON.stringify(summary);
 if(Buffer.byteLength(payload)>16384)reject();
 return {snapshot_sha256:createHash('sha256').update(payload).digest('hex'),captured_at:new Date(end).toISOString(),payload,pages};
}
// Reuse immutable content identity. The observed-at time can only move forward.
// If content reappears after an intervening state, reuse its digest rather than duplicate it.
// Reader's ORDER BY captured_at DESC remains the latest-observed-state selector.
export const publishSQL=`INSERT INTO public.radar_aggregate_snapshot_lab (snapshot_sha256,captured_at,payload)
VALUES ($1,$2,$3)
ON CONFLICT(snapshot_sha256) DO UPDATE SET captured_at=EXCLUDED.captured_at
WHERE radar_aggregate_snapshot_lab.payload=EXCLUDED.payload
AND radar_aggregate_snapshot_lab.captured_at<EXCLUDED.captured_at
RETURNING snapshot_sha256,captured_at`;
export function publicationParameters(observation, now=Date.now()){
 const {snapshot_sha256,captured_at,payload}=observation??{};
 const when=Date.parse(captured_at);
 if(typeof payload!=='string'||Buffer.byteLength(payload)>16384||createHash('sha256').update(payload).digest('hex')!==snapshot_sha256||!Number.isFinite(when)||when>now+300000||now-when>600000)reject();
 let s;try{s=JSON.parse(payload)}catch{reject()}
 const exact=(o,k)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===k.length&&k.every(x=>Object.hasOwn(o,x));
 if(!exact(s,['schema','source','historical_records','opportunities_total','opportunity_statuses','scope','individual_receipts_verified','dispatchAuthorized'])||s.schema!==1||s.source!=='Airtable'||s.scope!=='aggregate_only'||s.individual_receipts_verified!==false||s.dispatchAuthorized!==false||!nn(s.historical_records)||!nn(s.opportunities_total)||!Array.isArray(s.opportunity_statuses))reject();
 let count=0,idx=-1;
 for(const row of s.opportunity_statuses){
  const next=statuses.indexOf(row?.status);
  if(!exact(row,['status','count'])||next<=idx||!nn(row.count)||row.count===0)reject();
  idx=next;count+=row.count;
 }
 if(!nn(count)||count!==s.opportunities_total||JSON.stringify(s)!==payload)reject();
 return [snapshot_sha256,new Date(when).toISOString(),payload];
}
export async function publishObservation({approvedWriter,observation,clock=Date.now}){
 // No implicit writer, no privileged credential lookup and no write from the viewer.
 if(typeof approvedWriter!=='function')throw Error('scoped writer is not available');
 const args=publicationParameters(observation,clock());
 return approvedWriter(publishSQL,args);
}
