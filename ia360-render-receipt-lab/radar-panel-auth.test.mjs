import {test} from 'node:test';import assert from 'node:assert/strict';import {createHash,generateKeyPairSync,sign} from 'node:crypto';import {startNeonReadOnly,neonReadConfig} from './neon-readonly.mjs';
const {publicKey,privateKey}=generateKeyPairSync('rsa',{modulusLength:2048});const jwk={...publicKey.export({format:'jwk'}),kid:'fixture',alg:'RS256',use:'sig'};
const slug='synthetic',team='team_fixture',project='prj_fixture',name='fixture-project',current='dpl_current',legacy='dpl_legacy',panel='dpl_new_panel';
const hash=createHash('sha256').update('fixture').digest('hex');
const env={PILOT_STORAGE:'neon-readonly',PILOT_NEON_READONLY:'1',PILOT_ISOLATED:'1',NEON_PILOT_HOST:'ep-fixture.us-east-2.aws.neon.tech',NEON_PILOT_ROLE:'fixture_read',DATABASE_URL:'postgresql://fixture_read:synthetic@ep-fixture.us-east-2.aws.neon.tech/ia360_render_pilot?sslmode=require',NEON_ORIGINAL_DEPLOYMENT_ID:'dpl_source',NEON_RECEIPT_SHA256:hash,NEON_ARCHIVE_SHA256:hash,NEON_RADAR_AGGREGATE:'1',KAIROS_VERCEL_DEPLOYMENT_ID:current,NEON_LEGACY_RECEIPT_DEPLOYMENT_ID:legacy,NEON_RADAR_PANEL_DEPLOYMENT_ID:panel,VERCEL_TEAM_SLUG:slug,VERCEL_TEAM_ID:team,VERCEL_PROJECT_NAME:name,VERCEL_PROJECT_ID:project,VERCEL_ISSUER_MODE:'team',VERCEL_PINNED_JWKS:JSON.stringify({keys:[jwk]})};
const token=(d,extra={})=>{const now=Math.floor(Date.now()/1000);const b=o=>Buffer.from(JSON.stringify(o)).toString('base64url');const p=b({alg:'RS256',typ:'JWT',kid:'fixture'})+'.'+b({iss:'https://oidc.vercel.com/'+slug,aud:'https://vercel.com/'+slug,sub:'owner:'+slug+':project:'+name+':environment:preview',owner_id:team,project_id:project,deployment_id:d,environment:'preview',iat:now-1,nbf:now-1,exp:now+60,...extra});return p+'.'+sign('RSA-SHA256',Buffer.from(p),privateKey).toString('base64url')};
const summary={schema:1,source:'Airtable',historical_records:2,opportunities_total:3,opportunity_statuses:[{status:'Identificada',count:3}],scope:'aggregate_only',individual_receipts_verified:false,dispatchAuthorized:false};const payload=JSON.stringify(summary);
test('optional panel pin must be exact, distinct and enabled',()=>{assert.equal(neonReadConfig(env).radarPanelAuthEnv.VERCEL_DEPLOYMENT_ID,panel);for(const change of [{NEON_RADAR_PANEL_DEPLOYMENT_ID:'*'},{NEON_RADAR_PANEL_DEPLOYMENT_ID:current},{NEON_RADAR_PANEL_DEPLOYMENT_ID:legacy},{NEON_RADAR_AGGREGATE:'0'}])assert.throws(()=>neonReadConfig({...env,...change}),/configuration invalid/);const copy={...env};delete copy.NEON_RADAR_PANEL_DEPLOYMENT_ID;assert.equal(neonReadConfig(copy).radarPanelAuthEnv,null);});
test('signed identities: panel and current Radar only; panel never receipt; deny unrelated/expired/POST without DB',async()=>{
 let calls=0;const pool={connect:async()=>{calls++;return{query:async sql=>{if(sql==='BEGIN READ ONLY'||sql==='ROLLBACK')return{rows:[]};assert.match(sql,/^SELECT snapshot_sha256,captured_at,payload FROM public\.radar_aggregate_snapshot_lab/);return{rows:[{payload,snapshot_sha256:createHash('sha256').update(payload).digest('hex'),captured_at:'2026-01-01T00:00:00Z'}]}},release:()=>{}}}};
 const app=await startNeonReadOnly({pool,config:neonReadConfig(env)});
 const route='/api/radar-aggregate',receipt='/api/kairos-diagnostic';const req=(path,t,method='GET')=>fetch(app.url+path,{method,headers:{authorization:'Bearer '+t}});
 try{
  for(const t of [token(legacy),token('dpl_foreign'),token(panel,{owner_id:'team_other'}),token(panel,{project_id:'prj_other'}),token(panel,{exp:1}),token(panel,{environment:'production'})])assert.equal((await req(route,t)).status,403);
  assert.equal((await req(receipt,token(panel))).status,403);assert.equal((await req(route,token(panel),'POST')).status,405);assert.equal(calls,0);
  for(const d of [current,panel]){const r=await req(route,token(d));assert.equal(r.status,200);assert.deepEqual((await r.json()).summary,summary);}
  assert.equal(calls,2);
 }finally{await app.close();}
});

