// Kairós 360 laboratory: route planning only. Registry must come from a trusted host; evidence strings are not verified by this module. Never dispatch or retry from this module.
export function selectRoute(request, registry) {
  if (!request || typeof request.capability !== "string" || !request.capability.trim() || !["read_only","local_compute"].includes(request.mode) || request.authorized !== true) return {status:"blocked",reason:"authorization_or_scope"};
  if (!Array.isArray(registry)) return {status:"blocked",reason:"invalid_registry"};
  const candidates = registry.filter(m => m && typeof m.id === "string" && m.id.trim() && m.id === m.id.trim() && m.available === true && m.costCop === 0 && m.lab === true && typeof m.evidence === "string" && m.evidence.trim() && Array.isArray(m.capabilities) && m.capabilities.includes(request.capability) && Array.isArray(m.modes) && m.modes.includes(request.mode));
  const ids = new Set(candidates.map(m=>m.id));
  if (ids.size !== candidates.length) return {status:"blocked",reason:"duplicate_model_id"};
  if (!candidates.length) return {status:"blocked",reason:"no_verified_free_route"};
  candidates.sort((a,b)=>Number(b.local===true)-Number(a.local===true)||(a.id<b.id?-1:a.id>b.id?1:0));
  return {status:"planned",modelId:candidates[0].id,evidence:candidates[0].evidence,alternatives:candidates.slice(1).map(m=>m.id),executed:false};
}
export function selfTest() {
  const q={id:"synthetic-local",available:true,costCop:0,lab:true,evidence:"synthetic-fixture-only",capabilities:["text"],modes:["read_only"],local:true};
  const remote={...q,id:"synthetic-remote",local:false};
  const req={capability:"text",mode:"read_only",authorized:true};
  const checks=[
    ["local first",selectRoute(req,[remote,q]).modelId===q.id],
    ["fallback plan",selectRoute(req,[{...q,available:false},remote]).modelId===remote.id],
    ["paid denied",selectRoute(req,[{...q,costCop:1}]).status==="blocked"],
    ["unknown cost denied",selectRoute(req,[{...q,costCop:null}]).status==="blocked"],
    ["missing evidence denied",selectRoute(req,[{...q,evidence:""}]).status==="blocked"],
    ["unsupported capability denied",selectRoute({...req,capability:"video"},[q]).status==="blocked"],
    ["external write denied",selectRoute({...req,mode:"external_write"},[q]).status==="blocked"],
    ["authorization denied",selectRoute({...req,authorized:false},[q]).status==="blocked"],
    ["duplicate denied",selectRoute(req,[q,q]).status==="blocked"],
    ["no execution claim",selectRoute(req,[q]).executed===false],
    ["production route denied",selectRoute(req,[{...q,lab:false}]).status==="blocked"]
  ];
  if(checks.some(c=>!c[1]))throw new Error(JSON.stringify(checks));
  return checks.map(c=>c[0]);
}
