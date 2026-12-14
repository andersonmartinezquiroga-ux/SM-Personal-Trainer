import assert from 'node:assert/strict';
import fs from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {projectResearchReceipt,rememberResearchReceipt} from './reuse_research_receipt.mjs';
const supplied=process.argv[2];
const path='https://www.minciencias.gov.co/convocatorias/todas';
const rows=supplied?JSON.parse(fs.readFileSync(supplied,'utf8')):[{
 order_id:1,request_id:2,finished_at:'2026-12-13T23:00:00Z',source_id:'lat19-minciencias-co',
 source_url:path,official_url:path,resolved_url:path,http_status:200,source_sha256:'a'.repeat(64),
 eligibility_verified:false,submission_confirmed:false,source_matches:1
}];
const opts={destination:17,now:supplied?Date.now():Date.parse('2026-12-14T04:00:00Z')};
const receipt=projectResearchReceipt(rows,opts);
assert.equal(receipt.network_requests,0);
assert.equal(receipt.application_sent,false);
assert.equal(receipt.opportunity_verified,false);
const db=new DatabaseSync(':memory:');
assert.deepEqual(rememberResearchReceipt(db,receipt),rememberResearchReceipt(db,receipt));
assert.equal(db.prepare('select count(*) as n from research_receipts').get().n,1);
assert.throws(()=>rememberResearchReceipt(db,{...receipt,sourceReceipt:'b'.repeat(64)}),/different proof/);
assert.throws(()=>projectResearchReceipt([...rows,...rows],opts));
assert.throws(()=>projectResearchReceipt(rows,{...opts,destination:16}));
assert.throws(()=>projectResearchReceipt(rows,{...opts,now:opts.now+25*3600000}));
assert.throws(()=>projectResearchReceipt([{...rows[0],resolved_url:'https://minciencias.gov.co.example.invalid'}],opts));
assert.throws(()=>projectResearchReceipt([{...rows[0],submission_confirmed:true}],opts));
db.close();
console.log(JSON.stringify({scope:receipt.scope,destination:receipt.destination,fetchedAt:receipt.fetchedAt,http:receipt.http,actualStoredSource:!!supplied,duplicate:false,networkRequests:0,applicationSent:false}));
