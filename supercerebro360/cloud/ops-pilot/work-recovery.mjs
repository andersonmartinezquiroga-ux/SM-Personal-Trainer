// Backend-only, one trusted, previously issued order per injected SQLite store.
// No dispatch capability. The caller supplies the original private binding on every open.
import {createHash} from 'node:crypto';
import {singleWorkerLink} from './work-panel-link.mjs';

const fingerprint=fields=>createHash('sha256').update(JSON.stringify(fields)).digest('hex');
const terminal=s=>s==='completed'||s==='blocked_quota';
const allowed={
  unverified:['received','running','completed','blocked_quota'],
  received:['received','running','completed','blocked_quota'],
  running:['running','completed'],completed:['completed'],blocked_quota:['blocked_quota']
};
function transaction(db,fn){
  db.exec('BEGIN IMMEDIATE');
  try{
    const value=fn();
    db.exec('COMMIT');
    return value;
  }catch(err){
    if(db.isTransaction)db.exec('ROLLBACK');
    throw err;
  }
}
function summary(row,action){
  return Object.freeze({state:row.state,action,readbackRequired:!!row.pending,
    executionVerified:row.state==='running'||row.state==='completed',
    resultVerified:row.state==='completed',revision:row.rev});
}

export function recoverOne(db,binding,{initialize=false}={}){
  singleWorkerLink(binding); // validate original shape and artifact allowlist
  const b=Object.freeze({...binding});
  const key=fingerprint([b.slot,b.threadId,b.turnId,b.batch,b.orderId,b.dispatchedAt,
    b.artifactKind??'work01_html']);
  db.exec('PRAGMA busy_timeout=4000; PRAGMA synchronous=FULL');
  const read=()=>{
    const row=db.prepare('SELECT * FROM work_recovery WHERE id=1').get();
    if(!row||row.identity!==key)throw Error('binding_unavailable_or_changed');
    return row;
  };
  transaction(db,()=>{
    if(initialize===true){
      db.exec(`CREATE TABLE IF NOT EXISTS work_recovery(
        id INTEGER PRIMARY KEY CHECK(id=1), identity TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('unverified','received','running','blocked_quota','completed')),
        pending INTEGER NOT NULL CHECK(pending IN(0,1)), rev INTEGER NOT NULL,
        observed INTEGER, received INTEGER, native_start INTEGER, runtime_start INTEGER,
        proof TEXT, CHECK(state NOT IN ('completed','blocked_quota') OR pending=0),
        CHECK((state='unverified')=(proof IS NULL))) STRICT`);
      db.prepare("INSERT INTO work_recovery(id,identity,state,pending,rev) VALUES(1,?,'unverified',1,0) ON CONFLICT(id) DO NOTHING").run(key);
    }
    read();
  });
  function ambiguous(expectedRevision){
    return transaction(db,()=>{
      const row=read();
      if(terminal(row.state))return summary(row,'sealed');
      if(expectedRevision!=null&&row.rev!==expectedRevision)return summary(row,'superseded');
      if(!row.pending)db.exec('UPDATE work_recovery SET pending=1,rev=rev+1 WHERE id=1');
      return summary(read(),'readback_only');
    });
  }
  function accept(event,expectedRevision){
    if(event==null)return ambiguous(expectedRevision);
    const turn=event.native?.latestTurn;
    if(turn && (turn.errorCode==='usage_limit'||/you[’']ve hit your usage limit/i.test(String(turn.error??''))) &&
        turn.status!=='failed')return ambiguous(expectedRevision);
    const normalized=singleWorkerLink(b)(event);
    const state=normalized.state;
    if(state==='unverified')return ambiguous(expectedRevision);
    const {native:{latestTurn:t},runtime:r,panel,observedAt}=event;
    const received=t.receivedAt??t.createdAt??null;
    const start=t.startedAt??null, runtimeStart=r?.startedAt??null;
    if((state!=='completed' && t.completedAt!=null && state!=='blocked_quota')||
       (state!=='blocked_quota' && t.errorCode==='usage_limit'))return ambiguous(expectedRevision);
    return transaction(db,()=>{
      const row=read();
      const reject=()=>summary(row,'ignored');
      if(!allowed[row.state].includes(state)||observedAt<row.observed||
         (row.received!=null&&received!=null&&row.received!==received)||
         (row.native_start!=null&&(row.native_start!==start||row.runtime_start!==runtimeStart))||
         (start!=null && row.received!=null && start<row.received))return reject();
      const first=received??row.received;
      const proof=fingerprint([key,state,first,start,runtimeStart,panel.receipt,
        r?.finishedAt,t.completedAt,r?.resultRef,r?.resultDigest]);
      if(terminal(row.state))return summary(row,row.proof===proof?'duplicate':'ignored');
      if(row.proof===proof&&!row.pending&&row.observed===observedAt)return summary(row,'duplicate');
      db.prepare(`UPDATE work_recovery SET state=?,pending=0,rev=rev+1,observed=?,
        received=?,native_start=?,runtime_start=?,proof=? WHERE id=1`)
        .run(state,observedAt,first,start,runtimeStart,proof);
      return summary(read(),'confirmed');
    });
  }
  async function reconcile(readOnly){
    const current=read();
    if(terminal(current.state))return summary(current,'sealed');
    const pending=ambiguous(); // durable before the asynchronous read; never retain a lock across I/O
    if(!pending.readbackRequired)return pending;
    let event;
    try{event=await readOnly(b);}catch{return ambiguous(pending.revision);}
    return accept(event,pending.revision);
  }
  return Object.freeze({current:()=>summary(read(),'snapshot'),accept:e=>accept(e),ambiguous:()=>ambiguous(),reconcile});
}
