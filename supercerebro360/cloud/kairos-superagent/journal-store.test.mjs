import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,rm,writeFile,readFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {transactJournal} from './journal-store.mjs';
const ev=(type,expectedVersion,eventId,extra={})=>({taskId:'task-1',type,expectedVersion,eventId,...extra});
const p=ev('prepare',0,'p'),r=ev('reserve',1,'r',{attemptId:'a'}),c=ev('complete',2,'c',{attemptId:'a',proof:'a'.repeat(64)});
const key=createHash('sha256').update(p.taskId).digest('hex');
async function fixture(fn){const d=await mkdtemp(join(tmpdir(),'kairos-store-'));try{await fn(d);}finally{await rm(d,{recursive:true,force:true});}}
test('persist and recover between independent calls',()=>fixture(async d=>{assert.equal((await transactJournal(d,p)).state.status,'prepared');assert.equal((await transactJournal(d,r)).state.status,'reserved');assert.equal((await transactJournal(d,c)).state.status,'completed');assert.equal((await transactJournal(d,r)).replayed,true);assert.equal((await transactJournal(d,ev('reserve',3,'new',{attemptId:'b'}))).ok,false);}));
test('simultaneous reservations only one new commit',()=>fixture(async d=>{await transactJournal(d,p);const out=await Promise.all([transactJournal(d,r),transactJournal(d,{...r,eventId:'other',attemptId:'b'})]);assert.equal(out.filter(x=>x.ok&&!x.replayed).length,1);assert.ok(out.every(x=>x.dispatchAuthorized===false));}));
test('stranded lock prevents further mutation',()=>fixture(async d=>{await transactJournal(d,p);await writeFile(join(d,key+'.lock'),'');assert.equal((await transactJournal(d,r)).reason,'locked_reconcile');}));
test('tampered state remains blocked',()=>fixture(async d=>{await transactJournal(d,p);const path=join(d,key+'.json');const s=JSON.parse(await readFile(path,'utf8'));s.status='completed';await writeFile(path,JSON.stringify(s));assert.equal((await transactJournal(d,r)).reason,'storage_uncertain_reconcile');assert.equal((await transactJournal(d,r)).reason,'locked_reconcile');}));
test('no task payload persisted',()=>fixture(async d=>{await transactJournal(d,{...p,privateText:'SECRET'});assert.ok(!(await readFile(join(d,key+'.json'),'utf8')).includes('SECRET'));}));
test('invalid task identifier is denied',()=>fixture(async d=>assert.equal((await transactJournal(d,{...p,taskId:'../outside'})).reason,'invalid_task')));
test('missing directory blocks safely',()=>fixture(async d=>assert.equal((await transactJournal(join(d,'missing'),p)).reason,'storage_unavailable')));
test('uncertain reservation cannot be resent',()=>fixture(async d=>{await transactJournal(d,p);await transactJournal(d,r);await transactJournal(d,ev('uncertain',2,'u',{attemptId:'a'}));assert.equal((await transactJournal(d,ev('reserve',3,'new',{attemptId:'b'}))).ok,false);assert.equal((await transactJournal(d,ev('confirm_completed',3,'q',{attemptId:'a',proof:'b'.repeat(64)}))).state.status,'completed');}));
