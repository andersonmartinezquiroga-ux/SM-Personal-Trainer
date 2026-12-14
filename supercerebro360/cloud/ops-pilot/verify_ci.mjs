import {createHash} from 'node:crypto';
const repo='andersonmartinezquiroga-ux/SM-Personal-Trainer';
const targets=Object.freeze([
 ["qwen-memory",49200495652,151356691529,"Run real inference, encrypted recall and document execution"],
 ["browser-recovery",49182847865,151299599309,"Run only the new reload acceptance"],
 ["cloud-control-contract",49209971934,151387149598,"Verify exact candidate"],
]);
export function verifyEvidenceForOps({requestId, verifiedSource}){
 if(typeof requestId!=='string'||!/^ops-ci-[0-9a-f]{16}$/.test(requestId))throw Error('Unapproved operation');
 if(!Array.isArray(verifiedSource)||verifiedSource.length!==targets.length)throw Error('Incomplete evidence batch');
 const results=targets.map(([check,run,job,required])=>{
   const matching=verifiedSource.flat().filter(x=>x?.run_id===run&&x.id===job);
   if(matching.length!==1)throw Error('Missing or ambiguous run: '+check);
   const found=matching[0];
   if(found.status!=='completed'||found.conclusion!=='success'||
      !found.steps?.some(s=>s.name===required&&s.conclusion==='success'))
     throw Error('Unverified result: '+check);
   return {check,run,job,outcome:'approved',url:`https://github.com/${repo}/actions/runs/${run}/job/${job}`};
 });
 const receipt={requestId,module:'operations',scope:'read_only_lab_ci_audit',results};
 return {...receipt,digest:createHash('sha256').update(JSON.stringify(receipt)).digest('hex')};
}
