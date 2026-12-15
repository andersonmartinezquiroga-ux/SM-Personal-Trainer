// Read-only advisory view of a trusted local journal. No dispatch or recovery authorization.
import {readFile,lstat} from 'node:fs/promises';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {applyJournal} from './task-journal.mjs';
const hash=v=>createHash('sha256').update(v).digest('hex');
const blocked=reason=>({ok:false,reason,dispatchAuthorized:false});
async function optional(path){try{return await readFile(path,'utf8');}catch(e){if(e.code==='ENOENT')return undefined;throw e;}}
async function locked(path){try{await lstat(path);return true;}catch(e){if(e.code==='ENOENT')return false;throw e;}}
export async function readVerifiedJournal(dir,id){
 if(typeof dir!=='string'||!dir||typeof id!=='string'||!(/^[A-Za-z0-9._:-]{1,128}$/).test(id))return blocked('invalid_task');
 const key=hash(id),path=join(dir,key+'.json'),anchor=join(dir,key+'.anchor'),lock=join(dir,key+'.lock');
 try{
  // A missing directory is not a new task.
  if(!(await lstat(dir)).isDirectory())return blocked('storage_unavailable');
  if(await locked(lock))return blocked('locked_reconcile');
  const raw=await optional(path),marker=await optional(anchor);
  // A concurrent writer must not produce a mixed advisory view.
  if(await locked(lock)||raw!==await optional(path)||marker!==await optional(anchor)||await locked(lock))return blocked('journal_changed_reconcile');
  if(raw===undefined)return marker===undefined?{ok:true,state:null,dispatchAuthorized:false}:blocked('snapshot_missing_reconcile');
  if(marker===undefined)return blocked('anchor_missing_reconcile');
  const saved=JSON.parse(raw);let state=null;
  if(saved?.taskId!==id||!Array.isArray(saved.events)||saved.events.length<1||saved.events.length>4)return blocked('invalid_journal');
  for(const event of saved.events){const r=applyJournal(state,event);if(!r.ok||r.replayed)return blocked('invalid_history');state=r.state;}
  if(JSON.stringify(saved)!==JSON.stringify(state))return blocked('invalid_journal');
  if(marker!==JSON.stringify({schema:1,taskId:id,version:state.version,sha256:hash(raw)}))return blocked('anchor_mismatch_reconcile');
  return {ok:true,state,dispatchAuthorized:false};
 }catch{return blocked('storage_uncertain_reconcile');}
}
