// Isolated command-center contract. No networking, scheduler or production writes.
export const destinations = Object.freeze([
  ...Array.from({length:18},(_,i)=>"radar-"+String(i+1).padStart(2,"0")),
  "supercerebro","iglesia","ia-360","marketing","traductor"
]);
const scopes = new Set(destinations);
const actions = new Set(["report","pause","resume"]);
export function validatePlan(input) {
  if(!input || !actions.has(input.action)) throw new Error("unsupported_action");
  const ids = input.targets === "all" ? [...destinations] : input.targets;
  if(!Array.isArray(ids)||!ids.length||new Set(ids).size!==ids.length||ids.some(x=>!scopes.has(x)))
    throw new Error("invalid_targets");
  const when = input.when ?? {mode:"now"};
  if(when.mode!=="now" && (when.mode!=="weekly" || !Number.isInteger(when.day) ||
      when.day<0 || when.day>6 || !/^([01][0-9]|2[0-3]):[0-5][0-9]$/.test(when.time) ||
      when.timezone!=="America/Bogota")) throw new Error("invalid_schedule");
  return {action:input.action,targets:[...ids],when:{...when},confirmation:input.action!=="report"||when.mode!=="now"};
}
export function reportPreview(text) {
  const normalized=String(text).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  if(/\binforme(s)?\b/.test(normalized) && /\btod[oa]s\b/.test(normalized)
     && !/\b(no|sin|excepto|menos|omite|cancela|deten|pausa|activa|reanuda|borra|envia|manda|publica|aplica|compra|contacta|cada|diario|semanal|automatic[oa])\b/.test(normalized))
    return validatePlan({action:"report",targets:"all"});
  return {status:"needs_interpretation",executes:false};
}
export function collectReport(plan, results) {
  const p=validatePlan(plan);
  if(p.action!=="report") throw new Error("not_report");
  const byId=new Map();
  for(const r of results) {
    if(!p.targets.includes(r.target)||byId.has(r.target)) throw new Error("unmatched_or_duplicate_result");
    if(r.verified!==true||typeof r.evidence!=="string"||!r.evidence.trim()) continue;
    byId.set(r.target,r);
  }
  return p.targets.map(target=>byId.has(target)
    ? {target,status:"verified",evidence:byId.get(target).evidence}
    : {target,status:"pending"});
}
