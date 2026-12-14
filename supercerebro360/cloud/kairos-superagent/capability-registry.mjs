// Kairós 360 lab. Only a trusted private host may construct policy and live observations.
// This module checks freshness, scope and consistency; it does not authenticate receipts or perform probes.
// Self-test uses synthetic fixtures only, including a fixture labeled live_probe. No real inference is claimed.
export function buildRegistry(policies, observations, nowMs) {
  if (!Array.isArray(policies)||!Array.isArray(observations)||!Number.isSafeInteger(nowMs)||nowMs<0) throw Error("invalid_registry_input");
  const seen=new Set();
  const registry=[];
  for(const p of policies){
    if(!p||typeof p.id!=="string"||!p.id.trim()||seen.has(p.id))throw Error("invalid_or_duplicate_policy");
    seen.add(p.id);
    if(p.lab!==true||p.costCop!==0||p.local!==true||typeof p.revision!=="string"||!p.revision.trim()||!Array.isArray(p.capabilities)||!Array.isArray(p.modes)||!Number.isSafeInteger(p.maxAgeMs)||p.maxAgeMs<1||p.maxAgeMs>3600000)continue;
    const matching=observations.filter(o=>o&&o.id===p.id&&o.revision===p.revision);
    // Ambiguous probes are not resolved by picking the most favorable one.
    if(matching.length!==1)continue;
    const o=matching[0];
    if(o.kind!=="live_probe"||o.ok!==true||!Number.isSafeInteger(o.atMs)||o.atMs<0||o.atMs>nowMs||nowMs-o.atMs>p.maxAgeMs||typeof o.receipt!=="string"||!o.receipt.trim()||!Array.isArray(o.capabilities))continue;
    const capabilities=[...new Set(p.capabilities.filter(c=>typeof c==="string"&&c.trim()&&o.capabilities.includes(c)))];
    const modes=[...new Set(p.modes.filter(m=>["read_only","local_compute"].includes(m)))];
    if(capabilities.length&&modes.length)registry.push({id:p.id,revision:p.revision,available:true,costCop:0,lab:true,local:true,evidence:o.receipt,capabilities,modes});
  }
  return registry;
}
export function registrySelfTest(){
  const p={id:"fixture",revision:"fixture-v1",local:true,lab:true,costCop:0,capabilities:["text","code"],modes:["read_only","external_write"],maxAgeMs:100};
  const o={id:p.id,revision:p.revision,kind:"live_probe",ok:true,atMs:950,receipt:"fixture-receipt",capabilities:["text","video"]};
  const r=(ps=[p],os=[o],now=1000)=>buildRegistry(ps,os,now);
  const fails=(f)=>{try{f();return false}catch{return true}};
  const cases=[
    ["valid fixture",r().length===1],
    ["capability intersection",JSON.stringify(r()[0].capabilities)==='["text"]'],
    ["mode restriction",JSON.stringify(r()[0].modes)==='["read_only"]'],
    ["stale rejected",r([p],[{...o,atMs:899}]).length===0],
    ["future rejected",r([p],[{...o,atMs:1001}]).length===0],
    ["wrong revision rejected",r([p],[{...o,revision:"other"}]).length===0],
    ["failed probe rejected",r([p],[{...o,ok:false}]).length===0],
    ["synthetic kind rejected",r([p],[{...o,kind:"synthetic"}]).length===0],
    ["missing receipt rejected",r([p],[{...o,receipt:""}]).length===0],
    ["remote rejected",r([{...p,local:false}]).length===0],
    ["unknown cost rejected",r([{...p,costCop:null}]).length===0],
    ["production rejected",r([{...p,lab:false}]).length===0],
    ["ambiguous observations rejected",r([p],[o,o]).length===0],
    ["duplicate policy rejected",fails(()=>r([p,p]))],
    ["missing observation rejected",r([p],[]).length===0],
    ["invalid clock rejected",fails(()=>r([p],[o],NaN))],
    ["expired boundary accepted",r([p],[{...o,atMs:900}]).length===1]
  ];
  if(cases.some(c=>!c[1]))throw Error(JSON.stringify(cases));
  return cases.map(c=>c[0]);
}
