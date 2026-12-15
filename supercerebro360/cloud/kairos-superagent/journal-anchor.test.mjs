import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,rm,writeFile,readFile,access,readdir} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {transactJournal} from './journal-store.mjs';
import {applyJournal} from './task-journal.mjs';
const id='anchor-fixture',key=createHash('sha256').update(id).digest('hex');
const p={taskId:id,type:'prepare',expectedVersion:0,eventId:'p'};
const r={taskId:id,type:'reserve',expectedVersion:1,eventId:'r',attemptId:'first'};
const c={taskId:id,type:'complete',expectedVersion:2,eventId:'c',attemptId:'first',proof:'a'.repeat(64)};
const sha=v=>createHash('sha256').update(v).digest('hex');
async function fixture(fn){const dir=await mkdtemp(join(tmpdir(),'kairos-anchor-'));try{await fn(dir,join(dir,key+'.json'),join(dir,key+'.anchor'));}finally{await rm(dir,{recursive:true,force:true});}}
async function prepare(dir){assert.equal((await transactJournal(dir,p)).ok,true);}
async function reserve(dir){await prepare(dir);assert.equal((await transactJournal(dir,r)).ok,true);}
async function quarantined(dir){await access(join(dir,key+'.lock'));assert.equal((await transactJournal(dir,p)).reason,'locked_reconcile');}
test('anchor commits exact snapshot hash and version, replay leaves both unchanged',()=>fixture(async(dir,snapshot,anchor)=>{
 await reserve(dir);assert.equal((await transactJournal(dir,c)).ok,true);
 const raw=await readFile(snapshot,'utf8'),marker=await readFile(anchor,'utf8');
 assert.deepEqual(JSON.parse(marker),{schema:1,taskId:id,version:3,sha256:sha(raw)});
 assert.equal((await transactJournal(dir,r)).replayed,true);assert.equal(await readFile(snapshot,'utf8'),raw);assert.equal(await readFile(anchor,'utf8'),marker);
}));
test('deleted reserved snapshot cannot become a new task',()=>fixture(async(dir,snapshot,anchor)=>{
 await reserve(dir);const marker=await readFile(anchor,'utf8');await rm(snapshot);
 assert.equal((await transactJournal(dir,p)).reason,'snapshot_missing_reconcile');assert.equal(await readFile(anchor,'utf8'),marker);await assert.rejects(access(snapshot),{code:'ENOENT'});await quarantined(dir);
}));
test('valid old prepared snapshot cannot authorize second reservation',()=>fixture(async(dir,snapshot,anchor)=>{
 await prepare(dir);const old=await readFile(snapshot,'utf8');assert.equal((await transactJournal(dir,r)).ok,true);const marker=await readFile(anchor,'utf8');await writeFile(snapshot,old);
 assert.equal((await transactJournal(dir,{...r,attemptId:'second',eventId:'r2'})).reason,'anchor_mismatch_reconcile');assert.equal(await readFile(snapshot,'utf8'),old);assert.equal(await readFile(anchor,'utf8'),marker);await quarantined(dir);
}));
test('missing anchor cannot silently adopt a legacy snapshot',()=>fixture(async(dir,snapshot,anchor)=>{
 await reserve(dir);await rm(anchor);const raw=await readFile(snapshot,'utf8');assert.equal((await transactJournal(dir,c)).reason,'anchor_missing_reconcile');assert.equal(await readFile(snapshot,'utf8'),raw);await quarantined(dir);
}));
test('future anchor from interrupted commit blocks previous snapshot',()=>fixture(async(dir,snapshot,anchor)=>{
 await prepare(dir);const raw=await readFile(snapshot,'utf8');const next=applyJournal(JSON.parse(raw),r).state;
 await writeFile(anchor,JSON.stringify({schema:1,taskId:id,version:2,sha256:sha(JSON.stringify(next))}));
 assert.equal((await transactJournal(dir,r)).reason,'anchor_mismatch_reconcile');assert.equal(await readFile(snapshot,'utf8'),raw);await quarantined(dir);
}));
test('invalid first event leaves no persistent anchor or snapshot',()=>fixture(async(dir)=>{
 assert.equal((await transactJournal(dir,r)).ok,false);assert.deepEqual(await readdir(dir),[]);await prepare(dir);
}));
