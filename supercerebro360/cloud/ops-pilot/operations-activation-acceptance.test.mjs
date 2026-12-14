import assert from 'node:assert/strict';
import { checkBatch } from './operations-activation-acceptance.mjs';
const roster=Array.from({length:40},(_,i)=>({slot:i+1,worker:'lab-'+i}));
const batch={id:'pilot',startedAt:100,observedAt:120,roster};
const events=roster.map(x=>({...x,source:'authorized_worker_runtime',batch:'pilot',state:'running',startedAt:110,receipt:'pilot-'+x.slot}));
const modify=(p)=>events.map(e=>({...e,...p}));
for(const [rows,running,started] of [
  [events,true,40], [events.slice(0,39),false,39],
  [modify({source:'plan'}),false,0], [modify({startedAt:99}),false,0],
  [modify({batch:'stale'}),false,0], [modify({worker:'wrong'}),false,0],
  [modify({state:'completed',finishedAt:121}),false,0],
  [modify({state:'completed',finishedAt:120}),false,40],
  [modify({state:'failed',finishedAt:120}),false,40]
]) {
 const result=checkBatch(batch,rows);
 assert.equal(result.allRunning,running);
 assert.equal(result.started,started);
}
const [a,b]=events;
assert.throws(()=>checkBatch(batch,[a,a]),/ambiguous_slot/);
assert.throws(()=>checkBatch(batch,[a,{...b,receipt:a.receipt}]),/ambiguous_receipt/);
console.log('11 acceptance cases passed');
