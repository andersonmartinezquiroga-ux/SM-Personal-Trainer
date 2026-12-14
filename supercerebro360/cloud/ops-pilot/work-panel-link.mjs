// Server-side, read-only. Never provide any input to this module from browser JSON.
// A trusted owner handler supplies exactly one immutable private binding, not a roster.
import {createHash} from 'node:crypto';
import {normalizeWorkerReadback} from './operations-worker-readback.mjs';

const hex=x=>typeof x==='string' && /^[a-f0-9]{64}$/.test(x);
const hash=x=>createHash('sha256').update(x).digest('hex');
const outcomes=new Set(['received','running','blocked_quota','completed']);
const view=state=>Object.freeze({state,executionVerified:['running','completed'].includes(state),
  resultVerified:state==='completed',massStartEnabled:false});
const unknown=()=>view('unverified');
const same=(a,b)=>a?.slot===b.slot && a.threadId===b.threadId && a.turnId===b.turnId &&
  a.batch===b.batch && a.orderId===b.orderId && a.dispatchedAt===b.dispatchedAt;

// panel is the existing private server-side order snapshot, not a client assertion.
// runtime is an independently obtained WORK01 receipt. The native turn can have
// a different identifier from the local order. Neither may be inferred from the other.
export function singleWorkerLink(binding) {
  if(!binding || Array.isArray(binding) || !hex(binding.orderId) ||
     !Number.isInteger(binding.slot)||binding.slot<1||binding.slot>40||
     ![binding.threadId,binding.turnId,binding.batch].every(t=>typeof t==='string'&&t.trim()===t&&t.length>0&&t.length<=512)||
     !Number.isSafeInteger(binding.dispatchedAt)||binding.dispatchedAt<0)
    throw Error('missing_single_binding');
  // Optional allowlisted artifact kind comes from the owner's immutable server binding.
  // Maintain the previous HTML default; do not accept a path from the panel or runtime.
  const resultName=binding.artifactKind===undefined||binding.artifactKind==='work01_html'?'index.html':
    binding.artifactKind==='work_document_text'?'documento.txt':null;
  if(!resultName)throw Error('invalid_artifact_kind');
  const b=Object.freeze({...binding});
  let last=null;
  return function read({panel,native,runtime,observedAt,artifact}={}){
    const turn=native?.latestTurn;
    if(!same(panel,b)||turn?.orderId!==b.orderId||turn.batch!==b.batch||
       (last && observedAt<last.time))return unknown();
    const normalized=normalizeWorkerReadback(b,native,runtime,observedAt);
    const state=normalized.state;
    if(!outcomes.has(state)||panel.state!==state)return unknown();
    if(last && last.state!==state && (['completed','blocked_quota'].includes(last.state)||
       (last.state==='running' && state!=='completed')))return unknown();
    if(last?.started!=null && (runtime?.startedAt!==last.started||turn.startedAt!==last.nativeStart))
      return unknown();
    const received=turn.receivedAt??turn.createdAt;
    if(received!=null&&(!Number.isSafeInteger(received)||received<b.dispatchedAt||
       received>observedAt||(turn.startedAt!=null&&received>turn.startedAt)))return unknown();
    if(last?.received!=null && ((received!=null&&received!==last.received)||
       (turn.startedAt!=null&&turn.startedAt<last.received)))return unknown();
    if(state!=='completed' && (artifact!=null||panel.resultDigest!=null||panel.resultRef!=null||
       turn.resultDigest!=null||turn.resultRef!=null))return unknown();
    if(state==='received'||state==='blocked_quota'){
      if(panel.receipt!== (normalized.receipt?.receipt??null))return unknown();
    }else{
      const final=state==='completed';
      const proof=(final?'work01-result:':'work01-claim:')+b.orderId;
      if(runtime.orderId!==b.orderId||runtime.slot!==b.slot||runtime.receipt!==proof||
         panel.receipt!==proof||runtime.attempts!==1)return unknown();
      if(final){
        const ref='deliverables/'+b.orderId+'/1/'+resultName;
        if(!Buffer.isBuffer(artifact)||!artifact.length||artifact.length>1000000||
           runtime.resultRef!==ref||panel.resultRef!==ref||
           runtime.resultDigest!==hash(artifact)||panel.resultDigest!==runtime.resultDigest||
           (turn.resultDigest!=null&&turn.resultDigest!==runtime.resultDigest)||
           (turn.resultRef!=null&&turn.resultRef!==ref)||
           (last?.digest && (last.digest!==runtime.resultDigest||last.finished!==runtime.finishedAt)))
          return unknown();
      }
    }
    last={state,time:observedAt,received:received??last?.received,started:runtime?.startedAt,
      nativeStart:turn.startedAt,digest:runtime?.resultDigest,finished:runtime?.finishedAt};
    return view(state);
  };
}

// Compare the one existing public CI output, without exposing its synthetic ID.
// This log did not contain an authenticated native turn or a private panel record.
export function checkPriorCi(row){
  if(!hex(row?.orderId)||hash(row.orderId)!=='1baef847ef0be401018c7e0fe4666ee30119336e23879bbd2b49b76d400f11dd'||
     row.slot!==1||row.executor!=='existing WORK01 local runtime'||row.attempts!==1||
     row.scope!=='local_synthetic_order_no_external_action'||row.liveChatThreadVerified!==false||
     row.artifact!=='deliverables/'+row.orderId+'/1/index.html'||
     row.sha256!=='fc077fd4fb7d07e3ca89d34ab64537739e07bbbcde6054b4d6b08e2c5bf6ae74'||
     JSON.stringify(row.states)!=='["received","running","completed"]')
    throw Error('ci_mismatch');
  return {ciRun:49280130483,localReceiptMatched:true,nativeTurnVerified:false,panelVerified:false};
}
