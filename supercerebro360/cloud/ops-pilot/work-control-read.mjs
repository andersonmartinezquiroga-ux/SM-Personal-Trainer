// Private diagnostic only. Host verifies original owner and native identity.
// Never create a live admission or promote a held receipt to completion.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {crosscheckPanel} from './work-panel-crosscheck.mjs';
const query=readFileSync(new URL('./work-control-read.sql',import.meta.url),'utf8');
const view=state=>Object.freeze({state,executionVerified:false,resultVerified:false,
  liveAccepted:false,dispatchAllowed:false,massStartEnabled:false});
const unknown=view('readback_required');
export async function checkHeldReceipt(source,host){
 try{
  if(!Buffer.isBuffer(source?.artifact?.bytes)||source.artifact.bytes.length>1000000)return unknown;
  const e=structuredClone(source);
  e.artifact.bytes=Buffer.from(e.artifact.bytes);
  const b=Object.freeze({...e.binding});
  const uuid='[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}';
  if(!new RegExp('^sjm-ops40-panel-pilot-v1-'+uuid+'-'+uuid+'$').test(b.requestId)||
     !new RegExp('^'+uuid+'$').test(b.attemptId))return unknown;
  const mode=e.evidenceClass==='synthetic'?'lab':'live';
  // This reader only corroborates an EXISTING independent panel snapshot.
  const checked=await crosscheckPanel(e,{...host,mode});
  if(mode==='live'?!checked.liveAccepted:checked.status!=='lab_contract_pass')return unknown;
  const digest=await host.nativeDigest(b,mode);
  if(typeof digest!=='string'||!/^[a-f0-9]{64}$/.test(digest))return unknown;
  const hash=createHash('sha256').update(e.artifact.bytes).digest('hex');
  const args=[b.commandId,b.requestId,b.attemptId,digest,hash,
     e.admission.acceptedAt,e.native.latestTurn.completedAt];
  const {rows}=await host.readOnly(query,args,mode);
  return Array.isArray(rows)&&rows.length===1&&rows[0].decision==='held_receipt_match'
    ?view(mode==='lab'?'lab_held_match':'held_needs_authorization'):unknown;
 }catch{return unknown;}
}
