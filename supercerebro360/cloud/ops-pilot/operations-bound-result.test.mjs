import {verifyBoundWorkerResult} from './operations-bound-result.mjs';
function runAcceptance(verify) {
  const make=()=>{
    const hash="a".repeat(64);
    return {order:{id:"order-1",requestId:"request-1",batch:"batch-1",scope:"bounded_worker_pilot",ownerApproved:true,slot:29,worker:"synthetic-worker",receivedAt:100},
      binding:{orderId:"order-1",requestId:"request-1",batch:"batch-1",slot:29,threadId:"synthetic-worker",turnId:"turn-1",dispatchedAt:101},
      readback:{slot:29,worker:"synthetic-worker",turnId:"turn-1",batch:"batch-1",dispatchedAt:101,observedAt:109,state:"completed",receipt:{source:"authorized_worker_runtime",state:"completed",worker:"synthetic-worker",slot:29,turnId:"turn-1",batch:"batch-1",receipt:"receipt-1",resultRef:"artifact-1",resultDigest:hash,startedAt:102,finishedAt:108}},
      artifact:{resultRef:"artifact-1",orderId:"order-1",turnId:"turn-1",worker:"synthetic-worker",sha256:hash,bytes:123,observedAt:110}};
  };
  const cases=[
    ["same-order completion",x=>{},true,undefined],
    ["different approved order",x=>{x.binding.orderId="other";},false,"dispatch_binding_unverified"],
    ["different panel request",x=>{x.binding.requestId="other";},false,"dispatch_binding_unverified"],
    ["different worker turn",x=>{x.readback.turnId="other";},false,"readback_mismatch"],
    ["unapproved order",x=>{x.order.ownerApproved=false;},false,"owner_order_unverified"],
    ["quota cannot pass",x=>{x.readback.state="blocked_quota";x.readback.receipt=null;},false,"blocked_quota"],
    ["receipt before dispatch",x=>{x.readback.receipt.startedAt=100;},false,"runtime_receipt_unverified"],
    ["different artifact hash",x=>{x.artifact.sha256="b".repeat(64);},false,"artifact_readback_unverified"],
    ["artifact from another order",x=>{x.artifact.orderId="other";},false,"artifact_readback_unverified"],
    ["missing actual artifact",x=>{x.artifact=null;},false,"artifact_readback_unverified"],
    ["received is not result",x=>{x.readback.state="received";x.readback.receipt=null;},false,"terminal_result_pending"]
  ];
  for(const [name,mutate,expected,reason] of cases){const x=make();mutate(x);const r=verify(x);if(r.verified!==expected||r.reason!==reason||r.massStartEnabled!==false||(expected&&r.panelVerified!==false))throw Error("failed: "+name)}
  return cases.length;
}
console.log('OPS40_BOUND_RESULT_PASS cases='+runAcceptance(verifyBoundWorkerResult));
