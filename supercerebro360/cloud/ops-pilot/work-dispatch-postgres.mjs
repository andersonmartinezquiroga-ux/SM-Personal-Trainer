// Run only under pg_virtualenv on a disposable GitHub runner.
import assert from 'node:assert/strict';
import test from 'node:test';
import pg from 'pg';
import {dispatchHeldOnce} from './work-control-dispatch.mjs';
import {fixture} from './work-control-dispatch.test.mjs';

test('PostgreSQL: reserve, bind, restart and uncertain reply without resend',async()=>{
 assert.equal(process.env.GITHUB_ACTIONS,'true');
 assert.ok(['localhost','127.0.0.1'].includes(process.env.PGHOST));
 const db=new pg.Pool({max:3,statement_timeout:5000});
 try{
  await db.query(`CREATE SCHEMA sjm_ops;
  CREATE TABLE sjm_ops.command_jobs(id bigint primary key,request_key text unique,status text,instruction text,intent text,tool_code text,action_code text,target_scope text,authorization_level text,requested_at timestamptz,started_at timestamptz,finished_at timestamptz,result jsonb,evidence jsonb)`);
  for(const id of [1,2]){
   const {host,grant,counts}=fixture();
   grant.commandId=id;
   if(id===2)grant.requestKey=grant.requestKey.replace('11111111','33333333');
   await db.query(`INSERT INTO sjm_ops.command_jobs VALUES
    ($1,$2,'needs_authorization','Operaciones: solicitud piloto retenida','ops40_panel_pilot_v1','control','ops40_native_pilot_hold','internal_owner_pilot','supervised',clock_timestamp(),null,null,null,null)`,[id,grant.requestKey]);
   host.db=db;
   host.confirmReservation=async t=>{
    const check=await db.query("SELECT 1 FROM sjm_ops.command_jobs WHERE id=$1 AND result->>'dispatch_attempt'=$2 AND result->>'dispatch_state'='claimed_once'",[id,t.attemptId]);
    return check.rowCount===1;
   };
   if(id===2)host.sendOnce=async()=>{counts.calls++;throw Error('synthetic lost reply');};
   const rs=await Promise.all([dispatchHeldOnce(host),dispatchHeldOnce(host)]);
   assert.equal(counts.calls,1);
   assert.equal(rs.filter(x=>x.state==='admission_bound').length,id===1?1:0);
   const reopened=new pg.Client();
   await reopened.connect();
   try{
    const {rows:[row]}=await reopened.query('SELECT status,result FROM sjm_ops.command_jobs WHERE id=$1',[id]);
    assert.equal(row.status,'needs_authorization');
    assert.equal(row.result.dispatch_state,id===1?'native_turn_bound':'native_admission_unknown');
    assert.equal(row.result.needs_readback,true);
    assert.equal(row.result.native_turn_digest,id===1?'a'.repeat(64):undefined);
    assert.equal((await dispatchHeldOnce({...host,db:reopened})).state,'readback_required');
    assert.equal(counts.calls,1);
   }finally{await reopened.end();}
  }
 }finally{await db.end();}
});
