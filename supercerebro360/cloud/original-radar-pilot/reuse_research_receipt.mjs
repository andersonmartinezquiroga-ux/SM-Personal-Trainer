// Companion panel proof only: does not send, schedule, or mark opportunity eligibility.
import {createHash} from 'node:crypto';
const URL='https://www.minciencias.gov.co/convocatorias/todas';
export function projectResearchReceipt(rows,{destination,now=Date.now()}={}){
 if(destination!==17||!Array.isArray(rows)||rows.length!==1)
   throw Error('No matching authorized research lane');
 const r=rows[0], when=Date.parse(r?.finished_at);
 const id=x=>Number.isSafeInteger(x)&&x>0;
 if(r?.source_id!=='lat19-minciencias-co'||r.source_matches!==1||!id(r.order_id)||!id(r.request_id)||
    r.source_url!==URL||r.official_url!==URL||r.resolved_url!==URL||r.http_status!==200||
    !/^[a-f0-9]{64}$/.test(r.source_sha256??'')||
    !Number.isFinite(when)||when>now||now-when>24*60*60*1000||
    r.eligibility_verified!==false||r.submission_confirmed!==false)
     throw Error('Source receipt does not match the bounded contract');
 const payload={destination,source:'minciencias',url:URL,http:200,
   fetchedAt:new Date(when).toISOString(),origin:'radar19',sourceReceipt:r.source_sha256,
   scope:'reuse_public_source_receipt_only',opportunity_verified:false,application_sent:false,network_requests:0};
 return {...payload,key:createHash('sha256').update(JSON.stringify([destination,r.order_id,r.request_id,r.source_id])).digest('hex')};
}
export function rememberResearchReceipt(db, receipt) {
 db.exec('CREATE TABLE IF NOT EXISTS research_receipts (key TEXT PRIMARY KEY, receipt TEXT NOT NULL)');
 db.prepare('INSERT OR IGNORE INTO research_receipts(key,receipt) VALUES(?,?)').run(receipt.key,JSON.stringify(receipt));
 const r=db.prepare('SELECT receipt FROM research_receipts WHERE key=?').get(receipt.key)?.receipt;
 if(r!==JSON.stringify(receipt))throw Error('Receipt identity reused with different proof');
 return JSON.parse(r);
}
