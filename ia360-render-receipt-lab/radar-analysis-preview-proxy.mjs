import {webcrypto} from "node:crypto";
import {radarAnalysisCard} from "./radar-analysis-card.mjs";
const target="https://sjm-ia360-neon-reader-1612.onrender.com/api/radar-analysis";
const limit=20000;
const json=(body,status)=>Response.json(body,{status,headers:{"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"}});
async function read(upstream){
  if(!upstream.headers.get("content-type")?.startsWith("application/json")||!upstream.body)throw Error("FORMAT");
  const reader=upstream.body.getReader(),decoder=new TextDecoder("utf-8",{fatal:true});
  let length=0,value="";
  try {
    for(;;){
      const {done,value:chunk}=await reader.read();if(done)break;
      length+=chunk.byteLength;if(length>limit){await reader.cancel();throw Error("SIZE");}
      value+=decoder.decode(chunk,{stream:true});
    }
    return JSON.parse(value+decoder.decode());
  } finally {reader.releaseLock();}
}
export function previewRadarProxy({environment, getToken, upstreamFetch=fetch}) {
 return async function handle(request) {
  if(environment!=="preview")return json({state:"not_found"},404);
  if(request.method!=="GET")return json({state:"read_only"},405);
  try {
   // The token comes from the platform SDK, never a client Authorization value.
   const token=await getToken();
   if(typeof token!=="string"||!token||token.length>8192)return json({state:"unavailable"},503);
   const r=await upstreamFetch(target,{method:"GET",headers:{Accept:"application/json",Authorization:"Bearer "+token},
     cache:"no-store",redirect:"error",signal:AbortSignal.timeout(15000)});
   if(r.status===401||r.status===403)return json({state:"access_denied"},403);
   if(!r.ok)return json({state:"unavailable"},503);
   const body=await read(r);
   await radarAnalysisCard(body,body.receipt?.snapshot_sha256,webcrypto.subtle);
   return json(body,200);
  } catch {return json({state:"unavailable"},503);}
 };
}
