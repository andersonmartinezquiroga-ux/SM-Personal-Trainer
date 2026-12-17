import {test} from 'node:test';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';
import {validateSnapshot,mountRadarAggregate} from './radar-aggregate-panel.mjs';
const now=Date.parse('2026-02-02T00:00:00Z');
const body=(s={},date='2026-02-01T23:59:00Z')=>{
 const summary={schema:1,source:'Airtable',historical_records:2,opportunities_total:3,opportunity_statuses:[{status:'Identificada',count:3}],scope:'aggregate_only',individual_receipts_verified:false,dispatchAuthorized:false,...s};
 return {state:'complete',snapshot_sha256:createHash('sha256').update(JSON.stringify(summary)).digest('hex'),captured_at:date,summary};
};
const reply=(b,status=200,content='application/json')=>new Response(JSON.stringify(b),{status,headers:{'content-type':content}});
class Node{
 constructor(tag='div'){this.tag=tag;this.textContent='';this.children=[];this.style={};this.hidden=false;this.events={};}
 append(...x){this.children.push(...x)} after(node){this.next=node}
 setAttribute(k,v){this[k]=v} replaceChildren(){this.children=[]}
 addEventListener(e,fn){this.events[e]=fn;}
}
function fixture(request){
 const title=new Node('h2');title.textContent='Radar Mundial';const win=new Node();
 const doc={querySelectorAll:()=>[title],getElementById:()=>title.next,createElement:t=>new Node(t),events:{},addEventListener(e,fn){this.events[e]=fn}};
 const panel=mountRadarAggregate({document:doc,fetch:request,clock:()=>now,window:win});return {...panel,title,win,doc};
}
test('verified aggregate; timestamp and 24h stale flag',async()=>{assert.equal((await validateSnapshot(body(),now)).stale,false);assert.equal((await validateSnapshot(body({},'2026-01-01T00:00:00Z'),now)).stale,true);});
test('reject wrong digest, unauthorized dispatch, extra data, bad sums, duplicate status, future date',async()=>{
 for(const b of [{...body(),snapshot_sha256:'0'.repeat(64)},body({dispatchAuthorized:true}),body({email:'hidden@example.invalid'}),body({opportunities_total:4}),body({opportunity_statuses:[{status:'Identificada',count:1},{status:'Identificada',count:2}]}),body({},'2027-01-01T00:00:00Z')])await assert.rejects(validateSnapshot(b,now));
});
test('no load automatically; two requests coalesce; same-origin GET only; mount only once',async()=>{
 let count=0,resolve;const f=fixture((url,opts)=>{count++;assert.equal(url,'/api/radar-aggregate');assert.equal(opts.method,'GET');assert.equal(opts.credentials,'same-origin');assert.equal(opts.cache,'no-store');assert.equal(opts.redirect,'error');return new Promise(r=>resolve=r)});
 assert.equal(count,0);assert.equal(mountRadarAggregate({document:f.doc,fetch:()=>{throw Error('unexpected')}}),null);
 const first=f.load();const second=f.load();await second;assert.equal(count,1);assert.equal(f.button.disabled,true);
 resolve(reply(body()));await first;assert.equal(f.button.disabled,false);assert.equal(f.data.hidden,false);assert.match(f.data.children[0].textContent,/3/);assert.match(f.status.textContent,/No es una consulta en vivo/);
});
test('401 and 403 clear data; 503 separately reported; no automatic retry',async()=>{
 let next=reply(body()),count=0;const f=fixture(async()=>{count++;return next});
 await f.load();assert.equal(f.data.hidden,false);
 for(const code of [401,403,503]){next=reply({state:'unconfirmed'},code);await f.load();assert.equal(f.data.hidden,true);assert.equal(f.data.children.length,0);assert.match(f.status.textContent,code===503?/sin confirmar/:/sin autorización/);}
 assert.equal(count,4);
});
test('pagehide clears data and rejects late completion after session change',async()=>{
 let resolve;const f=fixture(()=>new Promise(r=>resolve=r));const pending=f.load();f.win.events.pagehide();resolve(reply(body()));await pending;assert.equal(f.data.hidden,true);assert.equal(f.data.children.length,0);assert.equal(f.button.disabled,false);
});
test('mismatch and stale snapshots displayed accurately, HTML denied',async()=>{
 let next=reply(body({},'2026-01-01T00:00:00Z'));const f=fixture(async()=>next);await f.load();assert.match(f.status.textContent,/más de 24 horas/);
 next=reply({...body(),snapshot_sha256:'0'.repeat(64)});await f.load();assert.equal(f.data.hidden,true);assert.match(f.status.textContent,/sin confirmar/);
 next=reply(body(),200,'text/html');await f.load();assert.equal(f.data.hidden,true);
});

test('hiding tab clears aggregate without fetching',async()=>{let count=0;const f=fixture(async()=>{count++;return reply(body())});await f.load();assert.equal(f.data.hidden,false);f.doc.hidden=true;f.doc.events.visibilitychange();assert.equal(f.data.hidden,true);assert.equal(count,1);});
