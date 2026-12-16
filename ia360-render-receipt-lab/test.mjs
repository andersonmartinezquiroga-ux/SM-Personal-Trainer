import { PGlite } from '@electric-sql/pglite';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { start } from './server.mjs';
test('real loopback HTTP and durable local Postgres recovery',async()=>{
 const path=await mkdtemp(join(tmpdir(),'render-pilot-'));
 let db,app;
 const env={VERCEL_TEAM_ID:'team_synthetic',VERCEL_PROJECT_ID:'prj_synthetic',PILOT_EXPIRES_MS:'100000'};
 const verify=async(req)=>req.headers.get('authorization')==='Bearer synthetic-fixture';
 const options=(method='GET')=>({method,headers:{authorization:'Bearer synthetic-fixture'}});
 try{
  db=new PGlite(path);
  app=await start({db,env,verify,clock:()=>100,auto:false});
  const send=(opts)=>fetch(app.url+'/api/pilot',opts);
  assert.equal((await send()).status,403);
  const responses=await Promise.all([send(options('POST')),send(options('POST'))]);
  assert.deepEqual(responses.map(x=>x.status),[202,202]);
  const [a,b]=await Promise.all(responses.map(x=>x.json()));
  assert.equal(a.id,b.id);
  assert.equal((await db.query('SELECT count(*) AS n FROM render_pilot_order')).rows[0].n,1);
  await app.close(); await db.close();
  db=new PGlite(path); app=await start({db,env,verify,clock:()=>200});
  let result;
  for(let i=0;i<40;i++){ result=await (await send(options())).json();if(result.state==='complete')break;await new Promise(r=>setTimeout(r,25)); }
  assert.equal(result.id,a.id); assert.equal(result.result,4); assert.match(result.receipt,/^[a-f0-9]{64}$/);
  assert.deepEqual(await (await send(options('POST'))).json(),result);
  assert.deepEqual(await (await send(options())).json(),result);
 }finally{await app?.close(); await db?.close(); await rm(path,{force:true,recursive:true});}
});
test('expired preexisting row survives drain without reactivation',async()=>{
 const db=new PGlite();
 const env={VERCEL_TEAM_ID:'team_synthetic',VERCEL_PROJECT_ID:'prj_synthetic',PILOT_EXPIRES_MS:'100'};
 let time=50; const app=await start({db,env,verify:async()=>true,clock:()=>time,auto:false});
 try{
  assert.equal((await fetch(app.url+'/api/pilot',{method:'POST'})).status,202);
  time=100; await app.drain();
  assert.equal((await (await fetch(app.url+'/api/pilot')).json()).state,'expired');
  assert.equal((await fetch(app.url+'/api/pilot',{method:'POST'})).status,409);
  assert.equal((await db.query('SELECT receipt FROM render_pilot_order')).rows[0].receipt,null);
 }finally{await app.close();await db.close();}
});
