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
test('real Kairós source/journal receipt with separate durable auth, fixed checks, and untouched old receipt',async()=>{
 const path=await mkdtemp(join(tmpdir(),'kairos-pilot-'));
 let db,app;
 const env={VERCEL_TEAM_ID:'team_synthetic',VERCEL_PROJECT_ID:'prj_synthetic',PILOT_EXPIRES_MS:'100000',VERCEL_DEPLOYMENT_ID:'dpl_old',KAIROS_EXPIRES_MS:'100000',KAIROS_VERCEL_DEPLOYMENT_ID:'dpl_kairos'};
 const verify=async(req,c)=>req.headers.get('authorization')==='Bearer '+c.VERCEL_DEPLOYMENT_ID;
 const calls=[];
 const probeFetch=async(url,options)=>{ calls.push([url,options]); return new Response('',{status:url.endsWith('/healthz')?200:401}); };
 const opts=(method='GET',id='dpl_kairos')=>({method,headers:{authorization:'Bearer '+id}});
 try{
 db=new PGlite(path);
 app=await start({db,env,verify,clock:()=>100,probeFetch,auto:false});
 const get=(route,opts)=>fetch(app.url+route,opts);
 assert.equal((await get('/api/pilot',opts('POST','dpl_old'))).status,202); await app.drain();
 const old=await (await get('/api/pilot',opts('GET','dpl_old'))).json();
 assert.equal(old.state,'complete');
 assert.equal((await get('/api/kairos-diagnostic',opts('POST','dpl_old'))).status,403);
 const pair=await Promise.all([get('/api/kairos-diagnostic',opts('POST')),get('/api/kairos-diagnostic',opts('POST'))]);
 assert.deepEqual(pair.map(x=>x.status),[202,202]);
 const [a,b]=await Promise.all(pair.map(x=>x.json())); assert.equal(a.id,b.id);
 await app.close();await db.close();
 db=new PGlite(path);app=await start({db,env,verify,clock:()=>200,probeFetch});
 let result;
 for(let i=0;i<40;i++){result=await (await get('/api/kairos-diagnostic',opts())).json();if(result.state==='complete')break;await new Promise(r=>setTimeout(r,25));}
 assert.equal(result.state,'complete'); assert.equal(result.id,a.id);
 assert.equal(result.result.sourceIntegrity,'passed');assert.equal(result.result.dispatchAuthorized,false);
 assert.match(result.result.original.fingerprint,/^[a-f0-9]{64}$/);
 assert.deepEqual(result.result.checks.map(x=>x.status),[401,401,200]);
 assert.equal(calls.length,3);assert.ok(calls.every(([,o])=>o.redirect==='manual'&&!o.headers&&!o.body));
 assert.equal((await get('/api/kairos-diagnostic',opts('POST'))).status,200);
 assert.deepEqual(await (await get('/api/kairos-diagnostic',opts())).json(),result);
 assert.deepEqual(await (await get('/api/pilot',opts('GET','dpl_old'))).json(),old);
 assert.equal(calls.length,3);
 }finally{await app?.close();await db?.close();await rm(path,{force:true,recursive:true});}
});
