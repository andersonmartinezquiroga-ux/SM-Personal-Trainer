import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash,randomUUID} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {singleWorkerLink,checkPriorCi} from './work-panel-link.mjs';
const sha=x=>createHash('sha256').update(x).digest('hex');
const b={slot:1,threadId:randomUUID(),turnId:randomUUID(),batch:randomUUID(),orderId:sha(randomUUID()),dispatchedAt:10};
function sample(state){
  const done=state==='completed',run=done||state==='running';
  const artifact=done?Buffer.from('synthetic offline result'):undefined;
  const result=done?{resultRef:'deliverables/'+b.orderId+'/1/index.html',resultDigest:sha(artifact)}:{};
  const receipt=run?(done?'work01-result:':'work01-claim:')+b.orderId:state==='received'?'native:'+b.turnId:null;
  return {panel:{...b,state,receipt,...result},native:{threadId:b.threadId,latestTurn:{
    id:b.turnId,orderId:b.orderId,batch:b.batch,receivedAt:11,
    ...(!run?(state==='received'?{status:'queued'}:{status:'failed',errorCode:'usage_limit'}):
       {status:state,startedAt:12,...(done?{completedAt:15}:{})})}},
    runtime:run?{...b,state,receipt,attempts:1,startedAt:13,...(done?{finishedAt:14,...result}:{})}:null,
    artifact,observedAt:done?16:run?13:11};
}
test('one order, distinct turn, four public states, no private fields',()=>{
  const link=singleWorkerLink(b);
  for(const state of ['received','running','completed','completed']){
    const v=link(sample(state));
    assert.deepEqual(v,{state,executionVerified:state!=='received',resultVerified:state==='completed',massStartEnabled:false});
  }
  const late=sample('running');late.observedAt=17;
  assert.equal(link(late).state,'unverified');
  const quota=singleWorkerLink(b);
  assert.deepEqual(quota(sample('blocked_quota')),{state:'blocked_quota',executionVerified:false,resultVerified:false,massStartEnabled:false});
  assert.equal(quota(sample('completed')).state,'unverified');
});
test('no roster, no missing readback, no substitutions',()=>{
  assert.throws(()=>singleWorkerLink([b]));
  assert.equal(singleWorkerLink(b)().state,'unverified');
  for(const change of [
    s=>s.panel.orderId=sha('other'),s=>s.native.latestTurn.id=randomUUID(),
    s=>s.native.latestTurn.orderId=sha('other'),s=>s.native.threadId=randomUUID(),
    s=>s.runtime.turnId=randomUUID(),s=>s.runtime.slot++,s=>s.runtime.batch=randomUUID(),
    s=>s.runtime.receipt=s.panel.receipt='work01-result:'+sha('other'),
    s=>s.runtime.orderId=sha('other'),s=>s.runtime.attempts++,s=>s.panel.resultDigest=sha('wrong'),
    s=>s.artifact=Buffer.from('changed'),s=>s.runtime.resultRef='other',
    s=>s.runtime.finishedAt=17,s=>s.native=null,s=>s.runtime=null]){
    const s=sample('completed');change(s);
    assert.equal(singleWorkerLink(b)(s).state,'unverified');
  }
});
test('quota cannot carry an execution receipt or artifact',()=>{
  for(const field of ['runtime','artifact']){
    const q=sample('blocked_quota');q[field]=sample('completed')[field];
    assert.equal(singleWorkerLink(b)(q).state,'unverified');
  }
});
if(process.env.WORK01_LOG_STDIN==='1')test('prior CI receipt only, no executor replay',()=>{
  const lines=readFileSync(0,'utf8').split('\n').filter(x=>x.includes('OPS40_WORKER_ORDER_RESULT_E2E_PASS='));
  assert.equal(lines.length,1);
  const row=JSON.parse(lines[0].split('OPS40_WORKER_ORDER_RESULT_E2E_PASS=')[1]);
  assert.equal(checkPriorCi(row).localReceiptMatched,true);
  assert.throws(()=>checkPriorCi({...row,orderId:sha('other')}));
  assert.throws(()=>checkPriorCi({...row,sha256:sha('other')}));
});

test('private server binding allows the bounded text deliverable, not arbitrary paths',()=>{
  const doc={...b,artifactKind:'work_document_text'};
  const expected='deliverables/'+b.orderId+'/1/documento.txt';
  const row=sample('completed');
  row.panel.resultRef=expected;
  row.runtime.resultRef=expected;
  assert.equal(singleWorkerLink(doc)(row).resultVerified,true);
  assert.equal(singleWorkerLink(b)(row).state,'unverified');
  row.artifact=Buffer.from('wrong bytes');
  assert.equal(singleWorkerLink(doc)(row).state,'unverified');
  assert.throws(()=>singleWorkerLink({...b,artifactKind:'../../secret'}));
  const substituted=sample('completed');
  substituted.panel.resultRef=substituted.runtime.resultRef='deliverables/'+b.orderId+'/1/../documento.txt';
  assert.equal(singleWorkerLink(doc)(substituted).state,'unverified');
});

test('serialized owner view excludes synthetic private values and rejects a foreign receipt',()=>{
  const marker='ORDEN-SINTETICA-'+randomUUID();
  function marked(){
    const row=sample('completed');
    row.panel.orderText=marker;
    row.artifact=Buffer.from(marker);
    row.panel.resultDigest=row.runtime.resultDigest=sha(row.artifact);
    return row;
  }
  const read=singleWorkerLink(b);
  for(const foreign of [false,true]){
    const row=marked();
    if(foreign)row.runtime.turnId=randomUUID();
    const output=JSON.stringify(read(row));
    for(const privateValue of [marker,b.threadId,b.turnId,row.runtime.turnId,b.orderId,
      b.batch,row.panel.resultRef,row.panel.receipt,row.panel.resultDigest]){
      assert.equal(output.includes(privateValue),false,'private value in serialized view');
    }
    assert.deepEqual(JSON.parse(output),{state:foreign?'unverified':'completed',
      executionVerified:!foreign,resultVerified:!foreign,massStartEnabled:false});
  }
});
