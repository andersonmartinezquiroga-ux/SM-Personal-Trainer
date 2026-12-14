import assert from 'node:assert/strict';
import test from 'node:test';
import pg from 'pg';
import {runPrivatePilot} from './work-control-pilot.mjs';
import {fixture} from './work-control-dispatch.test.mjs';

test('distinct orders cannot both dispatch, including after a lost reply',async()=>{
 assert.equal(process.env.GITHUB_ACTIONS,'true');
 assert.ok(['localhost','127.0.0.1'].includes(process.env.PGHOST));
 const pool=new pg.Pool({max:4,statement_timeout:5000});
 try{
  await pool.query(`CREATE SCHEMA sjm_ops;
  CREATE TABLE sjm_ops.command_jobs(id bigint primary key,request_key text unique,status text,instruction text,intent text,tool_code text,action_code text,target_scope text,authorization_level text,requested_at timestamptz,started_at timestamptz,finished_at timestamptz,result jsonb,evidence jsonb)`);
  async function setup(){
   const pair=[fixture(),fixture()];
   pair[1].grant.commandId=2;
   pair[1].grant.requestKey=pair[1].grant.requestKey.replace('11111111','33333333');
   for(const {grant,host} of pair){
    host.db=pool;
    await pool.query(`INSERT INTO sjm_ops.command_jobs VALUES
     ($1,$2,'needs_authorization','Operaciones: solicitud piloto retenida','ops40_panel_pilot_v1','control','ops40_native_pilot_hold','internal_owner_pilot','supervised',clock_timestamp(),null,null,null,null)`,[grant.commandId,grant.requestKey]);
   }
   return pair;
  }
  for(const mode of ['bound','uncertain','parallel','revoked']){
   // Reset only the disposable fixture created above, never a connected service.
   await pool.query('TRUNCATE sjm_ops.command_jobs');
   const [a,b]=await setup();
   if(mode==='uncertain')a.host.sendOnce=async()=>{a.counts.calls++;throw Error('lost');};
   if(mode==='revoked')a.host.confirmReservation=async()=>false;
   if(mode==='parallel'){
    let release;
    const both=new Promise(resolve=>{release=resolve;});
    let claims=0;
    for(const x of [a,b])x.host.db={query:async(sql,args)=>{
      const result=await pool.query(sql,args);
      if(args.length===4){if(++claims===2)release();await both;}
      return result;
    }};
    await Promise.all([runPrivatePilot(a.host),runPrivatePilot(b.host)]);
    assert.equal(a.counts.calls+b.counts.calls,0);
   }else{
    const initial=await runPrivatePilot(a.host);
    assert.equal(initial.state,mode==='bound'?'admission_bound':'readback_required');
    assert.equal(a.counts.calls,mode==='revoked'?0:1);
    assert.equal((await runPrivatePilot(b.host)).state,'readback_required');
   }
   const client=new pg.Client();
   await client.connect();
   try{
    for(const x of [a,b])assert.equal((await runPrivatePilot({...x.host,db:client})).state,'readback_required');
    assert.equal(b.counts.calls,0);
    assert.equal(a.counts.calls,['parallel','revoked'].includes(mode)?0:1);
   }finally{await client.end();}
   console.log('PASS distinct requests',mode);
  }
 }finally{await pool.end();}
});
