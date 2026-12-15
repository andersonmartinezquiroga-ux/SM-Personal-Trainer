// Lab-only SQLite adapter. No network, execution permission, or production migration.
// A trusted host owns the directory and store identity; full database loss/rollback needs an independent backup.
import {DatabaseSync} from 'node:sqlite';
import {openSync,closeSync,lstatSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {applyJournal} from './task-journal.mjs';
const token=s=>typeof s==='string'&&/^[A-Za-z0-9._:-]{1,128}$/.test(s);
const hash=s=>createHash('sha256').update(s).digest('hex');
const blocked=reason=>({ok:false,reason,dispatchAuthorized:false});
function configure(db){db.exec('PRAGMA busy_timeout=5000; PRAGMA synchronous=FULL; PRAGMA recursive_triggers=ON;');}
export function initializeCentralJournal(path,storeId){
 if(typeof path!=='string'||!path||!token(storeId))throw Error('invalid_store');
 // Explicit one-time initialization only. Never overwrite or auto-create on recovery.
 closeSync(openSync(path,'wx',0o600));
 const db=new DatabaseSync(path);
 try{
  configure(db);
  db.exec(`BEGIN IMMEDIATE;
   CREATE TABLE meta (singleton INTEGER PRIMARY KEY CHECK(singleton=1), store_id TEXT NOT NULL, schema_version INTEGER NOT NULL) STRICT;
   CREATE TABLE events (task_id TEXT NOT NULL, version INTEGER NOT NULL CHECK(version BETWEEN 1 AND 4), event_id TEXT NOT NULL, body TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(task_id,version), UNIQUE(task_id,event_id)) STRICT;
   CREATE TRIGGER events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'append_only'); END;
   CREATE TRIGGER events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'append_only'); END;
   CREATE TRIGGER events_no_replace BEFORE INSERT ON events WHEN EXISTS(SELECT 1 FROM events WHERE task_id=NEW.task_id AND (version=NEW.version OR event_id=NEW.event_id)) BEGIN SELECT RAISE(ABORT,'append_only'); END;
   CREATE TRIGGER meta_no_update BEFORE UPDATE ON meta BEGIN SELECT RAISE(ABORT,'immutable_meta'); END;
   CREATE TRIGGER meta_no_delete BEFORE DELETE ON meta BEGIN SELECT RAISE(ABORT,'immutable_meta'); END;`);
  db.prepare('INSERT INTO meta VALUES(1,?,1)').run(storeId);
  db.exec('COMMIT');
 }finally{db.close();}
}
function load(db,taskId){
 let state=null;
 const rows=db.prepare('SELECT version,event_id,body,digest FROM events WHERE task_id=? ORDER BY version LIMIT 5').all(taskId);
 if(rows.length>4)throw Error('invalid_history');
 for(const row of rows){
  if(row.version!==(state?.version??0)+1||hash(row.body)!==row.digest)throw Error('invalid_history');
  const event=JSON.parse(row.body);
  if(event?.taskId!==taskId||event.eventId!==row.event_id)throw Error('invalid_history');
  const r=applyJournal(state,event);
  if(!r.ok||r.replayed||JSON.stringify(r.state.events.at(-1))!==row.body)throw Error('invalid_history');
  state=r.state;
 }
 return state;
}
export function openCentralJournal(path,storeId){
 if(typeof path!=='string'||!path||!token(storeId))throw Error('invalid_store');
 if(!lstatSync(path).isFile())throw Error('store_unavailable');
 const db=new DatabaseSync(path);
 try{
  configure(db);
  const meta=db.prepare('SELECT store_id,schema_version FROM meta WHERE singleton=1').get();
  if(meta?.store_id!==storeId||meta.schema_version!==1)throw Error('store_identity_mismatch');
  // Reject an incomplete schema at open rather than deferring it to the first operation.
  const names=db.prepare("SELECT name FROM sqlite_schema WHERE type='trigger' ORDER BY name").all().map(x=>x.name);
  if(JSON.stringify(names)!==JSON.stringify(['events_no_delete','events_no_replace','events_no_update','meta_no_delete','meta_no_update']))throw Error('store_schema_mismatch');
 }catch(e){db.close();throw e;}
 return Object.freeze({
  read(taskId){
   if(!token(taskId))return blocked('invalid_task');
   try{return {ok:true,state:load(db,taskId),dispatchAuthorized:false};}catch{return blocked('storage_uncertain_reconcile');}
  },
  transact(event){
   if(!token(event?.taskId))return blocked('invalid_task');
   let begun=false;
   try{
    db.exec('BEGIN IMMEDIATE');begun=true;
    const state=load(db,event.taskId),r=applyJournal(state,event);
    if(r.ok&&!r.replayed){
     const last=r.state.events.at(-1),raw=JSON.stringify(last);
     db.prepare('INSERT INTO events(task_id,version,event_id,body,digest) VALUES(?,?,?,?,?)').run(last.taskId,r.state.version,last.eventId,raw,hash(raw));
    }
    db.exec('COMMIT');begun=false;
    return {...r,dispatchAuthorized:false};
   }catch{if(begun)try{db.exec('ROLLBACK');}catch{}return blocked('storage_uncertain_reconcile');}
  },
  close(){db.close();}
 });
}