test('latest exact viewer is aggregate-only and analysis only, previous pins preserved',async()=>{
 const latest='dpl_latest_test';
 const cfg=neonReadConfig({...env,NEON_RADAR_LATEST_DEPLOYMENT_ID:latest});
 assert.equal(neonReadConfig({...env,NEON_RADAR_LATEST_DEPLOYMENT_ID:panel}).latestRadarAuthEnv.VERCEL_DEPLOYMENT_ID,panel);
 for(const x of ['*',current,legacy])assert.throws(()=>neonReadConfig({...env,NEON_RADAR_LATEST_DEPLOYMENT_ID:x}),/configuration invalid/);
 let calls=0;
 const pool={connect:async()=>{calls++;return{query:async sql=>{if(sql==='BEGIN READ ONLY'||sql==='ROLLBACK')return{rows:[]};assert.match(sql,/^SELECT snapshot_sha256,captured_at,payload FROM public\.radar_aggregate_snapshot_lab/);return{rows:[{payload,snapshot_sha256:createHash('sha256').update(payload).digest('hex'),captured_at:'2026-01-01T00:00:00Z'}]}},release:()=>{}}}};
 const app=await startNeonReadOnly({pool,config:cfg});
 const req=(path,d,method='GET')=>fetch(app.url+path,{method,headers:{authorization:'Bearer '+token(d)}});
 try{
  const route='/api/radar-aggregate',analysis='/api/radar-analysis',receipt='/api/kairos-diagnostic';
  for(const d of [legacy,current,panel,'dpl_foreign'])assert.equal((await req(analysis,d)).status,403);
  assert.equal((await req(receipt,latest)).status,403);
  assert.equal((await req(analysis,latest,'POST')).status,405);
  assert.equal(calls,0);
  for(const d of [current,panel,latest])assert.equal((await req(route,d)).status,200);
  const r=await req(analysis,latest);assert.equal(r.status,200);
  const result=await r.json();assert.equal(result.receipt.opportunities_total,summary.opportunities_total);
  assert.equal(result.receipt.externalSubmission,false);
  assert.equal(calls,4);
 }finally{await app.close();}
});

