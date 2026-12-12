'use strict';
const assert=require('node:assert/strict');
const {generateKeyPairSync,sign}=require('node:crypto');
const test=require('node:test');
const {canonical,reconcileAmericaCapture}=require('./america-capture.cjs');
const keys=generateKeyPairSync('ed25519');
const alt=generateKeyPairSync('ed25519');
const at=n=>'2026-12-12T16:00:0'+n+'.000Z';
const order={id:7,radar:1,route:'america',kind:'buscar',createdAt:at(0),isOpen:true,captureScope:'one_public_board'};
const cycle={orderId:7,radar:1,route:'america',cycleId:'11111111-1111-4111-8111-111111111111',
  externalSubmission:false,recordedAt:at(8),sourcesChecked:1,findings:0,outcome:'no_findings'};
const dispatch={orderId:7,radar:1,route:'america',cycleId:cycle.cycleId,requestId:'27',board:'rws',
  feedUrl:'https://api.lever.co/v0/postings/rws?mode=json',requestAt:at(2)};
const capture={v:1,...dispatch,observedAt:at(4),sha256:'a'.repeat(64),httpStatus:200,
  captureScope:'complete_board_without_writes',verifiedCount:0,externalSubmission:false};
const sig=(c,key=keys.privateKey)=>sign(null,canonical(c),key).toString('base64url');
test('single-board fixture with valid independent reservation and signer can only reach review',()=>{
  const v=reconcileAmericaCapture(order,cycle,dispatch,capture,sig(capture),keys.publicKey);
  assert.deepEqual(v,{eligible:true,reason:'ready_for_review_only',writeAuthorized:false});
});
test('unscoped live-style order and existing cursor aggregate are not closeable',()=>{
  const live={...order};delete live.captureScope;
  assert.equal(reconcileAmericaCapture(live,cycle,dispatch,capture,sig(capture),keys.publicKey).reason,'order_scope_not_reserved');
  const cursor={board:'rws',requested_at:at(2),request_id:null,postings:0};
  assert.equal(reconcileAmericaCapture(order,cycle,cursor,capture,sig(capture),keys.publicKey).reason,'independent_reservation_missing');
});
test('signed proof cannot replay onto wrong order, cycle or request',()=>{
  for(const c of [{...capture,orderId:8},{...capture,cycleId:'22222222-2222-4222-8222-222222222222'},{...capture,requestId:'28'}])
    assert.equal(reconcileAmericaCapture(order,cycle,dispatch,c,sig(c),keys.publicKey).eligible,false);
});
test('invalid signature, untrusted key, changed digest or source and stale timing fail closed',()=>{
  assert.equal(reconcileAmericaCapture(order,cycle,dispatch,capture,sig(capture,alt.privateKey),keys.publicKey).reason,'collector_signature_invalid');
  assert.equal(reconcileAmericaCapture(order,cycle,dispatch,{...capture,sha256:'b'.repeat(64)},sig(capture),keys.publicKey).reason,'collector_signature_invalid');
  for(const c of [{...capture,feedUrl:'https://example.invalid'},{...capture,observedAt:at(1)},{...capture,observedAt:at(9)},{...capture,httpStatus:503},{...capture,externalSubmission:true}])
    assert.equal(reconcileAmericaCapture(order,cycle,dispatch,c,sig(c),keys.publicKey).eligible,false);
});
test('worker count cannot overrule collector and spoof field cannot add authority',()=>{
  assert.equal(reconcileAmericaCapture(order,{...cycle,findings:1,outcome:'findings'},dispatch,capture,sig(capture),keys.publicKey).eligible,false);
  assert.equal(reconcileAmericaCapture(order,cycle,dispatch,{...capture,authorized:true},sig(capture),keys.publicKey).eligible,false);
});
