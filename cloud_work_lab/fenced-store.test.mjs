import test from 'node:test';
import assert from 'node:assert/strict';
import {fencedWorkStore} from './fenced-store.mjs';
test('claim atomically increments fencing and checks approval and retry time',async()=>{
 let sql,params;const db={async query(q,p){sql=q;params=p;return {rows:[{id:'t',fencingToken:2}]}}};
 assert.equal((await fencedWorkStore(db).claim('w')).fencingToken,2);
 assert.match(sql,/FOR UPDATE SKIP LOCKED/);assert.match(sql,/fencing_token=t.fencing_token\+1/);
 assert.match(sql,/approval_required=false/);assert.match(sql,/lease_until<=now\(\)/);
 assert.deepEqual(params,['w']);
});
test('stale token cannot finalize',async()=>{
 let sql,params;const db={async query(q,p){sql=q;params=p;return {rowCount:0}}};
 assert.equal(await fencedWorkStore(db).finish('w','t',1,{status:'succeeded',resultRef:'receipt'}),false);
 assert.match(sql,/fencing_token=\$3/);
 assert.deepEqual(params,['t','w',1,'succeeded','receipt',null]);
});
test('success requires receipt',async()=>{
 await assert.rejects(()=>fencedWorkStore({query:async()=>{throw Error('DB_CALLED')}})
 .finish('w','t',1,{status:'succeeded'}),/RECEIPT_REQUIRED/);
});
test('transient failure waits and retries with limit',async()=>{
 let sql;const db={async query(q){sql=q;return {rows:[{status:'queued'}]}}};
 assert.equal(await fencedWorkStore(db).retry('w','t',1,'TRANSIENT'),'queued');
 assert.match(sql,/attempt_count>=max_attempts/);assert.match(sql,/LEAST\(300/);
 assert.match(sql,/fencing_token=\$3/);
});
test('reap exhausted leases',async()=>{
 const db={async query(q){assert.match(q,/RETRIES_EXHAUSTED/);return {rowCount:2}}};
 assert.equal(await fencedWorkStore(db).reapExhausted(),2);
});
