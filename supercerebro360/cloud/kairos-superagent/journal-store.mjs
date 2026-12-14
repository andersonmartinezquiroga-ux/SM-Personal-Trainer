// Lab only: single trusted local filesystem; no dispatch authorization or proof authentication.
// Never remove a stranded lock automatically. Do not restore older snapshots over this store.
import {open,readFile,rename,unlink} from 'node:fs/promises';
import {join} from 'node:path';
import {createHash,randomUUID} from 'node:crypto';
import {applyJournal} from './task-journal.mjs';
const blocked=reason=>({ok:false,reason,dispatchAuthorized:false});
const token=s=>typeof s==='string'&&/^[A-Za-z0-9._:-]{1,128}$/.test(s);
async function syncDir(dir){const h=await open(dir,'r');try{await h.sync();}finally{await h.close();}}
function decode(raw,taskId){
  const saved=JSON.parse(raw);let state=null;
  if(saved?.taskId!==taskId||!Array.isArray(saved.events)||saved.events.length<1||saved.events.length>4)throw Error('invalid_snapshot');
  for(const e of saved.events){const r=applyJournal(state,e);if(!r.ok||r.replayed)throw Error('invalid_history');state=r.state;}
  if(JSON.stringify(saved)!==JSON.stringify(state))throw Error('snapshot_mismatch');
  return state;
}
export async function transactJournal(dir,event){
  if(!token(event?.taskId))return blocked('invalid_task');
  const id=event.taskId;
  const input={taskId:id,eventId:event.eventId,expectedVersion:event.expectedVersion,type:event.type,attemptId:event.attemptId,proof:event.proof};
  const key=createHash('sha256').update(id).digest('hex');
  const path=join(dir,key+'.json'),lock=join(dir,key+'.lock');
  let h;try{h=await open(lock,'wx',0o600);}catch(e){return blocked(e.code==='EEXIST'?'locked_reconcile':'storage_unavailable');}
  let result;
  try{
    await h.sync();await h.close();h=null;await syncDir(dir);
    let raw;try{raw=await readFile(path,'utf8');}catch(e){if(e.code!=='ENOENT')throw e;}
    const current=raw===undefined?null:decode(raw,id);
    const r=applyJournal(current,input);
    if(r.ok&&!r.replayed){
      const temp=path+'.'+randomUUID()+'.tmp';const f=await open(temp,'wx',0o600);
      try{await f.writeFile(JSON.stringify(r.state),'utf8');await f.sync();}finally{await f.close();}
      await rename(temp,path);await syncDir(dir);
    }
    result={...r,dispatchAuthorized:false};
    await unlink(lock);await syncDir(dir);
    return result;
  }catch{if(h)await h.close().catch(()=>{});return blocked('storage_uncertain_reconcile');}
}
