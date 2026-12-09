// Real Chromium integration test, synthetic input only, no private data.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 const report={mode:'desktop_chrome_mobile_viewport',ui:[],inference:null,passed:false};
 let stage='opening';
 try{
  const context=await browser.newContext({viewport:{width:360,height:800},isMobile:true,hasTouch:true});
  const page=await context.newPage();
  const errors=[],external=new Set();
  page.on('pageerror',e=>errors.push(e.message.slice(0,200)));
  page.on('request',r=>{const u=new URL(r.url());if(u.hostname!=='127.0.0.1')external.add(u.hostname)});
  await page.goto('http://127.0.0.1:8091/chat.html',{waitUntil:'networkidle'});
  assert.match(await page.title(),/Conversación local/);
  assert.equal(await page.locator('#send').isDisabled(),true);
  assert.equal(await page.locator('#input').isDisabled(),true);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
  assert.equal(external.size,0);
  report.ui.push('page_and_mobile_layout','no_external_download_before_consent');
  stage='declining';
  page.once('dialog',d=>d.dismiss());
  await page.locator('#load').click();
  await page.waitForTimeout(300);
  assert.equal(external.size,0);
  assert.equal(await page.locator('#send').isDisabled(),true);
  report.ui.push('decline_does_not_download_or_generate');
  console.log('UI checks:',JSON.stringify(report.ui));
  stage='loading_real_model';
  page.once('dialog',d=>d.accept());
  await page.locator('#load').click();
  await page.waitForFunction(()=>/Motor cargado|No se pudo cargar/.test(document.getElementById('status').textContent),null,{timeout:240000});
  const status=await page.locator('#status').textContent();
  if(!status.startsWith('Motor cargado'))throw Error(status);
  report.ui.push('real_model_loaded');
  stage='real_generation';
  const cases=[
    ['literal','Responde exclusivamente con la palabra AZUL.',/^AZUL[.!]?$/i],
    ['arithmetic','¿Cuánto es 17 por 6? Responde solo con el número.',/^102[.!]?$/],
    ['translation','Traduce al inglés: Buenos días. Responde solo la traducción.',/^good morning[.!]?$/i]
  ];
  report.inference=[];
  for(const [id,prompt,expected] of cases){
    await page.locator('#input').fill(prompt);
    await page.locator('#send').click();
    await page.waitForFunction(()=>/Respuesta local recibida|No se recibió/.test(document.getElementById('status').textContent),null,{timeout:120000});
    const answer=await page.locator('#history .assistant p').textContent({timeout:3000});
    report.inference.push({id,observed:!!answer.trim(),answer:answer.slice(0,500),exact:expected.test(answer.trim())});
    await page.locator('#clear').click();
    assert.equal(await page.locator('#history article').count(),0);
  }
  report.ui.push('clear_history');
  report.passed=report.inference.every(r=>r.exact)&&errors.length===0;
  report.pageErrors=errors;report.externalHosts=[...external];
 }catch(e){report.error=String(e.message).slice(0,800);report.stage=stage}
 finally{await browser.close();console.log(JSON.stringify(report,null,2));process.exitCode=report.passed?0:2}
})().catch(e=>{console.error(e.message);process.exitCode=2});
