// Lab only: single trusted local filesystem; no dispatch authorization or proof authentication.
// A separate durable anchor detects a missing or rolled-back snapshot. Never clear a stranded lock.
// Legacy snapshots without anchors require offline migration; loss/rollback of both files is not detectable here.
import {open,readFile,rename,unlink} from 'node:fs/promises';
import {join} from 'node:path';
import {createHash,randomUUID} from 'node:crypto';
import {applyJournal} from './task-journal.mjs';
const blocked=reason=>({ok:false,reason,dispatchAuthorized:false});
const token=s=>typeof s==='string'&&/^[A-Za-z0-9._:-]{1,128}$/.test(s);
const hash=v=>createHash('sha256').update(v).digest('hex');
async function syncDir(dir){const h=await open(dir,'r');try{await h.sync();}finally{await h.close();}}
async function optionalRead(path){try{return await readFile(path,'utf8');}catch(e){if(e.code==='ENOENT')return undefined;throw e;}}
async function stagedWrite(path,raw){
  const temp=path+'.'+randomUUID()+'.tmp';const f=await open(temp,'wx',0o600);
  try{await f.writeFile(raw,'utf8');await f.sync();}finally{await f.close();}
  return temp;
}
function decode(raw,taskId){
  const saved=JSON.parse(raw);let state=null;
  if(saved?.taskId!==taskId||!Array.isArray(saved.events)||saved.events.length<1||saved.events.length>4)throw Error('invalid_snapshot');
  for(const e of saved.events){const r=applyJournal(state,e);if(!r.ok||r.replayed)throw Error('invalid_history');state=r.state;}
  if(JSON.stringify(saved)!==JSON.stringify(state))throw Error('snapshot_mismatch');
  return state;
}
function anchorFor(state,raw){return JSON.stringify({schema:1,taskId:state.taskId,version:state.version,sha256:hash(raw)});}
export async function transactJournal(dir,event){
  if(!token(event?.taskId))return blocked('invalid_task');
  const id=event.taskId;
  const input={taskId:id,eventId:event.eventId,expectedVersion:event.expectedVersion,type:event.type,attemptId:event.attemptId,proof:event.proof};
  const key=hash(id),path=join(dir,key+'.json'),lock=join(dir,key+'.lock'),anchor=join(dir,key+'.anchor');
  let h;try{h=await open(lock,'wx',0o600);}catch(e){return blocked(e.code==='EEXIST'?'locked_reconcile':'storage_unavailable');}
  try{
    await h.sync();await h.close();h=null;await syncDir(dir);
    const raw=await optionalRead(path),marker=await optionalRead(anchor);
    // Keep the lock on ambiguous or missing history. Never treat it as a new task.
    if(raw===undefined&&marker!==undefined)return blocked('snapshot_missing_reconcile');
    const current=raw===undefined?null:decode(raw,id);
    if(current&&marker===undefined)return blocked('anchor_missing_reconcile');
    if(current&&marker!==anchorFor(current,raw))return blocked('anchor_mismatch_reconcile');
    const r=applyJournal(current,input);
    if(r.ok&&!r.replayed){
      const next=JSON.stringify(r.state);
      const snapshotTemp=await stagedWrite(path,next);
      const anchorTemp=await stagedWrite(anchor,anchorFor(r.state,next));
      // Advance the anchor first. An interruption between these renames must block, not retry.
      await rename(anchorTemp,anchor);await syncDir(dir);
      await rename(snapshotTemp,path);await syncDir(dir);
    }
    await unlink(lock);await syncDir(dir);
    return {...r,dispatchAuthorized:false};
  }catch{if(h)await h.close().catch(()=>{});return blocked('storage_uncertain_reconcile');}
}
