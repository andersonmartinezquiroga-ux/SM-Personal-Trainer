import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const {PGlite}=createRequire(import.meta.url)('@electric-sql/pglite');
const dir=mkdtempSync(join(tmpdir(),'ops40-unknown-'));
const sql=name=>readFileSync(new URL(name+'.sql',import.meta.url),'utf8');
const h=x=>createHash('sha256').update(x).digest('hex');
const key='sjm-ops40-panel-pilot-v1-11111111-1111-4111-8111-111111111111-22222222-2222-4222-8222-222222222222';
const attempt='55555555-5555-4555-8555-555555555555',other='66666666-6666-4666-8666-666666666666';
const lowerBound=new Date(Date.now()-60_000).toISOString();
let db=new PGlite(dir);
try{
  await db.exec(`create schema sjm_ops;
  create table sjm_ops.command_jobs(id bigint primary key,request_key text unique,status text,instruction text,intent text,tool_code text,action_code text,target_scope text,authorization_level text,requested_at timestamptz,started_at timestamptz,finished_at timestamptz,result jsonb,evidence jsonb);`);
  await db.query(`insert into sjm_ops.command_jobs values
    (1,$1,'needs_authorization','Operaciones: solicitud piloto retenida','ops40_panel_pilot_v1','control','ops40_native_pilot_hold','internal_owner_pilot','supervised',clock_timestamp(),null,null,null,null)`,[key]);
  const count=async (name,args)=>(await db.query(sql(name),args)).rows.length;
  assert.equal(await count('control-private-claim',[1,key,attempt,lowerBound]),1);
  assert.equal(await count('control-mark-native-unknown',[1,key,other]),0);
  assert.equal(await count('control-mark-native-unknown',[1,key,attempt]),1);
  assert.equal(await count('control-mark-native-unknown',[1,key,attempt]),0);
  await db.close();
  db=new PGlite(dir);
  const row=(await db.query('select status,result,started_at,finished_at from sjm_ops.command_jobs where id=1')).rows[0];
  assert.deepEqual([row.status,row.result.dispatch_state,row.started_at,row.finished_at],['needs_authorization','native_admission_unknown',null,null]);
  assert.equal(row.result.dispatch_attempt,attempt);
  assert.equal(await count('control-private-claim',[1,key,attempt,lowerBound]),0);
  assert.equal(await count('control-private-claim',[1,key,other,lowerBound]),0);
  const turn=h('synthetic exact turn'),artifact=h('synthetic exact artifact');
  assert.equal(await count('control-final-native-receipt',[1,key,attempt,turn,artifact,new Date().toISOString()]),0);
  assert.equal(await count('control-bind-native-turn',[1,key,other,turn,new Date().toISOString()]),0);
  assert.equal(await count('control-bind-native-turn',[1,key,attempt,turn,new Date().toISOString()]),1);
  assert.equal(await count('control-mark-native-unknown',[1,key,attempt]),0);
  assert.equal(await count('control-final-native-receipt',[1,key,attempt,turn,artifact,new Date().toISOString()]),1);
  console.log('PASS: uncertainty persists across reopen; both retry claims rejected; no pre-evidence execution; a later synthetic exact binding resolves the same attempt.');
}finally{try{await db.close();}finally{rmSync(dir,{recursive:true,force:true});}}
