// Authorization for a single sanitized model canary, not a chat or background executor.
// All entitlement fields must come from independently checked owner/server metadata.
const HOST='https://api.groq.com/openai/v1/chat/completions';
const alternatives=new Set(['qwen/qwen3.8-27b','openai/gpt-oss-20b']);
const stop=reason=>Object.freeze({state:'blocked',reason,network_calls:0,inference_verified:false});
export function planSingleCanary({entitlement,chosenModel,approvedModel,approvedCanary,used=false,now=Date.now()}={}){
 if(used)return stop('canary_already_used');
 if(approvedCanary!==true||approvedModel!==chosenModel)return stop('model_and_canary_not_authorized');
 if(!alternatives.has(chosenModel))return stop('requested_model_unavailable_on_this_adapter');
 if(entitlement?.provider!=='groq'||entitlement?.plan!=='free'||entitlement.overageEnabled!==false||
    entitlement.upgradeEnabled!==false||entitlement.confirmedByOwnerAccount!==true)
   return stop('no_verified_zero_cost_entitlement');
 if(!Number.isFinite(entitlement.checkedAt)||entitlement.checkedAt>now||now-entitlement.checkedAt>60*60*1000)
   return stop('plan_verification_expired');
 if(!Array.isArray(entitlement.models)||!entitlement.models.includes(chosenModel)||
    !Number.isSafeInteger(entitlement.requestsRemaining)||entitlement.requestsRemaining<1||
    !Number.isSafeInteger(entitlement.tokensRemaining)||entitlement.tokensRemaining<160)
   return stop('model_or_quota_unavailable');
 return Object.freeze({state:'eligible_to_test',endpoint:HOST,model:chosenModel,
    prompt:'Responda únicamente SJM-CANARY-OK.',maxCompletionTokens:96,
    network_calls:0,inference_verified:false,fallback_allowed:false});
}
