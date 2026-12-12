'use strict';
const assert=require('node:assert/strict');
const test=require('node:test');
const {evaluateClosure}=require('./closure-gate.cjs');
const time=n=>'2026-12-12T16:00:0'+n+'Z';
const order={id:7,radar:1,route:'america',kind:'buscar',isOpen:true,createdAt:time(0)};
const cycle={orderId:7,radar:1,route:'america',cycleId:'11111111-1111-4111-8111-111111111111',
  externalSubmission:false,recordedAt:time(8),sourcesChecked:1,findings:0,outcome:'no_findings'};
const good={orderId:7,radar:1,route:'america',cycleId:cycle.cycleId,externalSubmission:false,confirmedFindings:0,
  sourceReceipts:[{sourceKey:'public-fixture',contentSha256:'a'.repeat(64),receivedOfficialContent:true,observedAt:time(2)}]};
test('count and outcome from the worker never suffice',()=>{
  assert.equal(evaluateClosure(order,cycle,null).eligible,false);
  for(const x of [blocked(),{...cycle,sourcesChecked:0},{...cycle,externalSubmission:true},{...cycle,recordedAt:'invalid'}])
    assert.equal(evaluateClosure(order,x,good).eligible,false);
});
function blocked(){return {...cycle,outcome:'blocked'}}
test('scope is exact and no evidence outside the order window or prior lifecycle',()=>{
  for(const p of [{...good,orderId:8},{...good,route:'europa_mena'},{...good,cycleId:'wrong'},
                 {...good,sourceReceipts:[{...good.sourceReceipts[0],observedAt:time(9)}]},
                 {...good,sourceReceipts:[{...good.sourceReceipts[0],contentSha256:'missing'}]},
                 {...good,sourceReceipts:[{...good.sourceReceipts[0],receivedOfficialContent:false}]}])
     assert.equal(evaluateClosure(order,cycle,p).eligible,false);
  assert.equal(evaluateClosure({...order,isOpen:false},cycle,good).eligible,false);
  assert.equal(evaluateClosure({...order,kind:'siga'},cycle,good).eligible,false);
});
test('no duplicate receipts or mismatch in verified count',()=>{
  assert.equal(evaluateClosure(order,{...cycle,sourcesChecked:2},{...good,sourceReceipts:[good.sourceReceipts[0],good.sourceReceipts[0]]}).eligible,false);
  assert.equal(evaluateClosure(order,cycle,{...good,confirmedFindings:1}).eligible,false);
});
test('matching proof is reviewable but not authorization to write',()=>{
  assert.deepEqual(evaluateClosure(order,cycle,good),{eligible:true,reason:'ready_for_review_only',writeAuthorized:false});
});
