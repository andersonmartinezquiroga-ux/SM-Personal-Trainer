import assert from 'node:assert/strict';
import {planSingleCanary} from './model_cost_gate.mjs';
const now=1760000100000;
const free={provider:'groq',plan:'free',overageEnabled:false,upgradeEnabled:false,confirmedByOwnerAccount:true,checkedAt:now-60000,
 models:['qwen/qwen3.8-27b'],requestsRemaining:1,tokensRemaining:160};
const good={now,entitlement:free,chosenModel:'qwen/qwen3.8-27b',approvedModel:'qwen/qwen3.8-27b',approvedCanary:true};
assert.equal(planSingleCanary(good).state,'eligible_to_test');
assert.equal(planSingleCanary(good).inference_verified,false);
assert.equal(planSingleCanary(good).fallback_allowed,false);
for(const [change,reason] of [
 [{used:true},'canary_already_used'],
 [{approvedCanary:false},'model_and_canary_not_authorized'],
 [{chosenModel:'Qwen3:4b',approvedModel:'Qwen3:4b'},'requested_model_unavailable_on_this_adapter'],
 [{entitlement:{...free,plan:'developer'}},'no_verified_zero_cost_entitlement'],
 [{entitlement:{...free,overageEnabled:true}},'no_verified_zero_cost_entitlement'],
 [{entitlement:{...free,confirmedByOwnerAccount:false}},'no_verified_zero_cost_entitlement'],
 [{entitlement:{...free,checkedAt:now-3600001}},'plan_verification_expired'],
 [{entitlement:{...free,requestsRemaining:0}},'model_or_quota_unavailable'],
]){
 const rejected=planSingleCanary({...good,...change});
 assert.equal(rejected.reason,reason);assert.equal(rejected.network_calls,0);
}
console.log('PASS: 9 cases; model remains explicit; no inference request and no costs');
