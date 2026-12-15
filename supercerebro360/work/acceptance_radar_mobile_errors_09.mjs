// Real Chromium with mobile viewport. Actual Radar panel, host and handler; synthetic loopback only.
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {execFileSync} from 'node:child_process';
import {chromium} from 'playwright';
import {createRadarHandler} from './ia360-radar-handler.mjs';
const baseline=process.argv.includes('--baseline');
const base='4ad70d29b11215634365b37ec2485f7b59eca78b';
const files=['ia360-radar-panel.js','ia360-radar-host.js'];
const source=Object.fromEntries(await Promise.all(files.map(async f=>[f,baseline?
  execFileSync('git',['show',base+':supercerebro360/work/'+f],{encoding:'utf8'}):
  await readFile(new URL('./'+f,import.meta.url),'utf8')])));
const snapshot=(n=17)=>({snapshot_at:'2026-12-15T15:00:00Z',directory:[],additional:[],counts:{registered:n},jobs:{finished:7,total:8},factory:{stations:40}});
let mode='good', requests=0;
const handler=createRadarHandler({authorize:async()=>mode!=='unauthorized',readSnapshot:async()=>{
 if(mode==='unavailable')throw Error('synthetic upstream failure');
 return snapshot();
}});
const html='<!doctype html><html lang="es"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Radar lab</title><sjm-radar-panel></sjm-radar-panel><script type="module">import "./ia360-radar-panel.js";import {connectRadarPanel} from "./ia360-radar-host.js";window.lab=connectRadarPanel(document.querySelector("sjm-radar-panel"),{timeoutMs:1000});</script></html>';
const server=createServer(async(req,res)=>{
 const path=new URL(req.url,'http://127.0.0.1').pathname;
 const reply=(status,body,type='application/json')=>{if(res.destroyed)return;res.writeHead(status,{'Content-Type':type,'Cache-Control':'no-store'});res.end(typeof body==='string'?body:JSON.stringify(body));};
 if(path==='/'){reply(200,html,'text/html');return;}
 if(path.slice(1) in source){reply(200,source[path.slice(1)],'text/javascript');return;}
 if(path==='/favicon.ico'){reply(204,'','text/plain');return;}
 if(path!=='/api/radar/snapshot'||req.method!=='GET'){reply(405,{error:'blocked'});return;}
 requests++;
 if(mode==='contradiction'){reply(200,{ok:false,error:'synthetic error',snapshot:snapshot(98765)});return;}
 if(mode==='nested'){reply(200,{snapshot:{...snapshot(98765),success:false}});return;}
 if(mode==='malformed'){reply(200,'{');return;}
 if(mode==='invalid'){reply(200,{snapshot:{...snapshot(),counts:[]}});return;}
 if(mode==='nonjson'){reply(200,'not json','text/plain');return;}
 if(mode==='slow'){setTimeout(()=>reply(200,{snapshot:snapshot(98765)}),2200).unref();return;}
 res.status=n=>{res.statusCode=n;return res;};
 res.json=body=>reply(res.statusCode,body);
 await handler(req,res);
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));
const origin='http://127.0.0.1:'+server.address().port;
let browser;const external=[],errors=[],checks=[];
try{
 browser=await chromium.launch({headless:true});
 const ctx=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true,serviceWorkers:'block'});
 await ctx.route('**/*',route=>{
  if(new URL(route.request().url()).origin!==origin){external.push(route.request().url());return route.abort();}
  if(mode==='network'&&route.request().url().endsWith('/api/radar/snapshot'))return route.abort('failed');
  return route.continue();
 });
 const page=await ctx.newPage();
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto(origin);
 await page.waitForFunction(()=>!!window.lab);
 const panel=page.locator('sjm-radar-panel');
 const refresh=panel.getByRole('button',{name:'Actualizar estado'});
 const alert=panel.getByRole('alert');
 const stat=panel.locator('.stat');
 async function success(){
  mode='good';await refresh.tap();
  await panel.getByText('Corte de datos:',{exact:false}).waitFor();
  assert.equal(await stat.count(),4);
  assert.equal(await alert.count(),0);
 }
 await success();
 if(baseline){
  mode='contradiction';await refresh.tap();
  await panel.getByText('98765',{exact:true}).waitFor();
  assert.equal(await alert.count(),0);
  assert.equal(await stat.count(),4);
  console.log(JSON.stringify({baseline:'DEFECT_REPRODUCED',http:200,logical_error:true,false_snapshot_visible:true,alert_visible:false}));
 }else{
  async function failure(name,selected,pattern){
   mode=selected;await refresh.tap();await alert.waitFor();
   assert.match(await alert.innerText(),pattern);
   assert.equal(await stat.count(),0);
   assert.equal(await panel.getByText('Corte de datos:',{exact:false}).count(),0);
   assert.equal(await panel.getByText('98765',{exact:true}).count(),0);
   assert.equal(await refresh.isEnabled(),true);
   assert.ok(await alert.isVisible());
   const box=await alert.boundingBox();assert.ok(box&&box.x>=0&&box.x+box.width<=391&&box.y>=0&&box.y+box.height<=844);
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
   checks.push(name);
   await success();
  }
  await failure('HTTP 503','unavailable',/HTTP 503/);
  await failure('HTTP 401','unauthorized',/HTTP 401/);
  await failure('HTTP 200 con error y snapshot contradictorio','contradiction',/informó un error/);
  await failure('Error lógico dentro de snapshot','nested',/informó un error/);
  await failure('JSON roto','malformed',/inválida/);
  await failure('Estructura inválida','invalid',/inválida/);
  await failure('Contenido no JSON','nonjson',/inválida/);
  await failure('Fallo de red','network',/No se pudo conectar/);
  mode='slow';await refresh.tap();
  await panel.getByRole('status').waitFor();
  assert.match(await panel.getByRole('status').innerText(),/Consultando/);
  assert.equal(await stat.count(),0);
  assert.equal(await refresh.isEnabled(),false);
  checks.push('Consulta pendiente sin datos previos');
  await alert.waitFor();
  assert.match(await alert.innerText(),/agotado/);
  assert.equal(await stat.count(),0);
  // A late HTTP response must not replace the timeout with success.
  await page.waitForTimeout(1500);
  assert.match(await alert.innerText(),/agotado/);
  assert.equal(await stat.count(),0);
  checks.push('Timeout y respuesta tardía sin éxito falso');
  await success();
  checks.push('Recuperación con respuesta válida');
  assert.equal(await page.evaluate(()=>innerWidth),390);
  assert.deepEqual(external,[]);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({status:'PASS',browser:'Chromium headless mobile',viewport:'390x844',checks,passed:checks.length,external_requests:external.length,loopback_gets:requests,production:false,physical_device:false}));
 }
}finally{await browser?.close();await new Promise(r=>server.close(r));}
