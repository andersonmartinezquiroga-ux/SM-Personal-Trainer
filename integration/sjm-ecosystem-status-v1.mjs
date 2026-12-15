// Read-only adapter for the existing SJM Supabase owner session. No keys are stored.
// This module is not a worker and cannot submit applications or dispatch commands.
export async function readSjmEcosystem({baseUrl,publishableKey,accessToken,fetchImpl=globalThis.fetch}){
 if(typeof baseUrl!=="string"||typeof publishableKey!=="string"||!publishableKey.trim()||typeof accessToken!=="string"||!accessToken.trim())throw Error("SJM owner session/config required");
 const base=new URL(baseUrl);
 if(base.protocol!=="https:"||base.username||base.password||base.search||base.hash||!base.hostname.endsWith(".supabase.co")||base.pathname!=="/")throw Error("Invalid SJM Supabase origin");
 const endpoint=new URL("/rest/v1/rpc/sjm_ecosystem_status_v1",base);
 const response=await fetchImpl(endpoint.href,{method:"POST",headers:{apikey:publishableKey,Authorization:"Bearer "+accessToken,"Content-Type":"application/json"},body:"{}",cache:"no-store",redirect:"error",signal:AbortSignal.timeout(12000)});
 if(!response.ok)throw Error("SJM ecosystem unavailable: "+response.status);
 const data=await response.json();
 if(data?.schema!==1||data.readOnly!==true||data.externalActions!==0||!data.radar||!data.control||!data.kairos||!Number.isSafeInteger(data.radar.centralCases)||!Array.isArray(data.control.stages)||!Array.isArray(data.kairos.queues))throw Error("Invalid SJM ecosystem contract");
 return data;
}
