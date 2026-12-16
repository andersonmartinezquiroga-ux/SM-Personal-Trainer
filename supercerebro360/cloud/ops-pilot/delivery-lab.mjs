// Local child process only. Private stdin from the authenticated test harness.
// Never attach this to a live database. No network, chat dispatch or implicit retry.
import {DatabaseSync} from 'node:sqlite';
import {createHash,randomUUID,timingSafeEqual} from 'node:crypto';
import {createInterface} from 'node:readline';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {writeFileSync,existsSync,realpathSync,readFileSync,statSync,openSync,fsyncSync,closeSync,lstatSync} from 'node:fs';
import {onePilot,pilotKey} from './work-single-admission.mjs';

const root=realpathSync(process.argv[2]);
if(!existsSync(join(root,'lab-only')))throw Error('isolated fixture required');
// New isolated handoff: same queue and witness; no child owned by the intake.
const independent=process.argv.includes('--independent-queue');
const independentMarker=existsSync(join(root,'independent-work-lab'));
if(independent!==independentMarker||(independent&&(statSync(root).mode&0o077)))throw Error('private independent fixture required');
const authorityUntil=independent?Number(process.argv.find(x=>x.startsWith('--authority-until-ms='))?.split('=')[1]):null;
if(independent&&(!Number.isSafeInteger(authorityUntil)||authorityUntil>Date.now()+300000))throw Error('invalid lab authorization deadline');
const authorityLive=()=>!independent||Date.now()<authorityUntil;
const testReplyDelay=independent?Number(process.argv.find(x=>x.startsWith('--lab-delay-reply-ms='))?.split('=')[1]??0):0;
if(!Number.isSafeInteger(testReplyDelay)||testReplyDelay<0||testReplyDelay>5000)throw Error('invalid lab delay');
if(independent){
 const queue=join(root,'queue.db'),w=join(root,'single-attempt.json');
 const qstat=lstatSync(queue,{throwIfNoEntry:false}),wstat=lstatSync(w,{throwIfNoEntry:false});
 if(wstat&&!qstat)throw Error('durable witness without queue; readback required');
 if(qstat&&!qstat.isFile())throw Error('nonregular queue');
 if(wstat&&(!wstat.isFile()||(wstat.mode&0o077)))throw Error('nonregular witness');
}
const db=new DatabaseSync(':memory:');
db.prepare('ATTACH DATABASE ? AS sjm_ops').run(join(root,'queue.db'));
db.exec(`PRAGMA busy_timeout=3000; PRAGMA sjm_ops.synchronous=FULL;
CREATE TABLE IF NOT EXISTS sjm_ops.command_jobs(
 id INTEGER PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, instruction TEXT NOT NULL,
 intent TEXT NOT NULL,tool_code TEXT NOT NULL,action_code TEXT NOT NULL,target_scope TEXT,
 authorization_level TEXT,status TEXT NOT NULL CHECK(status IN
 ('queued','awaiting_external','completed','needs_authorization','blocked','failed')),
 requested_at INTEGER DEFAULT(unixepoch()),started_at INTEGER,finished_at INTEGER,
 result TEXT,evidence TEXT) STRICT;`);
const sha=x=>createHash('sha256').update(x).digest('hex');
const job=(id,attempt)=>sha(JSON.stringify([pilotKey,id,attempt,'work_document_text']));
const lines=createInterface({input:process.stdin})[Symbol.asyncIterator]();
const secret=Buffer.from((await lines.next()).value,'hex');
if(secret.length!==32)throw Error('lab key');
const stopFile=join(root,'admission-disabled');
let authorized=false,child,exit,events,readerFault=false;
const stopped=()=>existsSync(stopFile);
// Durable local witness outside SQLite. Loss of the queue cannot authorize a replay.
const witness=join(root,'single-attempt.json');
function matches(t){
 const w=JSON.parse(readFileSync(witness,'utf8'));
 return w.id===t.id&&w.key===pilotKey&&w.job===t.job&&w.attempt===t.attempt&&
   (!independent||(w.mode==='independent_work_v1'&&w.authorizationExpiresAtMs===t.authorizationExpiresAtMs&&w.admittedAtMs===t.admittedAtMs));
}
const gate=()=>({enabled:!stopped(),paused:false,costCOP:0,ownerApproved:authorized&&authorityLive(),externalAction:false});
const admission=onePilot({db,worker:'WORK01-local',verifiedOwner:()=>({
 authenticated:authorized,sessionActive:authorized,emailConfirmed:true,
 uniqueAllowedOwner:true,subject:'lab-owner',allowedSubject:'lab-owner'}),policy:gate});
