// Isolated candidate; RPC not deployed. Owner authentication remains server-enforced.
export function createOperationsPilot({rpc,key}){
 if(typeof rpc!=="function"||typeof key!=="string"||!/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(key))throw Error("invalid_configuration");
 let busy=false,uncertain=false,lastId=null;
 const passive=new Set(["busy","pilot_already_used","policy_blocked","existing_order","not_found"]);
 const statuses=new Set(["queued","running","completed","unconfirmed","failed","blocked","cancelled","needs_authorization","awaiting_external"]);
 async function invoke(action){
  if(busy)return {state:"busy"};
  if(action==="request"&&uncertain)return {state:"readback_required"};
  busy=true;
  try{
   const gate=await rpc("sjm_c360_mobile_read_v1",{});
   if(gate?.error||!gate?.data?.fecha||!Array.isArray(gate.data.radares))throw Error("owner_unverified");
   if(action==="request")uncertain=true;
   const response=await rpc("sjm_operations_plan_pilot_v1",{p_action:action,p_key:key});
   if(response?.error||!response?.data||typeof response.data!=="object")throw Error("receipt_unverified");
   const r=response.data;
   if(r.scope!=="internal_plan_only")throw Error("scope_mismatch");
   if(passive.has(r.state)){
    if(r.state==="not_found"&&action==="receipt"&&lastId===null)uncertain=false;
    return {state:r.state,scope:r.scope,external_execution_verified:false};
   }
   if(!statuses.has(r.state)||r.request_key!==key||!Number.isSafeInteger(r.command_id)||r.command_id<=0||r.external_execution_verified!==false||typeof r.receipt_verified!=="boolean")throw Error("invalid_receipt");
   if(lastId!==null&&r.command_id!==lastId)throw Error("changed_command");
   if((r.state==="completed")!==r.receipt_verified)throw Error("invalid_completion");
   lastId=r.command_id;
   uncertain=true;
   return {state:r.state,command_id:lastId,scope:r.scope,receipt_verified:r.receipt_verified,external_execution_verified:false};
  }finally{busy=false;}
 }
 return Object.freeze({request:()=>invoke("request"),receipt:()=>invoke("receipt")});
}
