import {createOperationsPilot} from './operations_pilot_client_candidate.mjs';
async function test(create){
 const key="55555555-5555-4555-8555-555555555555";
 const valid={scope:"internal_plan_only",request_key:key,command_id:25,state:"queued",receipt_verified:false,external_execution_verified:false};
 let calls=[],owner=true,reply=valid,fail=false;
 const rpc=async(n,a)=>{calls.push([n,a]);if(n==="sjm_c360_mobile_read_v1")return owner?{data:{fecha:"fixture",radares:[]}}:{error:true};if(fail)throw Error("transport");return {data:reply};};
 const newPilot=()=>create({rpc,key});let passed=0;
 const check=(v)=>{if(!v)throw Error("assertion "+(passed+1));passed++};
 const rejects=async(f)=>{try{await f();return false}catch{return true}};
 check(await rejects(()=>Promise.resolve(create({rpc,key:"bad"}))));
 owner=false;let p=newPilot();check(await rejects(()=>p.request()));check(calls.length===1);
 owner=true;calls=[];p=newPilot();check((await p.request()).state==="queued");check(calls[1][0]==="sjm_operations_plan_pilot_v1"&&calls[1][1].p_action==="request");
 check((await p.request()).state==="readback_required"&&calls.length===2);
 reply={...valid,state:"completed",receipt_verified:true};check((await p.receipt()).receipt_verified===true);
 reply={...valid,command_id:26};check(await rejects(()=>p.receipt()));
 for(const bad of [{...valid,scope:"external"},{...valid,external_execution_verified:true},{...valid,request_key:"other"},{...valid,command_id:0},{...valid,state:"completed"},{...valid,receipt_verified:true}]){
  p=newPilot();reply=bad;check(await rejects(()=>p.request()));
 }
 p=newPilot();fail=true;check(await rejects(()=>p.request()));check((await p.request()).state==="readback_required");fail=false;reply={scope:"internal_plan_only",state:"not_found"};check((await p.receipt()).state==="not_found");reply=valid;check((await p.request()).state==="queued");
 return passed;
}
console.log('SC360_OPS_CLIENT_PASS',await test(createOperationsPilot));
