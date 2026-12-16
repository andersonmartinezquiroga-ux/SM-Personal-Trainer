// A NEW synthetic completed fixture. Never runs the actual Kairós diagnostic or calls Render.
// Real local durable SQLite, using the same PostgreSQL-compatible table/query contract.
// No packages, network, credentials, or production data.
import {DatabaseSync} from 'node:sqlite';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,rm,writeFile,readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {createHash} from 'node:crypto';
import {copyReceipt,restoreReceipt,kairosIdentity,kairosReceipt} from './receipt-archive.mjs';
const schema=`CREATE TABLE IF NOT EXISTS render_kairos_diagnostic (
 slot SMALLINT PRIMARY KEY CHECK(slot=1), identity TEXT NOT NULL UNIQUE, expires_at BIGINT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('accepted','running','complete','uncertain')),
 result TEXT, receipt TEXT, CHECK((state='complete')=(result IS NOT NULL AND receipt IS NOT NULL))
 )`;
const hash=v=>createHash('sha256').update(v).digest('hex');
const scope={team:'team_synthetic',project:'prj_synthetic',deployment:'dpl_backup_fixture'};
const id=kairosIdentity(scope);
const result=JSON.stringify({sourceIntegrity:'passed',original:{fingerprint:hash('synthetic-original'),targetSha256:hash('synthetic-target')},checks:[{name:'ia360',reachable:false,status:null},{name:'kairos',reachable:true,status:401},{name:'pilot',reachable:true,status:200}],dispatchAuthorized:false});
const receipt=hash(JSON.stringify(['render-kairos-v1',id,result])); // Existing route formula, independently recomputed.
const expires=1; // Already expired: restore must preserve, never extend this acceptance deadline.
function connect(path){
 const db=new DatabaseSync(path);db.exec(schema);
 return {db,query:async(sql,args=[])=>({rows:db.prepare(sql).all(...(args.length?[Object.fromEntries(args.map((v,i)=>['$'+(i+1),v]))]:[]))}),close:()=>db.close()};
}
test('one completed receipt: actual file backup, destroy source, restore, reopen, dedupe, reject conflicting proof',async()=>{
 const folder=await mkdtemp(join(tmpdir(),'sjm-receipt-continuity-'));
 let source,target,other;
 try{
   source=connect(join(folder,'source.db'));
   assert.equal(kairosReceipt(id,result),receipt);
   source.db.prepare("INSERT INTO render_kairos_diagnostic VALUES(1,?,?,'complete',?,?)").run(id,expires,result,receipt);
   const archive=await copyReceipt({db:source,scope,expectedReceipt:receipt});
   const pin=archive.archiveSha256;
   await writeFile(join(folder,'archive.json'),JSON.stringify(archive)+'\n',{mode:0o600,flag:'wx'});
   await source.close();source=null;
   await rm(join(folder,'source.db')); // simulated expiration: original database actually gone
   const saved=JSON.parse(await readFile(join(folder,'archive.json'),'utf8'));
   target=connect(join(folder,'restore.db'));
   const opts={db:target,archive:saved,scope,expectedReceipt:receipt,expectedArchiveSha256:pin};
   // Repeated restoration of the same SQL INSERT must occupy one slot.
   const one=await restoreReceipt(opts),two=await restoreReceipt(opts);
   assert.equal(one.state,'restored');assert.equal(two.state,'already_restored');
   assert.equal(one.receipt,receipt);assert.equal(two.identity,id);assert.equal(one.executed,false);
   assert.deepEqual(target.db.prepare('SELECT * FROM render_kairos_diagnostic').all().map(x=>({...x})),[archive.row]);
   target.close();target=null;
   target=connect(join(folder,'restore.db'));opts.db=target;
   assert.equal((await restoreReceipt(opts)).state,'already_restored');
   assert.equal((await copyReceipt({db:target,scope,expectedReceipt:receipt})).archiveSha256,pin);
   // Tampered expiry, result, alien scope, and a forged archive pin must not modify target.
   const edit=structuredClone(saved);edit.row.expires_at=2;
   await assert.rejects(restoreReceipt({...opts,archive:edit}),/archive_fingerprint_mismatch/);
   const tamper=structuredClone(saved);tamper.row.result+=' ';
   await assert.rejects(restoreReceipt({...opts,archive:tamper}),/receipt_mismatch/);
   await assert.rejects(restoreReceipt({...opts,scope:{...scope,deployment:'dpl_other'}}),/identity_or_state_denied/);
   await assert.rejects(restoreReceipt({...opts,expectedArchiveSha256:'0'.repeat(64)}),/archive_fingerprint_mismatch/);
   await assert.rejects(restoreReceipt({...opts,expectedReceipt:'0'.repeat(64)}),/receipt_mismatch/);
   // A differently occupied slot must not be replaced (including unfinished authorization).
   other=connect(join(folder,'occupied.db'));
   other.db.prepare("INSERT INTO render_kairos_diagnostic VALUES(1,?,?,'running',NULL,NULL)").run('other',1);
   await assert.rejects(restoreReceipt({...opts,db:other}),/occupied_slot_conflict/);
   assert.equal(other.db.prepare('SELECT state FROM render_kairos_diagnostic').get().state,'running');
   const row=target.db.prepare('SELECT * FROM render_kairos_diagnostic').get();
   assert.equal(row.expires_at,expires);assert.equal(row.receipt,receipt);
   assert.equal(target.db.prepare('SELECT count(*) AS n FROM render_kairos_diagnostic').get().n,1);
   console.log(JSON.stringify({identity:id,receipt,archiveSha256:pin,sourceDeleted:true,reopened:true,restoredRows:1,expiredDeadlinePreserved:row.expires_at,diagnosticsExecuted:0}));
   // Optional explicitly synthetic fixture for handoff; never an actual pilot receipt.
   if(process.env.SJM_SYNTHETIC_ARCHIVE_OUT)await writeFile(process.env.SJM_SYNTHETIC_ARCHIVE_OUT,JSON.stringify(archive,null,2)+'\n',{flag:'wx',mode:0o600});
 }finally{source?.close();target?.close();other?.close();await rm(folder,{recursive:true,force:true});}
});
