// Laboratory only. Trusted host supplies policy; probe is a bounded, fixed text challenge to a loopback OpenAI-compatible server. A matching reported model is not cryptographic identity or a benchmark. Never send user data. Tests below use synthetic responses; HTTP transport still requires integration verification.
function probeRequest(policy, nonce) {
  if(!policy||policy.local!==true||policy.lab!==true||policy.costCop!==0||typeof policy.id!=="string"||!policy.id.trim()||typeof policy.revision!=="string"||!policy.revision.trim()||typeof policy.model!=="string"||!policy.model.trim()||!Number.isInteger(policy.port)||policy.port<1024||policy.port>65535||typeof nonce!=="string"||!/^[a-f0-9]{32}$/.test(nonce))throw Error("invalid_local_probe_policy");
  return {url:`http://127.0.0.1:${policy.port}/v1/chat/completions`,body:{model:policy.model,messages:[{role:"user",content:`Return exactly this token and nothing else: ${nonce}`}],max_tokens:64,temperature:0,stream:false}};
}
function validateProbeResponse(policy, nonce, response, atMs, receipt) {
  if(!Number.isSafeInteger(atMs)||atMs<0||typeof receipt!=="string"||!receipt.trim()||response?.model!==policy.model||!Array.isArray(response.choices)||response.choices.length!==1||response.choices[0]?.message?.role!=="assistant"||response.choices[0]?.message?.content?.trim?.()!==nonce)return null;
  return {id:policy.id,revision:policy.revision,kind:"live_probe",ok:true,atMs,receipt,capabilities:["text"]};
}
export async function probeLocalModel(policy) {
  const {randomBytes,createHash}=await import("node:crypto");
  const nonce=randomBytes(16).toString("hex");
  const req=probeRequest(policy,nonce);
  const deadline=AbortSignal.timeout(10000);
  try {
    const res=await fetch(req.url,{method:"POST",redirect:"error",signal:deadline,headers:{"content-type":"application/json"},body:JSON.stringify(req.body)});
    if(!res.ok||!res.body)return null;
    const reader=res.body.getReader();
    let size=0;const chunks=[];
    try{
      for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>65536){await reader.cancel();return null;}chunks.push(value);}
    }finally{reader.releaseLock();}
    const bytes=Buffer.concat(chunks);const parsed=JSON.parse(bytes.toString("utf8"));
    const receipt="local-http-sha256:"+createHash("sha256").update(JSON.stringify({request:req.body,model:policy.model,revision:policy.revision})).update(bytes).digest("hex");
    return validateProbeResponse(policy,nonce,parsed,Date.now(),receipt);
  }catch{return null;}
}
export function protocolSelfTest() {
 const p={id:"fixture",revision:"fixture-v1",model:"fixture-model",local:true,lab:true,costCop:0,port:11434};
 const n="1234567890abcdef1234567890abcdef"; const response={model:p.model,choices:[{message:{role:"assistant",content:n}}]};
 const deny=(fn)=>{try{fn();return false}catch{return true}};
 const checks=[
 ["loopback only",probeRequest({...p,url:"https://example.com"},n).url==="http://127.0.0.1:11434/v1/chat/completions"],
 ["fixed text challenge",probeRequest(p,n).body.messages[0].content.endsWith(n)],
 ["paid denied",deny(()=>probeRequest({...p,costCop:1},n))],
 ["remote denied",deny(()=>probeRequest({...p,local:false},n))],
 ["production denied",deny(()=>probeRequest({...p,lab:false},n))],
 ["invalid port denied",deny(()=>probeRequest({...p,port:80},n))],
 ["invalid challenge denied",deny(()=>probeRequest(p,"bad"))],
 ["valid response",validateProbeResponse(p,n,response,1000,"fixture")?.capabilities.join()==="text"],
 ["wrong model denied",validateProbeResponse(p,n,{...response,model:"other"},1000,"fixture")===null],
 ["wrong answer denied",validateProbeResponse(p,n,{...response,choices:[{message:{role:"assistant",content:"wrong"}}]},1000,"fixture")===null],
 ["missing receipt denied",validateProbeResponse(p,n,response,1000,"")===null],
 ["ambiguous choices denied",validateProbeResponse(p,n,{...response,choices:[...response.choices,...response.choices]},1000,"fixture")===null]
 ];
 if(checks.some(c=>!c[1]))throw Error(JSON.stringify(checks));
 return checks.map(c=>c[0]);
}
