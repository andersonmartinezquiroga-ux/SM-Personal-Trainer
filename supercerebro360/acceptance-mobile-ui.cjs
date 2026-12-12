// Mobile visual + consent-gated voice acceptance. Synthetic browser data only; no model download.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');

(async()=>{
  const browser=await chromium.launch({headless:true});
  const context=await browser.newContext({
    viewport:{width:390,height:844},isMobile:true,hasTouch:true,deviceScaleFactor:1
  });
  await context.addInitScript(()=>{
    window.__voiceCalls={micStarts:0,micAborts:0,speech:[],cancels:0,installPrompts:0};
    class MockRecognition{
      start(){window.__voiceCalls.micStarts++;window.__lastRecognition=this}
      abort(){window.__voiceCalls.micAborts++}
    }
    Object.defineProperty(window,'SpeechRecognition',{configurable:true,value:MockRecognition});
    Object.defineProperty(window,'SpeechSynthesisUtterance',{configurable:true,value:class{constructor(text){this.text=text}}});
    const synth={
      getVoices:()=>[{lang:'es-CO',localService:true}],
      cancel(){window.__voiceCalls.cancels++},
      speak(utterance){window.__voiceCalls.speech.push(utterance.text);utterance.onend?.()}
    };
    try{Object.defineProperty(window,'speechSynthesis',{configurable:true,value:synth})}catch{}
  });
  const page=await context.newPage();
  const report={viewport:'390x844 mobile',visual:[],voice:[],files:[],installation:[],externalHosts:[],pageErrors:[],passed:false};
  let dialogDecision='dismiss';
  page.on('dialog',async dialog=>{
    if(dialogDecision==='accept')await dialog.accept();else await dialog.dismiss();
  });
  page.on('request',request=>{
    const url=new URL(request.url());
    if(url.hostname!=='127.0.0.1'&&url.hostname!=='localhost')report.externalHosts.push(url.hostname);
  });
  page.on('pageerror',error=>report.pageErrors.push(String(error.message).slice(0,200)));
  try{
    await fs.mkdir('artifacts',{recursive:true});
    await page.goto('http://127.0.0.1:8091/supercerebro360/chat.html',{waitUntil:'networkidle'});
    assert.match(await page.title(),/SJM 360/);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
    assert.equal(await page.locator('#send').isDisabled(),true);
    assert.equal(await page.locator('#input').isDisabled(),true);
    assert.equal(await page.locator('#history').getAttribute('role'),'log');
    assert.equal(await page.locator('label[for="input"]').count(),1);
    assert.deepEqual(await page.evaluate(()=>window.__voiceCalls),{micStarts:0,micAborts:0,speech:[],cancels:0,installPrompts:0});
    const targets=await page.locator('button:visible').evaluateAll(buttons=>buttons.map(button=>({
      id:button.id,height:Math.round(button.getBoundingClientRect().height)
    })));
    assert.ok(targets.every(item=>item.height>=48),JSON.stringify(targets));
    report.visual.push('mobile viewport has no horizontal overflow','all visible buttons are at least 48px high','conversation is an announced log','input has a programmatic label');
    await page.screenshot({path:'artifacts/supercerebro-mobile-chat.png',fullPage:true});
    const manifest=await page.evaluate(async()=>fetch('./manifest.webmanifest').then(r=>r.json()));
    assert.equal(manifest.start_url,'./chat.html');
    assert.equal(manifest.scope,'./');
    report.installation.push('relative manifest paths match /supercerebro360/');
    await page.evaluate(()=>navigator.serviceWorker.ready.then(()=>true));
    await page.waitForFunction(()=>!!navigator.serviceWorker.controller,{timeout:10000});
    report.installation.push('static-shell service worker installed in test origin');
    await context.setOffline(true);
    await page.reload({waitUntil:'domcontentloaded'});
    assert.match(await page.title(),/SJM 360/);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
    await context.setOffline(false);
    report.installation.push('cached mobile chat shell reloads without network');

    // The user must explicitly select and confirm a local text file. It is never uploaded.
    dialogDecision='accept';
    await page.locator('#attachment-file').setInputFiles({
      name:'muestra.txt',mimeType:'text/plain',buffer:Buffer.from('Texto sintético para probar adjuntos locales.')
    });
    await page.waitForFunction(()=>document.getElementById('file-status').textContent.includes('Archivo preparado localmente'));
    assert.equal(report.externalHosts.length,0);
    report.files.push('synthetic TXT accepted after confirmation','file content remains in local draft; no upload or auto-send');
    await page.locator('#remove-file').click();
    assert.match(await page.locator('#file-status').textContent(),/Ningún archivo seleccionado/);

    // Voice tests use deterministic Web Speech API doubles; no real microphone is opened.
    await page.locator('#input').evaluate(element=>{element.disabled=false});
    dialogDecision='dismiss';
    await page.locator('#dictate').click();
    assert.equal(await page.evaluate(()=>window.__voiceCalls.micStarts),0);
    report.voice.push('dictation decline starts no recognition');
    dialogDecision='accept';
    await page.locator('#dictate').click();
    assert.equal(await page.evaluate(()=>window.__voiceCalls.micStarts),1);
    await page.evaluate(()=>{
      const result=Object.assign([{transcript:'dictado sintético aprobado'}],{isFinal:true});
      window.__lastRecognition.onresult({resultIndex:0,results:[result]});
    });
    assert.equal(await page.locator('#input').inputValue(),'dictado sintético aprobado');
    await page.locator('#stopdictate').click();
    assert.equal(await page.evaluate(()=>window.__voiceCalls.micAborts),1);
    report.voice.push('dictation starts only after consent','recognized text is inserted for review, not sent','stop control aborts recognition');

    await page.evaluate(()=>{
      const article=document.createElement('article');article.className='assistant';
      const label=document.createElement('strong');label.textContent='Qwen experimental';
      const p=document.createElement('p');p.textContent='Respuesta de voz sintética.';
      article.append(label,p);document.getElementById('history').append(article);
    });
    dialogDecision='dismiss';
    await page.locator('#speak').click();
    assert.equal(await page.evaluate(()=>window.__voiceCalls.speech.length),0);
    dialogDecision='accept';
    await page.locator('#speak').click();
    assert.deepEqual(await page.evaluate(()=>window.__voiceCalls.speech),['Respuesta de voz sintética.']);
    await page.locator('#quiet').click();
    assert.ok(await page.evaluate(()=>window.__voiceCalls.cancels)>=2);
    report.voice.push('read-aloud decline produces no speech','local Spanish voice plays only after consent','stop-reading cancels playback');

    // Installation prompt is surfaced only by the browser and requires a button click.
    await page.evaluate(()=>{
      const event=new Event('beforeinstallprompt',{cancelable:true});
      event.prompt=async()=>{window.__voiceCalls.installPrompts++};
      event.userChoice=Promise.resolve({outcome:'accepted'});
      window.dispatchEvent(event);
    });
    assert.equal(await page.locator('#install-app').isVisible(),true);
    assert.equal(await page.evaluate(()=>window.__voiceCalls.installPrompts),0);
    await page.locator('#install-app').click();
    assert.equal(await page.evaluate(()=>window.__voiceCalls.installPrompts),1);
    report.installation.push('install prompt runs only after explicit user click');

    const device=await context.newPage();
    await device.goto('http://127.0.0.1:8091/supercerebro360/device-check.html',{waitUntil:'networkidle'});
    assert.match(await device.locator('#status').textContent(),/Ninguna prueba/);
    assert.equal(await device.locator('#mic').isVisible(),true);
    await device.screenshot({path:'artifacts/supercerebro-device-check.png',fullPage:true});
    report.visual.push('device-check page opens without requesting microphone or playing audio');
    report.externalHosts=[...new Set(report.externalHosts)];
    assert.equal(report.externalHosts.length,0);
    assert.deepEqual(report.pageErrors,[]);
    report.passed=true;
  }catch(error){
    report.error=String(error?.stack||error).slice(0,1800);
    process.exitCode=2;
  }finally{
    await fs.mkdir('artifacts',{recursive:true});
    await fs.writeFile('artifacts/supercerebro-mobile-report.json',JSON.stringify(report,null,2));
    console.log(JSON.stringify(report,null,2));
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=2});
