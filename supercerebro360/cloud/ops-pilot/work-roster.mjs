// Server-only audit of already collected evidence. No dispatch, transport or database.
// Caller supplies the trusted roster, immutable evidence and a private verifier.
// Never use the number of completed runtime receipts to certify owner delivery.
import {normalizeWorkerReadback,summarizeWorkerBatch} from './operations-worker-readback.mjs';
import {acceptOnePilot} from './sc-final-pilot-acceptance.mjs';

const closed=Object.freeze({state:'unverified',expected:40,verified:0,unverified:40,
  allVerified:false,massStartEnabled:false,dispatchAllowed:false});

export async function auditRoster(batch,entries,{mode='lab',attestLive}={}){
 try{
  if(!Array.isArray(entries)||entries.length>40||!['lab','live'].includes(mode)||
    (mode==='live'&&typeof attestLive!=='function'))return closed;
  const roster=structuredClone(batch);
  summarizeWorkerBatch(roster,[]);
  const workers=new Map(roster.roster.map(r=>[r.slot,r.worker]));
  const unique=new Set(),snapshots=[],outcomes=[];
  // Validate the complete set before consulting an attester for any position.
  for(const entry of entries){
   if(!Buffer.isBuffer(entry?.artifact?.bytes)||entry.artifact.bytes.length>1000000)return closed;
   const e=structuredClone(entry);
   e.artifact.bytes=Buffer.from(e.artifact.bytes);
   const b=e.binding;
   if(e.evidenceClass!==(mode==='lab'?'synthetic':'live_panel_candidate')||
      b.batch!==roster.id||!workers.has(b.slot)||workers.get(b.slot)!==b.threadId||
      b.dispatchedAt<roster.startedAt||e.observedAt>roster.observedAt)return closed;
   for(const key of ['slot','turnId','commandId','requestId','orderId','attemptId','receiptId']){
    const value=key==='receiptId'?e.admission.receiptId:b[key];
    const token=JSON.stringify([key,value]);
    if(unique.has(token))return closed;
    unique.add(token);
   }
   snapshots.push(e);
   outcomes.push(normalizeWorkerReadback(b,e.native,e.runtime,e.observedAt));
  }
  const runtime=summarizeWorkerBatch(roster,outcomes);
  let passed=0;
  for(const e of snapshots){
   const verdict=await acceptOnePilot(e,{mode,attestLive});
   if(mode==='live'?verdict.liveAccepted:verdict.status==='lab_contract_pass')passed++;
  }
  const verified=mode==='live'?passed:0;
  return Object.freeze({...closed,state:mode==='live'?'live_review':'lab_review',
    runtimeCompleted:runtime.completed,labPassed:mode==='lab'?passed:0,
    verified,unverified:40-verified,allVerified:verified===40&&runtime.completed===40});
 }catch{return closed;}
}
