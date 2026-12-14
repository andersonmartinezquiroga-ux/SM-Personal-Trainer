// Acceptance only. Backend-private; no admission, dispatch, storage or panel writes.
// Adapt existing trusted owner/queue/native/runtime/artifact readers to this contract.
// The live attester is supplied by the authorized host, never by a browser or fixture.
import {createHash} from 'node:crypto';
import {normalizeWorkerReadback} from './operations-worker-readback.mjs';
import {verifyBoundWorkerResult} from './operations-bound-result.mjs';
import {singleWorkerLink} from './work-panel-link.mjs';

const id=x=>typeof x==='string'&&x.length>0&&x.length<=512&&x.trim()===x;
const epoch=x=>Number.isSafeInteger(x)&&x>=0;
const same=(a,b,keys)=>a!=null&&b!=null&&keys.every(k=>a[k]===b[k]);
const view=(status,reason)=>Object.freeze({status,reason,
  liveAccepted:status==='live_accepted',massStartEnabled:false,
  dispatchAllowed:false,rollback:'preserve_attempt_read_only'});
const stop=r=>view('stop',r);
const pending=r=>view('pending',r);

// Evidence is an immutable, server-side snapshot; actual host verifies its provenance.
// The lab mode can never report live acceptance, even with a positive injected attester.
export async function acceptOnePilot(e,{mode='lab',attestLive}={}){
  if(!['lab','live'].includes(mode)||!e||typeof e!=='object')return stop('invalid_input');
  if(mode==='live'&&e.evidenceClass!=='live_panel_candidate')return stop('live_evidence_required');
  const {order,binding,admission,panel,native,runtime,artifact,observedAt,ownerView,controls}=e;
  if(!controls||controls.costCOP!==0||controls.paused!==false||
     controls.externalAction!==false||controls.massStartEnabled!==false||
     controls.additionalPermissions!==false||controls.pilotCap!==1)
    return stop('safety_precondition');
  if(!order||order.origin!=='owner_panel'||order.ownerApproved!==true||
     order.scope!=='bounded_worker_pilot'||!id(order.requestId)||
     !Number.isSafeInteger(order.commandId)||order.commandId<=0||!epoch(order.receivedAt))
    return stop('owner_panel_order_required');
  if(admission?.state==='native_admission_unknown')return stop('uncertain_send_no_retry');
  if(admission?.state==='blocked_quota')return stop('quota_no_retry');
  if(order.state==='queued'||order.state==='held')return pending('queue_is_not_execution');
  if(!binding||!same(binding,order,['commandId','requestId','batch','slot'])||
     binding.orderId!==order.id||binding.threadId!==order.worker||
     !id(binding.attemptId)||!epoch(binding.dispatchedAt)||binding.dispatchedAt<order.receivedAt)
    return stop('order_binding_mismatch');
  if(!admission||admission.state==='native_admission_unknown')return stop('uncertain_send_no_retry');
  if(admission.state==='blocked_quota')return stop('quota_no_retry');
  if(admission.source!=='authoritative_native_admission'||admission.state!=='accepted'||
     !same(admission,binding,['commandId','requestId','batch','slot','threadId','turnId','attemptId'])||
     !id(admission.receiptId)||!epoch(admission.acceptedAt)||admission.acceptedAt<binding.dispatchedAt||
     !epoch(observedAt)||admission.acceptedAt>observedAt)
    return stop('authoritative_native_binding_required');
  if(!same(panel,binding,['commandId','requestId','batch','slot','threadId','turnId','orderId','dispatchedAt']))
    return stop('panel_snapshot_mismatch');
  if(native?.latestTurn?.startedAt!=null&&native.latestTurn.startedAt<admission.acceptedAt)
    return stop('native_timeline_mismatch');
  const readback=normalizeWorkerReadback(binding,native,runtime,observedAt);
  if(readback.state==='blocked_quota')return stop('quota_no_retry');
  if(readback.state==='received'||readback.state==='running')
    return pending('terminal_result_required');
  if(readback.state!=='completed')return stop('native_result_unverified');
  // Only a completed owner order can advance to final attestation.
  const exact=['commandId','requestId','batch','slot','threadId','turnId','orderId',
    'attemptId','artifactKind','dispatchedAt'];
  if(order.state!=='completed'||![admission,panel,runtime].every(row=>same(row,binding,exact)))
    return stop('terminal_identity_mismatch');
  const received=native.latestTurn.receivedAt??native.latestTurn.createdAt;
  if(!epoch(received)||received<admission.acceptedAt||
     (artifact?.observedAt!=null&&artifact.observedAt>observedAt))
    return stop('terminal_timeline_mismatch');
  if((runtime.mediaType!==undefined&&runtime.mediaType!==
      (binding.artifactKind==='work_document_text'?'text/plain':'text/html')))
    return stop('unexpected_media_type');
  if(!artifact||!Buffer.isBuffer(artifact.bytes)||artifact.bytes.length===0||
     artifact.bytes.length>1000000||artifact.reader!=='independent_authorized_artifact_reader')
    return stop('actual_artifact_required');
  const sha256=createHash('sha256').update(artifact.bytes).digest('hex');
  const proof=verifyBoundWorkerResult({order,binding,readback,artifact:{
    resultRef:artifact.resultRef,orderId:artifact.orderId,turnId:artifact.turnId,
    worker:artifact.worker,mediaType:artifact.mediaType,observedAt:artifact.observedAt,bytes:artifact.bytes.length,sha256}});
  if(!proof.verified)return stop('same_order_result_not_verified');
  let link;
  try{link=singleWorkerLink(binding)({panel,native,runtime,observedAt,artifact:artifact.bytes});}
  catch{return stop('panel_result_not_verified');}
  if(link.state!=='completed'||link.resultVerified!==true)return stop('panel_result_not_verified');
  // Compare actual owner-facing response against its allowlisted public projection.
  // No raw evidence, IDs, artifact text, hashes or internal paths leave this gate.
  const keys=['executionVerified','massStartEnabled','resultVerified','state'];
  if(!ownerView||Object.keys(ownerView).sort().join(',')!==keys.join(',')||
     !same(ownerView,link,keys))return stop('owner_view_not_verified');
  if(mode==='lab')return view('lab_contract_pass','synthetic_never_live');
  // This function cannot independently authenticate any of these inputs. The existing
  // host must attest the same immutable snapshot, including actual owner panel delivery,
  // provider-native admission and runtime, independently read bytes, and one dispatch.
  // A fixture, source-review record or history guess must never be attested as live.
  if(typeof attestLive!=='function')return pending('authorized_live_attester_missing');
  try{if(await attestLive(e)!==true)return stop('live_provenance_unverified');}
  catch{return stop('live_provenance_unverified');}
  return view('live_accepted','single_pilot_only');
}

