// Real Chromium, not Node VM. All application requests must stay on the local fixture server.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const [origin,token]=process.argv.slice(2);
 assert.equal(new URL(origin).hostname,'127.0.0.1');
 const marker='SJM-LAB-ENCRYPTED-BROWSER-1213',calls=[],external=[],errors=[];
 const browser=await chromium.launch({headless:true});
 try{
  const context=await browser.newContext({serviceWorkers:'block'});
  await context.route('**/*',async route=>{
   const req=route.request();
   if(new URL(req.url()).origin!==origin){external.push(req.url());return route.abort();}
   if(req.method()==='POST'){
    const path=new URL(req.url()).pathname;
    assert.ok(['/api/chat','/api/chat-memory'].includes(path));
    assert.equal(req.headers()['authorization'],'Bearer '+token);
    calls.push({path,body:req.postDataJSON()});
   }
   return route.continue();
  });
  const page=await context.newPage();
  page.on('pageerror',e=>errors.push(e.message));
  const el=id=>page.locator('#ia-'+id);
  const clean=async()=>{
   assert.equal(await el('key').inputValue(),'');
   assert.equal(await el('use-memory').isChecked(),false);
   assert.equal(await el('retain').isChecked(),false);
  };
  const submit=async(question,{use=false,retain=false}={})=>{
   await el('key').fill(token);
   await el('question').fill(question);
   if(use)await el('use-memory').check();
   if(retain)await el('retain').check();
   const requestCount=calls.length;
   const response=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().startsWith(origin+'/api/chat'));
   await el('send').click();
   assert.equal((await response).status(),200);
   await page.waitForFunction(()=>document.getElementById('ia-status').textContent.startsWith('Respondió '));
   await clean();
   assert.equal(calls.length,requestCount+1);
   const observed=JSON.parse(await el('answer').textContent()).observed;
   assert.ok(Array.isArray(observed));
   assert.equal(observed.at(-1).content,question);
   return observed;
  };
  await page.goto(origin+'/ia360/');
  assert.match(await page.locator('body').innerText(),/SQLCipher/);
  await clean();
  assert.equal(calls.length,0);
  await el('new-thread').click();
  const thread=await el('conversation').inputValue();
  assert.match(thread,/^[a-f0-9]{32}$/);
  await submit('Guarda marcador '+marker,{retain:true});
  assert.deepEqual(calls[0],{path:'/api/chat-memory',body:{question:'Guarda marcador '+marker,conversation:thread,use_memory:false,retain:true}});
  // Unsubmitted consent and key must not survive reload or initiate a request.
  await el('key').fill(token);
  await el('use-memory').check();
  await el('retain').check();
  await page.reload({waitUntil:'load'});
  await clean();
  assert.equal(calls.length,1);
  await el('conversation').fill(thread); // explicit re-entry; no automatic ID persistence claimed
  const stateless=await submit('Consulta sin nuevo consentimiento');
  assert.equal(stateless.length,1);
  assert.ok(!JSON.stringify(stateless).includes(marker));
  assert.deepEqual(calls[1],{path:'/api/chat',body:{question:'Consulta sin nuevo consentimiento'}});
  const resumed=await submit('Recupera el marcador anterior',{use:true});
  assert.ok(resumed.slice(0,-1).some(m=>m.role==='user'&&m.content==='Guarda marcador '+marker));
  assert.deepEqual(calls[2],{path:'/api/chat-memory',body:{question:'Recupera el marcador anterior',conversation:thread,use_memory:true,retain:false}});
  await page.reload({waitUntil:'load'});
  await clean();
  assert.equal(calls.length,3);
  const state=await context.storageState();
  assert.ok(!JSON.stringify(state).includes(token));
  const stores=await page.evaluate(async()=>{
   const names=typeof indexedDB.databases==='function'?await indexedDB.databases():[];
   return {local:Object.keys(localStorage),session:Object.keys(sessionStorage),indexedDB:names.length,caches:(await caches.keys()).length};
  });
  assert.deepEqual(stores,{local:[],session:[],indexedDB:0,caches:0});
  assert.deepEqual(state.cookies,[]);
  assert.deepEqual(external,[]);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({status:'PASS',browser:'Chromium headless',thread,marker,requests:calls.map(x=>x.path),reloads:2,consent_reset:true,key_cleared:true,storage_empty:true,external_requests:0,stateless_context_absent:true,resumed_context_present:true}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
