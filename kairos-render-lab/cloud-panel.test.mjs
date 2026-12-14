import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import {serveCloudPanel} from './cloud-panel.mjs';
test('cloud panel HTTP contract: no credentials, strict routes and five controls',async()=>{
 const s=http.createServer((req,res)=>serveCloudPanel(req,res,new URL(req.url,'http://localhost').pathname));
 await new Promise(r=>s.listen(0,'127.0.0.1',r));
 const url='http://127.0.0.1:'+s.address().port;
 try{
 const redirect=await fetch(url+'/cloud',{redirect:'manual'});assert.equal(redirect.status,308);assert.equal(redirect.headers.get('location'),'/cloud/');
 const page=await fetch(url+'/cloud/');assert.equal(page.status,200);assert.match(page.headers.get('content-security-policy'),/frame-ancestors 'none'/);
 assert.equal(page.headers.get('cache-control'),'no-store');
 const body=await page.text();assert.equal((body.match(/data-action=/g)||[]).length,5);assert.match(body,/id="commands" hidden/);
 for(const action of ['all']) assert.match(body,new RegExp('data-action="'+action+'" data-unavailable disabled'));
 assert.match(body,/data-action="control">PROBAR CONTROL/);assert.match(body,/data-action="operations">COMPROBAR OPERACIONES/);assert.match(page.headers.get('content-security-policy'),/connect-src [^;]+https:\/\/api\.github\.com;/);
 assert.match(body,/VER COBERTURA DE RADAR/);assert.match(body,/type="password"/);assert.doesNotMatch(body,/service_role|sb_secret_/);
 for(const file of ['panel.css','panel.mjs','public_config.mjs','cloud_controls.mjs','brain_readiness.mjs','operations_evidence.mjs','radar_coverage.mjs']){const r=await fetch(url+'/cloud/'+file);assert.equal(r.status,200);assert.doesNotMatch(await r.text(),/sb_secret_[A-Za-z0-9_-]+/);}
 const ctrl=await (await fetch(url+'/cloud/cloud_controls.mjs')).text();assert.doesNotMatch(ctrl,/sjm_kairos_owner_siga_v1/);
 const cfg=await (await fetch(url+'/cloud/public_config.mjs')).text();assert.match(cfg,/sb_publishable_/);
 assert.equal((await fetch(url+'/cloud/test_cloud_controls.mjs')).status,404);
 assert.equal((await fetch(url+'/cloud/.env')).status,404);
 assert.equal((await fetch(url+'/cloud/',{method:'POST',body:'not a real password'})).status,405);
 assert.equal(await (await fetch(url+'/cloud/',{method:'HEAD'})).text(),'');
 }finally{await new Promise(r=>s.close(r));}
});
