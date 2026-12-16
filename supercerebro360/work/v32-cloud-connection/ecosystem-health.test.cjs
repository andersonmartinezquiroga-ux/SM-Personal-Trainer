'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {build}=require('./ecosystem-health.js');
const call=()=>({ok:true,headers:{get:()=> 'application/json'},json:async()=>({ok:true,state:'standby',status:'ready',deviceKeysStored:true,secret:'do-not-show'})});
test('fixed read-only probes, no false cloud completion or private fields',async()=>{
 const hits=[];
 const data=await build(async(url,opt)=>{hits.push([url,opt.method,opt.redirect]);return call()},()=>1797459000000);
 assert.equal(data.integrated,false);
 assert.equal(data.checks.find(c=>c.id==='kairos').state,'responding');
 assert.equal(data.checks.find(c=>c.id==='brain').state,'not_verified');
 assert.equal(hits.length,3);assert.ok(hits.every(x=>x[1]==='GET'&&x[2]==='error'));
 assert.ok(!JSON.stringify(data).includes('do-not-show'));
 assert.ok(!JSON.stringify(data).includes('deviceKeysStored'));
});
test('failures only affect their own service',async()=>{
 const data=await build(async url=>{if(url.includes('kairos'))throw Error('private');return call()});
 assert.equal(data.checks.find(c=>c.id==='kairos').state,'unavailable');
 assert.equal(data.checks.find(c=>c.id==='pilot').state,'responding');
 assert.ok(!JSON.stringify(data).includes('Error: private'));
});
