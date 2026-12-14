import {verifyBoundWorkerResult} from './operations-bound-result.mjs';
function runAcceptance(verify) {
  const make=()=>{
    const hash="a".repeat(64), orderId="1".repeat(64), ref="deliverables/"+orderId+"/1/index.html";
    return {order:{id:orderId,requestId:"request-1",batch:"batch-1",scope:"bounded_worker_pilot",ownerApproved:true,slot:29,worker:"synthetic-worker",receivedAt:100},
      binding:{orderId:orderId,requestId:"request-1",batch:"batch-1",slot:29,threadId:"synthetic-worker",turnId:"turn-1",dispatchedAt:101},
      readback:{slot:29,worker:"synthetic-worker",turnId:"turn-1",batch:"batch-1",dispatchedAt:101,observedAt:109,state:"completed",receipt:{source:"authorized_worker_runtime",state:"completed",worker:"synthetic-worker",slot:29,turnId:"turn-1",batch:"batch-1",receipt:"receipt-1",resultRef:ref,resultDigest:hash,startedAt:102,finishedAt:108}},
      artifact:{resultRef:ref,orderId:orderId,turnId:"turn-1",worker:"synthetic-worker",sha256:hash,bytes:123,observedAt:110}};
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
  // Same digest and mutually consistent metadata are insufficient if the
  // reference points outside the immutable order or names a different type.
  let checked=0;
  for(let slot=1;slot<=40;slot++){
    for(const [kind,name,mime] of [["work01_html","index.html","text/html"],["work_document_text","documento.txt","text/plain"]]){
      const id=slot.toString(16).padStart(64,"0");
      const ref="deliverables/"+id+"/1/"+name;
      for(const [label,path,type,format,size,expected] of [
        ["canonical",ref,kind,mime,1000000,true],
        ["other order",ref.replace(id,"f".repeat(64)),kind,mime,123,false],
        ["second attempt",ref.replace("/1/","/2/"),kind,mime,123,false],
        ["wrong filename",ref.replace(name,name==="index.html"?"documento.txt":"index.html"),kind,mime,123,false],
        ["unknown kind",ref,"other",mime,123,false],
        ["wrong media",ref,kind,"application/pdf",123,false],
        ["path alias",ref.replace(name,"../1/"+name),kind,mime,123,false],
        ["oversize",ref,kind,mime,1000001,false]
      ]){
        const x=make();
        for(const row of [x.order,x.binding,x.readback,x.readback.receipt])row.slot=slot;
        x.order.id=x.binding.orderId=x.artifact.orderId=id;
        x.binding.artifactKind=type;
        x.readback.receipt.resultRef=x.artifact.resultRef=path;
        x.artifact.mediaType=format;
        x.artifact.bytes=size;
        const result=verify(x);
        if(result.verified!==expected||result.massStartEnabled!==false||
           (!expected&&result.reason!=="artifact_readback_unverified"))throw Error(label+" slot "+slot);
        checked++;
      }
    }
  }
  return cases.length+checked;
}
console.log('OPS40_BOUND_RESULT_PASS cases='+runAcceptance(verifyBoundWorkerResult));