const read=()=>admission.read({action:'receipt',requestKey:pilotKey});
const query=id=>db.prepare('SELECT * FROM sjm_ops.command_jobs WHERE id=? AND request_key=?').get(id,pilotKey);
const unknown='readback_required';
function reserve(id){
 if(!authorized||!authorityLive()||!gate().enabled||read().commandId!==id)return;
 const attempt=randomUUID(),ticket={attempt,id,key:pilotKey,job:job(id,attempt)};
 const meta=independent?{mode:'independent_work_v1',authorizationExpiresAtMs:authorityUntil,admittedAtMs:Date.now()}:{}; 
 Object.assign(ticket,meta);
 const result=JSON.stringify({dispatch_state:'claimed_once',dispatch_attempt:attempt,job:ticket.job,...meta});
 db.exec('BEGIN IMMEDIATE');
 try{
   const hit=db.prepare(`UPDATE sjm_ops.command_jobs SET result=? WHERE id=? AND request_key=?
    AND status='queued' AND action_code='verify_one_text_artifact' AND authorization_level='owner_only'
    AND requested_at BETWEEN unixepoch()-1800 AND unixepoch()
    AND result IS NULL AND evidence IS NULL AND started_at IS NULL AND finished_at IS NULL`)
    .run(result,id,pilotKey).changes;
   if(process.argv.includes('--abort-reservation'))throw Error('lab rollback');
   if(hit===1){
     if(stopped()||!authorityLive())throw Error('admission disabled');
     writeFileSync(witness,JSON.stringify(ticket),{flag:'wx',mode:0o600,flush:true});
     // Persist the existing witness directory entry before committing the queue.
     if(independent){const fd=openSync(root,'r');try{fsyncSync(fd);}finally{closeSync(fd);}}
     if(!authorityLive())throw Error('admission expired');
   }
   db.exec('COMMIT');
   return hit===1?ticket:null;
 }catch(error){db.exec('ROLLBACK');throw error;}
}
function hold(t){
 // Same monotone condition as 0bd726f. A missing acknowledgement is never a release.
 db.prepare(`UPDATE sjm_ops.command_jobs SET result=json_set(result,
  '$.dispatch_state','native_admission_unknown','$.needs_readback',1)
  WHERE id=? AND request_key=? AND status='queued' AND evidence IS NULL
  AND json_extract(result,'$.dispatch_attempt')=?
  AND json_extract(result,'$.dispatch_state')='claimed_once'`).run(t.id,pilotKey,t.attempt);
}
function status(){
 if(readerFault)throw Error('reader unavailable');
 const ref=read();
 if(ref.state==='not_found'&&existsSync(witness))return unknown;
 if(ref.state==='not_found')return stopped()?'disabled':'ready';
 const row=query(ref.commandId);
 if(independent&&!row.result)return unknown; // incomplete admission never implies a durable reservation
 if(!row.result)return !existsSync(witness)&&row.status==='queued'&&!row.evidence&&
   row.started_at===null&&row.finished_at===null?'queued':unknown;
 const {dispatch_state:s,dispatch_attempt:a,job:h,mode,authorizationExpiresAtMs,admittedAtMs,startedMs}=JSON.parse(row.result);
 if(typeof a!=='string'||!a||job(row.id,a)!==h||!matches({id:row.id,attempt:a,job:h,authorizationExpiresAtMs,admittedAtMs}))return unknown;
 if(independent&&(!Number.isSafeInteger(admittedAtMs)||!Number.isSafeInteger(authorizationExpiresAtMs)||
    mode!=='independent_work_v1'||admittedAtMs<row.requested_at*1000||admittedAtMs>Date.now()||
    authorizationExpiresAtMs<=admittedAtMs||authorizationExpiresAtMs-admittedAtMs>300000))return unknown;
 const now=Math.floor(Date.now()/1000);
 if(!Number.isSafeInteger(row.requested_at)||row.requested_at<0||row.requested_at>now||
    (row.started_at!=null&&(row.started_at<row.requested_at||row.started_at>now))||
    (row.finished_at!=null&&row.finished_at>now))return unknown;
 if(independent&&s==='claimed_once'&&row.status==='queued'&&row.started_at===null&&row.finished_at===null&&!row.evidence)
   return 'queued';
 if(independent&&s==='authorization_expired'&&row.status==='blocked'&&!row.evidence&&row.finished_at===null)
   return 'authorization_expired';
 if(independent&&s==='local_running')return unknown; // no process heartbeat inferred from a row
 if(s==='local_running'&&row.started_at!=null&&row.finished_at==null&&row.status==='queued')
   return child?.exitCode===null&&child.signalCode===null?'running':unknown;
 if(s!=='local_result'||row.status!=='completed'||row.started_at==null||
    row.finished_at==null||row.finished_at<row.started_at)return unknown;
 const e=JSON.parse(row.evidence);
 const path=resolve(root,'deliverables',h,'1','documento.txt');
 if(e.job!==h||e.attempt!==a||realpathSync(path)!==path||statSync(path).size!==e.size||
    e.size!==Buffer.byteLength('Operaciones\n\nPrueba local de entrega.\n'))return unknown;
 const bytes=readFileSync(path);
 if(sha(bytes)!==e.sha256||e.sha256!==sha('Operaciones\n\nPrueba local de entrega.\n'))return unknown;
 if(!independent)return 'verified';
 if(!Number.isSafeInteger(startedMs)||startedMs<admittedAtMs||startedMs>=authorizationExpiresAtMs||
    Math.floor(startedMs/1000)!==row.started_at)return unknown;
 const receipt={commandId:row.id,requestKey:pilotKey,attemptId:a,jobId:h,sha256:e.sha256,size:e.size,finishedAt:row.finished_at};
 return {state:'verified',receipt:{...receipt,receiptId:sha(JSON.stringify(['work01-independent-receipt-v1',receipt]))}};
}
async function start(t){
 child=spawn('python3',['-B',fileURLToPath(new URL('./delivery-worker.py',import.meta.url)),root],
   {env:{PATH:process.env.PATH},stdio:['pipe','pipe','ignore']});
 exit=once(child,'exit').catch(()=>[1]);
 events=createInterface({input:child.stdout})[Symbol.asyncIterator]();
 child.stdin.write(JSON.stringify(t)+'\n');
 const ack=JSON.parse((await events.next()).value??'{}');
 if(ack.started!==true||ack.attempt!==t.attempt||ack.job!==t.job)return unknown;
 // Do not depend on the transient authorization of a later read.
 return automatic?'running':status();
}
const automatic=process.argv.includes('--automatic');
if(independent&&automatic)throw Error('independent intake must not spawn a worker');
let starting=null;
async function handle(op){
 if(starting){
   const snapshot=await starting;
   starting=null;
   if(snapshot===unknown)return unknown;
 }
 if(op==='click'){
   const current=read();
   if(current.state!=='not_found')return status();
   if(existsSync(witness))return unknown;
   if(stopped())return 'disabled';
   const reply=admission.read({action:'request',requestKey:pilotKey});
   if(reply.state!=='queued'||!Number.isSafeInteger(reply.commandId))return unknown;
   const t=reserve(reply.commandId);
   if(!t)return unknown;
   // The fault fixture omits the admission ID at the handoff boundary.
   const ack=process.argv.includes('--missing')?{}:{id:t.id,attempt:t.attempt};
   if(ack.id!==t.id||ack.attempt!==t.attempt){hold(t);return unknown;}
   if(independent)return 'queued'; // worker runs separately; receipt is not execution
   // Exactly one response per request. The next read waits for the worker's claim.
   starting=start(t).then(async state=>{
     if(!automatic||state!=='running')return state;
     child.stdin.end('continue\n');
     if((await exit)[0]!==0)return unknown;
     child=null;
     return 'finished';
   }).catch(()=>unknown);
   return 'queued';
 }
 if(op==='finish'&&!automatic&&child){
   child.stdin.end('continue\n');
   if((await exit)[0]!==0)return unknown;
   child=null;
 }
 if(op==='fault')readerFault=true;
 if(op==='restore')readerFault=false;
 if(op==='rollback'&&!stopped())writeFileSync(stopFile,'disabled',{flag:'wx'});
 return status();
}
for await(const line of lines){
 let state='denied';
 try{
   const msg=JSON.parse(line),given=Buffer.from(msg.key??'','hex');
   authorized=typeof msg.key==='string'&&/^[a-f0-9]{64}$/.test(msg.key)&&given.length===secret.length&&timingSafeEqual(secret,given);
   if(authorized&&authorityLive()){
     state=await handle(msg.op);
     if(independent&&msg.op==='click'&&testReplyDelay)await new Promise(resolve=>setTimeout(resolve,testReplyDelay));
   }
 }catch{state=unknown;}finally{authorized=false;}
 process.stdout.write(JSON.stringify(typeof state==='string'?{state}:state)+'\n');
}
if(automatic&&starting)await starting;
if(child)child.stdin.end();
db.close();

