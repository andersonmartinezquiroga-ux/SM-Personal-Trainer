import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,rm,writeFile,readFile,readdir} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {transactJournal} from './journal-store.mjs';
import {readVerifiedJournal} from './journal-integrity.mjs';
const id='read-anchor-fixture',key=createHash('sha256').update(id).digest('hex');
const p={taskId:id,type:'prepare',expectedVersion:0,eventId:'p'};
const r={taskId:id,type:'reserve',expectedVersion:1,eventId:'r',attemptId:'first'};
const c={taskId:id,type:'complete',expectedVersion:2,eventId:'c',attemptId:'first',proof:'a'.repeat(64)};
async function fixture(fn){const dir=await mkdtemp(join(tmpdir(),'kairos-reader-'));try{await fn(dir,join(dir,key+'.json'),join(dir,key+'.anchor'));}finally{await rm(dir,{recursive:true,force:true});}}
async function prepare(d){assert.equal((await transactJournal(d,p)).ok,true);}
async function complete(d){await prepare(d);assert.equal((await transactJournal(d,r)).ok,true);assert.equal((await transactJournal(d,c)).ok,true);}
test('new task returns null and does not write',()=>fixture(async d=>{assert.deepEqual(await readVerifiedJournal(d,id),{ok:true,state:null,dispatchAuthorized:false});assert.deepEqual(await readdir(d),[]);}));
test('completed anchored state is recovered read-only',()=>fixture(async(d,s,a)=>{await complete(d);const before=await Promise.all([readFile(s),readFile(a)]);const out=await readVerifiedJournal(d,id);assert.equal(out.ok,true);assert.equal(out.state.status,'completed');assert.equal(out.state.version,3);assert.equal(out.dispatchAuthorized,false);assert.deepEqual(await Promise.all([readFile(s),readFile(a)]),before);}));
test('missing snapshot is not a new task',()=>fixture(async(d,s)=>{await complete(d);await rm(s);assert.equal((await readVerifiedJournal(d,id)).reason,'snapshot_missing_reconcile');}));
test('older valid snapshot is denied',()=>fixture(async(d,s)=>{await prepare(d);const old=await readFile(s);await transactJournal(d,r);await writeFile(s,old);assert.equal((await readVerifiedJournal(d,id)).reason,'anchor_mismatch_reconcile');}));
test('unanchored legacy completed state is denied',()=>fixture(async(d,s,a)=>{await complete(d);await rm(a);assert.equal((await readVerifiedJournal(d,id)).reason,'anchor_missing_reconcile');}));
test('stranded lock blocks read without removal',()=>fixture(async d=>{await complete(d);const lock=join(d,key+'.lock');await writeFile(lock,'retain');assert.equal((await readVerifiedJournal(d,id)).reason,'locked_reconcile');assert.equal(await readFile(lock,'utf8'),'retain');}));
test('absent directory cannot appear new',()=>fixture(async d=>{assert.equal((await readVerifiedJournal(join(d,'missing'),id)).ok,false);}));
