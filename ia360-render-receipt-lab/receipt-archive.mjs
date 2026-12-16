// Isolated offline candidate for the completed render_kairos_diagnostic slot.
// No service connection, admission, execution, credential, or schema migration.
// Contract: proof/ia360-render-receipt-20261216, kairos-route.mjs at 64ec90da.
import {createHash} from 'node:crypto';
const hash=v=>createHash('sha256').update(v).digest('hex');
const digest=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const fail=code=>{throw Error(code);};
const own=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join(',')===[...keys].sort().join(',');
const token=(x,prefix)=>typeof x==='string'&&x.startsWith(prefix)&&/^[A-Za-z0-9_]{1,128}$/.test(x);
export function kairosIdentity({team,project,deployment}={}){
 if(!token(team,'team_')||!token(project,'prj_')||!token(deployment,'dpl_'))fail('scope_invalid');
 return 'kairos-'+hash(['v1',team,project,deployment].join(':')).slice(0,48);
}
export function kairosReceipt(id,resultText){return hash(JSON.stringify(['render-kairos-v1',id,resultText]));}
function resultOK(text){
 if(typeof text!=='string'||Buffer.byteLength(text)>4096)return false;
 let r;try{r=JSON.parse(text);}catch{return false;}
 if(!own(r,['sourceIntegrity','original','checks','dispatchAuthorized'])||r.sourceIntegrity!=='passed'||r.dispatchAuthorized!==false||
 !own(r.original,['fingerprint','targetSha256'])||!digest(r.original.fingerprint)||!digest(r.original.targetSha256)||
 !Array.isArray(r.checks)||r.checks.length!==3)return false;
 return r.checks.every((c,i)=>own(c,['name','reachable','status'])&&c.name===['ia360','kairos','pilot'][i]&&
 typeof c.reachable==='boolean'&&(c.reachable?Number.isInteger(c.status)&&c.status>=100&&c.status<=599:c.status===null));
}
function normalize(row,scope,expectedReceipt){
 const id=kairosIdentity(scope);
 if(!digest(expectedReceipt)||row?.slot!==1||row.identity!==id||row.state!=='complete')fail('identity_or_state_denied');
 if((typeof row.expires_at!=='number'&&typeof row.expires_at!=='bigint'&&!(typeof row.expires_at==='string'&&/^[1-9]\d*$/.test(row.expires_at))))fail('expiry_invalid');
 const expiration=Number(row.expires_at);
 if(!Number.isSafeInteger(expiration)||expiration<=0)fail('expiry_invalid');
 if(!resultOK(row.result)||!digest(row.receipt)||row.receipt!==expectedReceipt||kairosReceipt(id,row.result)!==row.receipt)fail('receipt_mismatch');
 return {slot:1,identity:id,expires_at:expiration,state:'complete',result:row.result,receipt:row.receipt};
}
const schema='sjm.render-kairos-receipt-archive.v1';
const archiveDigest=row=>hash(JSON.stringify([schema,row.slot,row.identity,row.expires_at,row.state,row.result,row.receipt]));
// expectedReceipt MUST be an independently trusted original receipt, not taken from the untrusted archive.
export async function copyReceipt({db,scope,expectedReceipt}){
 const id=kairosIdentity(scope);
 const rows=(await db.query('SELECT slot,identity,expires_at,state,result,receipt FROM render_kairos_diagnostic WHERE slot=1 AND identity=$1',[id])).rows;
 if(rows.length!==1)fail('source_missing_or_ambiguous');
 const row=normalize(rows[0],scope,expectedReceipt);
 return {schema,row,archiveSha256:archiveDigest(row)};
}
// expectedArchiveSha256 is separately pinned at verified copy time. A SHA alone is not authentication.
function verified(archive,scope,expectedReceipt,expectedArchiveSha256){
 if(!own(archive,['schema','row','archiveSha256'])||archive.schema!==schema||
 !own(archive.row,['slot','identity','expires_at','state','result','receipt'])||!digest(expectedArchiveSha256))fail('archive_invalid');
 const row=normalize(archive.row,scope,expectedReceipt);
 if(row.expires_at!==archive.row.expires_at||archive.archiveSha256!==expectedArchiveSha256||
 archiveDigest(row)!==expectedArchiveSha256)fail('archive_fingerprint_mismatch');
 return row;
}
// Caller must pass an isolated, stopped target with the existing schema created before admission is enabled.
// A slot occupied by an accepted/running/uncertain/different completed record is NEVER overwritten.
export async function restoreReceipt({db,archive,scope,expectedReceipt,expectedArchiveSha256}){
 const row=verified(archive,scope,expectedReceipt,expectedArchiveSha256);
 const inserted=(await db.query(
  "INSERT INTO render_kairos_diagnostic(slot,identity,expires_at,state,result,receipt) VALUES(1,$1,$2,'complete',$3,$4) ON CONFLICT DO NOTHING RETURNING identity",
  [row.identity,row.expires_at,row.result,row.receipt])).rows;
 const found=(await db.query('SELECT slot,identity,expires_at,state,result,receipt FROM render_kairos_diagnostic WHERE slot=1',[])).rows;
 if(found.length!==1)fail('restore_unconfirmed');
 let restored;try{restored=normalize(found[0],scope,expectedReceipt);}catch{fail('occupied_slot_conflict');}
 if(archiveDigest(restored)!==expectedArchiveSha256)fail('occupied_slot_conflict');
 if(inserted.length>1||inserted.length===1&&inserted[0].identity!==row.identity)fail('restore_unconfirmed');
 return {state:inserted.length===1?'restored':'already_restored',identity:restored.identity,receipt:restored.receipt,archiveSha256:expectedArchiveSha256,executed:false,dispatchAuthorized:false};
}
