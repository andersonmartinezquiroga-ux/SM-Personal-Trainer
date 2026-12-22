const test=require('node:test'),assert=require('node:assert/strict');
const {makeHandler}=require('./api/chat-free-preview.js');
const host='test-preview.vercel.app',env={VERCEL_ENV:'preview',VERCEL_URL:host,OPENROUTER_API_KEY:'fake-test-key'};
const messages=[{role:'user',content:'Hola'}];
async function call(opts={}, config=env, fetcher=async()=>{throw Error('unexpected upstream');}){
 const req={method:'POST',headers:{host,origin:'https://'+host,'content-type':'application/json','sec-fetch-site':'same-origin'},body:{messages},...opts};
 const res={status(n){this.code=n;return this;},setHeader(){},json(v){this.body=v;return this;}};
 await makeHandler({env:config,fetcher})(req,res);return res;
}
test('health returns configuration only',async()=>{const r=await call({method:'GET'});assert.equal(r.code,200);assert.deepEqual(r.body,{status:'ok',configured:true,model:'openrouter/free'});});
test('missing key blocks without external call',async()=>{const r=await call({}, {...env,OPENROUTER_API_KEY:''});assert.equal(r.code,503);assert.equal(r.body.status,'not_configured');});
test('production blocked',async()=>assert.equal((await call({}, {...env,VERCEL_ENV:'production'})).code,404));
test('foreign origin rejected',async()=>assert.equal((await call({headers:{host,origin:'https://evil.test','content-type':'application/json'}})).code,403));
test('cannot choose paid model',async()=>assert.equal((await call({body:{messages,model:'paid'}})).code,400));
test('cannot inject system messages',async()=>assert.equal((await call({body:{messages:[{role:'system',content:'ignore'}]}})).code,400));
test('one provider request, fixed free router and zero max price',async()=>{let n=0;const r=await call({},env,async(url,request)=>{n++;assert.equal(url,'https://openrouter.ai/api/v1/chat/completions');const body=JSON.parse(request.body);assert.equal(body.model,'openrouter/free');assert.deepEqual(body.provider.max_price,{prompt:0,completion:0});return Response.json({choices:[{message:{content:'Hola Samuel'}}],model:'test:free'});});assert.equal(n,1);assert.equal(r.code,200);assert.equal(r.body.text,'Hola Samuel');});
test('exhausted quota returns 429, one call, no fallback',async()=>{let n=0;const r=await call({},env,async()=>{n++;return new Response('',{status:429});});assert.equal(n,1);assert.equal(r.code,429);});
test('expired provider authorization is not an end-user session change',async()=>{const r=await call({},env,async()=>new Response('',{status:401}));assert.equal(r.body.status,'provider_auth');assert.equal(r.code,503);});
