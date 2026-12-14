import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {planLocalRequest} from './orchestrator.mjs';
const req={authorized:true,mode:'read_only',capability:'text',privateData:'NEVER_SEND_THIS'};
async function withFixture(mode,run){
  const received=[];
  const server=createServer(async (request,response)=>{
    const chunks=[];for await(const chunk of request)chunks.push(chunk);
    const body=JSON.parse(Buffer.concat(chunks));received.push(body);
    if(mode==='redirect'){response.writeHead(302,{location:'/elsewhere'});return response.end();}
    if(mode==='oversize')return response.end('x'.repeat(70000));
    if(mode==='invalid')return response.end('not-json');
    const nonce=body.messages[0].content.split(' ').at(-1);
    response.setHeader('content-type','application/json');
    response.end(JSON.stringify({model:mode==='wrong-model'?'other':body.model,choices:[{message:{role:'assistant',content:mode==='wrong-answer'?'bad':nonce}}]}));
  });
  await new Promise((resolve,reject)=>server.listen(0,'127.0.0.1',resolve).once('error',reject));
  const p={id:'fixture',revision:'fixture-v1',local:true,lab:true,costCop:0,model:'fixture-model',port:server.address().port,capabilities:['text'],modes:['read_only'],maxAgeMs:60000};
  try{await run(p,received);}finally{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));}
}
test('HTTP probe through registry and route selector; no task payload',()=>withFixture('ok',async(p,c)=>{const r=await planLocalRequest(req,[p]);assert.equal(r.status,'planned');assert.equal(r.modelId,p.id);assert.equal(r.executed,false);assert.equal(r.probesPassed,1);assert.match(r.evidence,/^local-http-sha256:[a-f0-9]{64}$/);assert.equal(c.length,1);assert.ok(!JSON.stringify(c).includes(req.privateData));}));
for(const mode of ['wrong-model','wrong-answer','invalid','oversize','redirect'])test('HTTP failure closes route: '+mode,()=>withFixture(mode,async(p,c)=>{const r=await planLocalRequest(req,[p]);assert.equal(r.status,'blocked');assert.equal(r.probesPassed,0);assert.equal(c.length,1);}));
for(const [label,change] of [['unauthorized',{authorized:false}],['write',{mode:'external_write'}],['video',{capability:'video'}]])test('no HTTP: '+label,()=>withFixture('ok',async(p,c)=>{assert.equal((await planLocalRequest({...req,...change},[p])).status,'blocked');assert.equal(c.length,0);}));
for(const [label,change] of [['paid',{costCop:1}],['remote',{local:false}],['production',{lab:false}],['invalid freshness',{maxAgeMs:0}]])test('no HTTP: '+label,()=>withFixture('ok',async(p,c)=>{assert.equal((await planLocalRequest(req,[{...p,...change}])).status,'blocked');assert.equal(c.length,0);}));
test('no HTTP: duplicate ids or endpoint aliases',()=>withFixture('ok',async(p,c)=>{assert.equal((await planLocalRequest(req,[p,p])).reason,'invalid_or_duplicate_policy');assert.equal((await planLocalRequest(req,[p,{...p,id:'alias'}])).reason,'duplicate_endpoint');assert.equal(c.length,0);}));
test('one failed model does not prevent a valid alternative',()=>withFixture('wrong-answer',async(bad)=>withFixture('ok',async(good,c)=>{const r=await planLocalRequest(req,[{...bad,id:'a'}, {...good,id:'b'}]);assert.equal(r.modelId,'b');assert.equal(r.probesAttempted,2);assert.equal(r.probesPassed,1);assert.equal(c.length,1);})));
test('request changes after start cannot change authorized route',()=>withFixture('ok',async(p)=>{const input={...req};const pending=planLocalRequest(input,[p]);input.mode='external_write';input.authorized=false;assert.equal((await pending).status,'planned');}));
test('no approved model produces no route',async()=>assert.equal((await planLocalRequest(req,[])).reason,'no_eligible_policy'));
