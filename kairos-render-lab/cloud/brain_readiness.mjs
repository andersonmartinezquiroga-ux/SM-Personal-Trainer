// Browser adapter for the existing protected brain function. No secrets stored.
// Only owner-authenticated diagnostics. Never call inference or claim an agent is running.
const PATH="/functions/v1/sjm_brain_hybrid_v1";
export async function inspectBrain({base,accessToken,publicKey,request=fetch}){
  const url=new URL(base);
  if(url.protocol!=="https:"||url.hostname!=="dfqjwlsgqetyxdrsuviy.supabase.co"||url.port||url.username||url.password||url.pathname!=="/"||url.search||url.hash) throw new Error("endpoint not allowed");
  if(typeof accessToken!=="string"||!accessToken||typeof publicKey!=="string"||!publicKey) return {state:"owner_session_required",inference_verified:false};
  async function diagnostic(action){
    const response=await request(url.origin+PATH,{method:"POST",redirect:"error",cache:"no-store",headers:{"Content-Type":"application/json",Authorization:"Bearer "+accessToken,apikey:publicKey},body:JSON.stringify({action}),signal:AbortSignal.timeout(25000)});
    if(response.status===401||response.status===403) return {denied:true};
    if(!response.ok) return {unavailable:true};
    return await response.json();
  }
  try{
    const status=await diagnostic("status");
    if(status.denied) return {state:"owner_authorization_required",inference_verified:false};
    if(status.ok!==true||status.component!=="SJM_BRAIN_HYBRID_V1") return {state:"status_unverified",inference_verified:false};
    const tests=await diagnostic("independent_self_test");
    const validated=tests.ok===true&&tests.component==="SJM_INDEPENDENT_ADAPTER_V1"&&Array.isArray(tests.tests)&&tests.tests.length>0&&tests.tests.every(t=>t.pass===true)&&tests.externalRequestsMade===0&&tests.executedActions===0;
    return {state:!validated?"diagnostics_unverified":status.independent_model_configured===true&&tests.serverConfigured===true?"configured_cost_unverified":"model_not_verified",diagnostics_passed:validated,model_configured:status.independent_model_configured===true,inference_verified:false,autonomy_verified:false,cost_verified:false};
  }catch{return {state:"connection_unverified",inference_verified:false};}
}