test('chat preview pin is exact, distinct, optional and aggregate-gated',()=>{
 const chat='dpl_chat_preview',latest='dpl_latest';
 const base={...env,NEON_RADAR_LATEST_DEPLOYMENT_ID:latest};
 assert.equal(neonReadConfig(base).chatRadarAuthEnv,null);
 assert.equal(neonReadConfig({...base,NEON_RADAR_CHAT_PREVIEW_DEPLOYMENT_ID:chat}).chatRadarAuthEnv.VERCEL_DEPLOYMENT_ID,chat);
 for(const invalid of ['*','',current,legacy,panel,latest]) assert.throws(()=>neonReadConfig({...base,NEON_RADAR_CHAT_PREVIEW_DEPLOYMENT_ID:invalid}),/configuration invalid/);
 assert.throws(()=>neonReadConfig({...base,NEON_RADAR_CHAT_PREVIEW_DEPLOYMENT_ID:chat,NEON_RADAR_AGGREGATE:'0'}),/configuration invalid/);
});
test('chat preview GET aggregate only; old viewers intact and other identities fail closed',async()=>{
 const chat='dpl_chat_preview',latest='dpl_latest';
 let calls=0;
 const pool={connect:async()=>{calls++;return{query:async sql=>{
  if(sql==='BEGIN READ ONLY'||sql==='ROLLBACK')return{rows:[]};
  assert.match(sql,/^SELECT snapshot_sha256,captured_at,payload FROM public\.radar_aggregate_snapshot_lab/);
  return{rows:[{payload,snapshot_sha256:createHash('sha256').update(payload).digest('hex'),captured_at:'2026-01-01T00:00:00Z'}]};
 },release:()=>{}}}};
 const app=await startNeonReadOnly({pool,config:neonReadConfig({...env,NEON_RADAR_LATEST_DEPLOYMENT_ID:latest,NEON_RADAR_CHAT_PREVIEW_DEPLOYMENT_ID:chat})});
 const route='/api/radar-aggregate';
 const req=(path,t,method='GET')=>fetch(app.url+path,{method,headers:{authorization:'Bearer '+t}});
 try{
  const valid=token(chat),parts=valid.split('.');
  const forged=parts[0]+'.'+parts[1]+'.'+(parts[2][0]==='A'?'B':'A')+parts[2].slice(1);
  for(const t of [token(legacy),token('dpl_foreign'),token(chat,{owner_id:'team_other'}),token(chat,{project_id:'prj_other'}),token(chat,{aud:'https://vercel.com/other'}),token(chat,{sub:'other'}),token(chat,{iss:'https://oidc.vercel.com/other'}),token(chat,{exp:1}),token(chat,{environment:'production'}),forged,'']) assert.equal((await req(route,t)).status,403);
  assert.equal((await req('/api/kairos-diagnostic',valid)).status,403);
  assert.equal((await req('/api/radar-analysis',valid)).status,403);
  assert.equal((await req(route,valid,'POST')).status,405);
  assert.equal(calls,0);
  for(const d of [current,panel,latest,chat]){const res=await req(route,token(d));assert.equal(res.status,200);assert.deepEqual((await res.json()).summary,summary);}
  assert.equal(calls,4);
 }finally{await app.close();}
});

test('seven explicitly pinned releases remain read-only; eighth and duplicates denied',async()=>{const ids=['dpl_release1','dpl_release2','dpl_release3','dpl_release4','dpl_release5','dpl_release6','dpl_release7'];const releaseEnv={...env,NEON_RADAR_CHAT_RELEASE_DEPLOYMENT_IDS:ids.join(',')};const cfg=neonReadConfig(releaseEnv);assert.deepEqual(cfg.chatReleaseAuthEnvs.map(x=>x.VERCEL_DEPLOYMENT_ID),ids);for(const invalid of [[...ids,'dpl_eight'],[...ids.slice(0,6),ids[0]],[...ids.slice(0,6),'*'],[...ids.slice(0,6),current]])assert.throws(()=>neonReadConfig({...releaseEnv,NEON_RADAR_CHAT_RELEASE_DEPLOYMENT_IDS:invalid.join(',')}),/configuration invalid/);let calls=0;const pool={connect:async()=>{calls++;return{query:async sql=>{if(sql==='BEGIN READ ONLY'||sql==='ROLLBACK')return{rows:[]};assert.match(sql,/^SELECT snapshot_sha256,captured_at,payload FROM public\.radar_aggregate_snapshot_lab/);return{rows:[{payload,snapshot_sha256:createHash('sha256').update(payload).digest('hex'),captured_at:'2026-01-01T00:00:00Z'}]}},release:()=>{}}}};const app=await startNeonReadOnly({pool,config:cfg});const req=(path,d,method='GET')=>fetch(app.url+path,{method,headers:{authorization:'Bearer '+token(d)}});try{assert.equal((await req('/api/radar-aggregate','dpl_unknown')).status,403);assert.equal((await req('/api/radar-aggregate',ids[6],'POST')).status,405);assert.equal((await req('/api/kairos-diagnostic',ids[6])).status,403);assert.equal(calls,0);for(const id of ids)assert.equal((await req('/api/radar-aggregate',id)).status,200);assert.equal(calls,7);}finally{await app.close()}});
