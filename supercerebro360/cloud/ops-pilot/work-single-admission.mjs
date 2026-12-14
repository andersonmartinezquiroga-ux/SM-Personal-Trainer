// Isolated backend prototype. Never bind to a public RPC or to a production worker.
// The surface receives only a fixed action and key. All authority comes from the server.
import {createHash} from 'node:crypto';
import {recoverOne} from './work-recovery.mjs';
import {normalizeWorkerReadback} from './operations-worker-readback.mjs';
import {verifyBoundWorkerResult} from './operations-bound-result.mjs';

export const pilotKey='sjm-ops40-work-cola-unica-20261214';
const task='verify_one_text_artifact';
const instruction='Verificar un único comprobante de texto de laboratorio';
const scope='bounded_worker_pilot';
const sha=x=>createHash('sha256').update(x).digest('hex');
const reject=()=>{throw Error('pilot_denied');};
const flags={executionVerified:false,resultVerified:false,massStartEnabled:false};
const view=(state,commandId=null)=>Object.freeze({state,commandId,requestKey:pilotKey,...flags,
  executionVerified:state==='running'||state==='completed',resultVerified:state==='completed'});
const fields='id,request_key,instruction,intent,tool_code,action_code,target_scope,authorization_level,status';
const values=[pilotKey,instruction,task,'sjm_internal',task,scope,'owner_only'];
const lookup='SELECT '+fields+' FROM sjm_ops.command_jobs WHERE request_key=?';
const insert=`INSERT INTO sjm_ops.command_jobs
 (request_key,instruction,intent,tool_code,action_code,target_scope,authorization_level,status)
 VALUES (?,?,?,?,?,?,?,'queued') ON CONFLICT(request_key) DO NOTHING`;

// SQLite lab adapter for the existing queue contract. No schema creation or second queue.
export function onePilot({db,verifiedOwner,policy,worker,readMapping}){
  if(typeof worker!=='string'||!worker.trim()||worker.length>512)reject();
  const row=()=>{
    const r=db.prepare(lookup).get(pilotKey);
    if(!r)return null;
    if(!Number.isSafeInteger(r.id)||r.id<1||
       fields.split(',').slice(1,-1).some((key,i)=>r[key]!==values[i]))reject();
    return r;
  };
  function authorize(){
    // Trusted synchronous backend verification, never session fields in caller JSON.
    const owner=verifiedOwner();
    if(owner?.authenticated!==true||owner.sessionActive!==true||
       owner.emailConfirmed!==true||owner.uniqueAllowedOwner!==true||
       !owner.subject||typeof owner.subject!=='string'||owner.subject!==owner.allowedSubject)reject();
  }
  function admit(){
    db.exec('BEGIN IMMEDIATE');
    try{
      authorize();
      const existing=row();
      if(!existing){
        // Never mint a replacement ID when an older binding survives without its queue row.
        if(db.prepare("SELECT 1 FROM main.sqlite_schema WHERE type='table' AND name='work_recovery'").get())reject();
        const gate=policy(task);
        if(gate?.enabled!==true||gate.paused!==false||gate.costCOP!==0||
           gate.ownerApproved!==true||gate.externalAction!==false)reject();
        db.prepare(insert).run(...values);
      }
      const found=row();
      if(!found)reject();
      db.exec('COMMIT');
      return found;
    }catch(e){
      if(db.isTransaction)db.exec('ROLLBACK');
      throw e;
    }
  }
  function read(input){
    if(!input||Object.keys(input).sort().join(',')!=='action,requestKey'||
       input.requestKey!==pilotKey||!['request','receipt'].includes(input.action))reject();
    authorize();
    const r=input.action==='request'?admit():row();
    if(!r)return view('not_found');
    if(typeof readMapping==='function' &&
       db.prepare("SELECT 1 FROM main.sqlite_schema WHERE type='table' AND name='work_recovery'").get()){
      const saved=recoverOne(db,bound(r).binding).current();
      if(saved.readbackRequired)return view('readback_required',r.id);
      return view(saved.state,r.id);
    }
    // An existing queue row, even status=completed, is not a runtime receipt.
    return view(r.status==='queued'?'queued':
      ['blocked','failed','needs_authorization'].includes(r.status)?r.status:'readback_required',r.id);
  }

  // Server-only. A trusted mapping must independently attest both the numeric queue ID
  // and WORK01's original content ID. Never derive a native turn from the queue ID.
  function bound(r){
    if(!r||typeof readMapping!=='function')reject();
    const mapping=readMapping(r.id,pilotKey);
    if(mapping?.commandId!==r.id||mapping.requestId!==pilotKey||
       mapping.worker!==worker||mapping.slot!==1||mapping.scope!==scope||
       mapping.ownerApproved!==true||mapping.batch!==pilotKey+':'+r.id||
       !Number.isSafeInteger(mapping.receivedAt)||mapping.receivedAt<0)reject();
    const b=mapping.binding;
    if(!b||b.artifactKind!=='work_document_text'||b.requestId!==pilotKey||
       b.threadId!==worker||b.batch!==mapping.batch||b.slot!==1||
       b.orderId!==mapping.id||b.dispatchedAt<mapping.receivedAt)reject();
    return mapping;
  }
  function correlate(event,artifact){
    authorize();
    const r=row();
    const mapping=bound(r);
    const b=mapping.binding;
    if(!event?.panel||event.panel.commandId!==r.id||event.panel.requestId!==pilotKey)reject();
    const readback=normalizeWorkerReadback(b,event.native,event.runtime,event.observedAt);
    if(readback.state==='completed'){
      const proof=verifyBoundWorkerResult({order:mapping,binding:b,readback,artifact});
      if(!proof.verified||!Buffer.isBuffer(event.artifact)||artifact.bytes!==event.artifact.length||
         artifact.sha256!==sha(event.artifact))reject();
    }
    if(!['received','running','completed','blocked_quota'].includes(readback.state))
      return view('readback_required',r.id);
    const state=recoverOne(db,b,{initialize:true}).accept(event);
    if(state.readbackRequired||state.action==='ignored')return view('readback_required',r.id);
    return view(state.state,r.id);
  }
  return Object.freeze({read,correlate});
}

// The authenticated transport is supplied by the host. One request at most per
// invocation. Unknown outcomes issue only a receipt query with the identical key.
export async function fromOwnerSurface(transport,{resume=false}={}){
  const send=action=>transport(Object.freeze({action,requestKey:pilotKey}));
  const valid=r=>r&&r.requestKey===pilotKey&&Number.isSafeInteger(r.commandId)&&r.commandId>0&&
    r.executionVerified===(r.state==='running'||r.state==='completed')&&
    r.resultVerified===(r.state==='completed')&&r.massStartEnabled===false&&
    ['queued','blocked','failed','needs_authorization','readback_required','received','running','blocked_quota','completed'].includes(r.state);
  if(!resume){
    try{
      const r=await send('request');
      if(valid(r))return view(r.state,r.commandId);
    }catch(error){if(error?.message==='pilot_denied')throw error;}
  }
  try{
    const r=await send('receipt');
    if(valid(r))return view(r.state,r.commandId);
  }catch(error){if(error?.message==='pilot_denied')throw error;}
  return view('readback_required');
}
