// One focal test. Loopback HTTP + real local SQLite fixture, injected pg-like
// transaction adapter. No Neon credentials, no remote connection, no diagnostics.
import {DatabaseSync} from 'node:sqlite';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {kairosIdentity,kairosReceipt,copyReceipt} from './receipt-archive.mjs';
import {neonReadConfig,startNeonReadOnly} from './neon-readonly.mjs';
const h=x=>createHash('sha256').update(x).digest('hex');
const scope={team:'team_synthetic',project:'prj_synthetic',deployment:'dpl_old_fixture'};
const id=kairosIdentity(scope),text=JSON.stringify({sourceIntegrity:'passed',original:{fingerprint:h('fixture'),targetSha256:h('source')},checks:[{name:'ia360',reachable:false,status:null},{name:'kairos',reachable:true,status:401},{name:'pilot',reachable:true,status:200}],dispatchAuthorized:false});
const receipt=kairosReceipt(id,text);
test('isolated Neon read-only path: exact restored receipt, no admission, identity, outage, bounded TLS',async()=>{
 const sqlite=new DatabaseSync(':memory:');
 sqlite.exec("CREATE TABLE render_kairos_diagnostic(slot SMALLINT PRIMARY KEY CHECK(slot=1),identity TEXT UNIQUE NOT NULL,expires_at BIGINT NOT NULL,state TEXT NOT NULL,result TEXT,receipt TEXT)");
 sqlite.prepare("INSERT INTO render_kairos_diagnostic VALUES(1,?,1,'complete',?,?)").run(id,text,receipt);
 const db={query:async(sql,args)=>({rows:sqlite.prepare(sql).all(...(args.length?[Object.fromEntries(args.map((v,i)=>['$'+(i+1),v]))]:[]))})};
 const archive=await copyReceipt({db,scope,expectedReceipt:receipt});
 const host='ep-fixture-pooler.us-east-2.aws.neon.tech';
 const env={PILOT_STORAGE:'neon-readonly',PILOT_NEON_READONLY:'1',PILOT_ISOLATED:'1',NEON_PILOT_HOST:host,NEON_PILOT_ROLE:'fixture_read',DATABASE_URL:'postgresql://fixture_read:synthetic@'+host+'/ia360_render_pilot?sslmode=require&channel_binding=require',
 VERCEL_TEAM_ID:scope.team,VERCEL_PROJECT_ID:scope.project,NEON_ORIGINAL_DEPLOYMENT_ID:scope.deployment,KAIROS_VERCEL_DEPLOYMENT_ID:'dpl_reader',NEON_RECEIPT_SHA256:receipt,NEON_ARCHIVE_SHA256:archive.archiveSha256};
 const config=neonReadConfig(env);
 assert.equal(config.poolOptions.ssl.rejectUnauthorized,true);
 assert.equal(config.poolOptions.ssl.servername,host);
 assert.equal(config.poolOptions.max,1);
 for(const invalid of [{PILOT_ISOLATED:'0'},{PILOT_NEON_READONLY:'0'},{NEON_PILOT_HOST:'ep-wrong.aws.neon.tech'},{DATABASE_URL:env.DATABASE_URL.replace('sslmode=require','sslmode=disable')},{DATABASE_URL:env.DATABASE_URL.replace('/ia360_render_pilot','/neondb')},{DATABASE_URL:env.DATABASE_URL+'&sslmode=disable'},{NEON_ARCHIVE_SHA256:'not-a-digest'}])
  assert.throws(()=>neonReadConfig({...env,...invalid}),/configuration invalid/);
 let calls=[],connections=0,broken=false;
 const pool={connect:async()=>{connections++;if(broken)throw Error('synthetic outage');
  let transaction=false;
  return {query:async(sql,args=[])=>{calls.push(sql);if(sql==='BEGIN READ ONLY'){assert.equal(transaction,false);transaction=true;return{rows:[]};}
   if(sql==='ROLLBACK'){assert.equal(transaction,true);transaction=false;return{rows:[]};}
   assert.equal(transaction,true);assert.match(sql,/^SELECT /);return db.query(sql,args);},release:discard=>{if(!discard)assert.equal(transaction,false);}};
 }};
 const app=await startNeonReadOnly({pool,config,verify:async(req,c)=>req.headers.get('authorization')==='Bearer '+c.VERCEL_DEPLOYMENT_ID});
 try{
  const path=app.url+'/api/kairos-diagnostic'; const auth={authorization:'Bearer dpl_reader'};
  assert.equal((await fetch(app.url+'/healthz')).status,200);
  assert.equal(connections,0);
  assert.equal((await fetch(path)).status,403);
  assert.equal((await fetch(path,{headers:{authorization:'Bearer dpl_other'}})).status,403);
  assert.equal((await fetch(path,{method:'POST',headers:auth})).status,405);
  assert.equal(connections,0);
  const a=await (await fetch(path,{headers:auth})).json();
  assert.deepEqual(a,{state:'complete',id,result:JSON.parse(text),receipt});
  broken=true;
  const out=await fetch(path,{headers:auth});assert.equal(out.status,503);
  assert.deepEqual(await out.json(),{state:'unconfirmed'});
  assert.equal(calls.length,3); // one read-only transaction, no DDL or dispatch
  assert.equal(sqlite.prepare('SELECT count(*) AS n FROM render_kairos_diagnostic').get().n,1);
  console.log(JSON.stringify({identity:id,receipt,archiveSha256:archive.archiveSha256,admissions:0,remoteWrites:0,readTransactions:1,outageStatus:503}));
 }finally{await app.close();sqlite.close();}
});
