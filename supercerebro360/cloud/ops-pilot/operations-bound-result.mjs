// OPS40: validate the same approved order, native turn and independently read artifact.
// Trusted backend inputs only; no new dispatch, authentication or permissions.
export function verifyBoundWorkerResult({order,binding,readback,artifact}={}) {
  // Backend-only: all four records must originate in existing trusted server readers.
  // This function does not authenticate them, dispatch, persist or enable the panel.
  const id=v=>typeof v==="string"&&v.length>0&&v.length<=512&&v.trim()===v;
  const time=v=>Number.isSafeInteger(v)&&v>=0;
  const sha=v=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v);
  const blocked=reason=>({verified:false,reason,massStartEnabled:false});
  if(!order||!id(order.id)||!id(order.requestId)||!id(order.batch)||
     order.scope!=="bounded_worker_pilot"||order.ownerApproved!==true||
     !Number.isInteger(order.slot)||order.slot<1||order.slot>40||
     !id(order.worker)||!time(order.receivedAt))return blocked("owner_order_unverified");
  if(!binding||binding.orderId!==order.id||binding.requestId!==order.requestId||
     binding.batch!==order.batch||binding.slot!==order.slot||
     binding.threadId!==order.worker||!id(binding.turnId)||
     !time(binding.dispatchedAt)||binding.dispatchedAt<order.receivedAt)
    return blocked("dispatch_binding_unverified");
  if(!readback||readback.slot!==binding.slot||readback.worker!==binding.threadId||
     readback.turnId!==binding.turnId||readback.batch!==binding.batch||
     readback.dispatchedAt!==binding.dispatchedAt||!time(readback.observedAt)||
     readback.observedAt<binding.dispatchedAt)return blocked("readback_mismatch");
  if(readback.state==="blocked_quota"&&readback.receipt===null)return blocked("blocked_quota");
  if(readback.state!=="completed")return blocked("terminal_result_pending");
  const r=readback.receipt;
  if(!r||r.source!=="authorized_worker_runtime"||r.state!=="completed"||
     r.worker!==binding.threadId||r.slot!==binding.slot||r.turnId!==binding.turnId||
     r.batch!==binding.batch||!id(r.receipt)||!id(r.resultRef)||!sha(r.resultDigest)||
     !time(r.startedAt)||!time(r.finishedAt)||r.startedAt<binding.dispatchedAt||
     r.finishedAt<r.startedAt||r.finishedAt>readback.observedAt)
    return blocked("runtime_receipt_unverified");
  // Independent authorized artifact reader must hash the actual stored bytes.
  // Match singleWorkerLink's server-side allowlist and first attempt only.
  // Legacy readers omit mediaType. A supplied type must be the canonical MIME.
  const html=binding.artifactKind===undefined||binding.artifactKind==="work01_html";
  const name=html?"index.html":binding.artifactKind==="work_document_text"?"documento.txt":null;
  const media=html?"text/html":"text/plain";
  if(!artifact||!sha(order.id)||!name||r.resultRef!=="deliverables/"+order.id+"/1/"+name||
     (artifact.mediaType!==undefined&&artifact.mediaType!==media)||
     (r.mediaType!==undefined&&r.mediaType!==media)||
     artifact.resultRef!==r.resultRef||artifact.orderId!==order.id||
     artifact.turnId!==binding.turnId||artifact.worker!==binding.threadId||
     !sha(artifact.sha256)||artifact.sha256!==r.resultDigest||
     !time(artifact.observedAt)||artifact.observedAt<r.finishedAt||
     !Number.isSafeInteger(artifact.bytes)||artifact.bytes<=0||artifact.bytes>1000000)
    return blocked("artifact_readback_unverified");
  return {verified:true,scope:"one_worker_result_only",orderId:order.id,
     requestId:order.requestId,slot:order.slot,batch:order.batch,
     worker:order.worker,turnId:binding.turnId,receiptId:r.receipt,
     sha256:artifact.sha256,bytes:artifact.bytes,
     panelVerified:false,massStartEnabled:false};
}

