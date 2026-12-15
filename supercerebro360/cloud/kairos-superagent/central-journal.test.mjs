import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,rm,access} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawn,spawnSync} from 'node:child_process';
import {DatabaseSync} from 'node:sqlite';
import {initializeCentralJournal,openCentralJournal} from './central-journal.mjs';
const storeId='lab-central-v1',id='diagnostic-fixture';
const p={taskId:id,type:'prepare',expectedVersion:0,eventId:'p'};
const r={taskId:id,type:'reserve',expectedVersion:1,eventId:'r',attemptId:'first'};
const c={taskId:id,type:'complete',expectedVersion:2,eventId:'c',attemptId:'first',proof:'a'.repeat(64)};
const url=new URL('./central-journal.mjs',import.meta.url).href;
async function fixture(fn){const dir=await mkdtemp(join(tmpdir(),'kairos-central-'));const path=join(dir,'memory.sqlite');try{initializeCentralJournal(path,storeId);await fn(path);}finally{await rm(dir,{recursive:true,force:true});}}
function use(path,fn){const s=openCentralJournal(path,storeId);try{return fn(s);}finally{s.close();}}
function child(path,event){return new Promise((resolve,reject)=>{
 const script='import {openCentralJournal} from '+JSON.stringify(url)+';const s=openCentralJournal('+JSON.stringify(path)+','+JSON.stringify(storeId)+');console.log(JSON.stringify(s.transact('+JSON.stringify(event)+')));s.close();';
 const proc=spawn(process.execPath,['--input-type=module','-e',script],{stdio:['ignore','pipe','pipe']});let out='',err='';proc.stdout.on('data',x=>out+=x);proc.stderr.on('data',x=>err+=x);proc.on('error',reject);proc.on('close',code=>{try{assert.equal(code,0,err);resolve(JSON.parse(out));}catch(e){reject(e);}});
 });}
test('explicit creation; wrong store identity and missing database never auto-create',()=>fixture(async path=>{
 assert.throws(()=>initializeCentralJournal(path,storeId),{code:'EEXIST'});assert.throws(()=>openCentralJournal(path,'different'),/store_identity_mismatch/);
 const missing=path+'.missing';assert.throws(()=>openCentralJournal(missing,storeId));await assert.rejects(access(missing),{code:'ENOENT'});
}));
test('two independent processes compete for one reservation; only one commits',()=>fixture(async path=>{
 use(path,s=>assert.equal(s.transact(p).ok,true));
 const results=await Promise.all([child(path,r),child(path,{...r,eventId:'r2',attemptId:'second'})]);
 assert.equal(results.filter(x=>x.ok&&!x.replayed).length,1);assert.ok(results.every(x=>x.dispatchAuthorized===false));
 use(path,s=>{const state=s.read(id).state;assert.equal(state.status,'reserved');assert.equal(state.events.filter(e=>e.type==='reserve').length,1);assert.equal(state.version,2);});
}));
test('completion survives process restart; identical reserve replay does not append',()=>fixture(async path=>{
 use(path,s=>{assert.equal(s.transact(p).ok,true);assert.equal(s.transact(r).ok,true);});
 assert.equal((await child(path,c)).ok,true);const replay=await child(path,r);assert.equal(replay.replayed,true);assert.equal(replay.dispatchAuthorized,false);
 use(path,s=>{const state=s.read(id).state;assert.equal(state.status,'completed');assert.equal(state.version,3);assert.equal(state.proof,c.proof);});
}));
test('uncertain reservation stays closed to another attempt',()=>fixture(path=>use(path,s=>{
 s.transact(p);s.transact(r);assert.equal(s.transact({...r,type:'uncertain',expectedVersion:2,eventId:'u'}).ok,true);
 assert.equal(s.transact({...r,expectedVersion:3,eventId:'second',attemptId:'other'}).ok,false);assert.equal(s.read(id).state.status,'uncertain');
}))); 
test('raw UPDATE, DELETE and REPLACE are rejected by append-only database triggers',()=>fixture(path=>{
 use(path,s=>s.transact(p));const db=new DatabaseSync(path);try{
  assert.throws(()=>db.exec("UPDATE events SET body='tampered'"),/append_only/);assert.throws(()=>db.exec('DELETE FROM events'),/append_only/);
  assert.throws(()=>db.exec('INSERT OR REPLACE INTO events SELECT * FROM events'),/append_only/);
 }finally{db.close();}use(path,s=>assert.equal(s.read(id).state.version,1));
}));
test('process death with uncommitted SQLite insert does not invent a task',()=>fixture(path=>{
 const script='import {DatabaseSync} from "node:sqlite";const db=new DatabaseSync('+JSON.stringify(path)+');db.exec("BEGIN IMMEDIATE; INSERT INTO events VALUES (\'ghost\',1,\'p\',\'{}\',\'bad\')");process.exit(77);';
 const out=spawnSync(process.execPath,['--input-type=module','-e',script],{encoding:'utf8',timeout:10000});assert.equal(out.status,77,out.stderr);
 use(path,s=>{assert.equal(s.read('ghost').state,null);assert.equal(s.transact(p).ok,true);});
}));
test('corrupt inserted row cannot be trusted or extended',()=>fixture(path=>{
 const db=new DatabaseSync(path);try{db.prepare('INSERT INTO events VALUES (?,?,?,?,?)').run(id,1,'p','{}','bad');}finally{db.close();}
 use(path,s=>{assert.equal(s.read(id).ok,false);assert.equal(s.transact(p).reason,'storage_uncertain_reconcile');});
}));
