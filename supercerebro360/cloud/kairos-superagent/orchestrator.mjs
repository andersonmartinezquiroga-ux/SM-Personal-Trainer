// Laboratory only: probes a trusted local allowlist and plans; never executes user tasks.
import {probeLocalModel} from './local-probe.mjs';
import {buildRegistry} from './capability-registry.mjs';
import {selectRoute} from './route-planner.mjs';
const blocked=reason=>({status:'blocked',reason,executed:false});
export async function planLocalRequest(request,policies){
  if(request?.authorized!==true||!['read_only','local_compute'].includes(request.mode))return blocked('authorization_or_scope');
  const mode=request.mode;
  if(request.capability!=='text')return blocked('capability_not_probed');
  if(!Array.isArray(policies)||policies.length>8)return blocked('invalid_policy_set');
  const ids=new Set();
  for(const p of policies){
    if(!p||typeof p.id!=='string'||!p.id.trim()||ids.has(p.id))return blocked('invalid_or_duplicate_policy');
    ids.add(p.id);
  }
  const eligible=policies.filter(p=>p.local===true&&p.lab===true&&p.costCop===0&&typeof p.revision==='string'&&p.revision.trim()&&typeof p.model==='string'&&p.model.trim()&&Number.isInteger(p.port)&&p.port>=1024&&p.port<=65535&&Array.isArray(p.capabilities)&&p.capabilities.includes('text')&&Array.isArray(p.modes)&&p.modes.includes(mode)&&Number.isSafeInteger(p.maxAgeMs)&&p.maxAgeMs>0&&p.maxAgeMs<=3600000).map(p=>({...p,capabilities:[...p.capabilities],modes:[...p.modes]}));
  if(!eligible.length)return blocked('no_eligible_policy');
  // Only fixed nonce challenges are transmitted. Each approved endpoint is probed once.
  const endpoints=new Set();
  for(const p of eligible){const key=JSON.stringify([p.port,p.model]);if(endpoints.has(key))return blocked('duplicate_endpoint');endpoints.add(key);}
  const probes=await Promise.allSettled(eligible.map(p=>probeLocalModel(p)));
  const observations=probes.flatMap(x=>x.status==='fulfilled'&&x.value?[x.value]:[]);
  const registry=buildRegistry(eligible,observations,Date.now());
  const plan=selectRoute({authorized:true,mode,capability:'text'},registry);
  return {...plan,executed:false,probesAttempted:eligible.length,probesPassed:observations.length};
}
