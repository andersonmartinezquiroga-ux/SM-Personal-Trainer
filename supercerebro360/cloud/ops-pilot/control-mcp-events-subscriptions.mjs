// Server-only storage for verified MCP Events subscriptions. Provision the
// table using existing private database tooling, never from a request handler.
import {createCipheriv,createDecipheriv,createHash,randomBytes} from 'node:crypto';
import {subscriptionIdentity} from './control-mcp-event-notice.mjs';

export const subscriptionTableDDL = `
  CREATE TABLE IF NOT EXISTS private_ops40_mcp_subscriptions (
    id text PRIMARY KEY CHECK (id ~ '^sub_[0-9a-f]{64}$'),
    owner_digest text NOT NULL CHECK (owner_digest ~ '^[0-9a-f]{64}$'),
    expires_ms bigint NOT NULL CHECK (expires_ms > 0),
    encrypted bytea NOT NULL CHECK (octet_length(encrypted) BETWEEN 29 AND 8192)
  );
`;
const idPattern = /^sub_[0-9a-f]{64}$/;
const secretPattern = /^whsec_[A-Za-z0-9+/]+={0,2}$/;
const project = 'ops40';
const maxTTL = 15*60*1000;
function identity(principal,id) {
  if(typeof principal!=='string'||!principal||principal.length>256||!idPattern.test(id??'')) throw Error('invalid subscription identity');
  return createHash('sha256').update(JSON.stringify([project,principal])).digest('hex');
}
function aad(id,owner,expires){ return Buffer.from(JSON.stringify([1,project,id,owner,expires])); }
function validSecret(value){
  if(typeof value!=='string'||value.length>96||!secretPattern.test(value))return false;
  const raw=value.slice(6),key=Buffer.from(raw,'base64');
  return key.length>=24&&key.length<=64&&key.toString('base64')===raw;
}
export function createPrivateSubscriptionStore({db,encryptionKey}) {
  if(typeof db?.query!=='function'||!Buffer.isBuffer(encryptionKey)||encryptionKey.length!==32)
    throw Error('private database and configured 256-bit key required');
  const key=Buffer.from(encryptionKey);
  return Object.freeze({
    async saveVerifiedSubscription(s){
      const owner=identity(s?.principal,s?.id),expires=s.expiresAtMs,now=Date.now();
      if(s.project!==project||s.verified!==true||s.revoked!==false||
        !Number.isSafeInteger(expires)||expires<=now||expires>now+maxTTL||
        typeof s.url!=='string'||s.url.length>2048||!validSecret(s.secret)||
        subscriptionIdentity(s.principal,s.url)!==s.id)throw Error('invalid verified subscription');
      const nonce=randomBytes(12),cipher=createCipheriv('aes-256-gcm',key,nonce);
      cipher.setAAD(aad(s.id,owner,expires));
      const data=Buffer.concat([cipher.update(JSON.stringify([s.url,s.secret]),'utf8'),cipher.final()]);
      const sealed=Buffer.concat([nonce,cipher.getAuthTag(),data]);
      const result=await db.query(`INSERT INTO private_ops40_mcp_subscriptions(id,owner_digest,expires_ms,encrypted)
        VALUES ($1,$2,$3,$4) ON CONFLICT(id) DO UPDATE SET expires_ms=excluded.expires_ms, encrypted=excluded.encrypted
        WHERE private_ops40_mcp_subscriptions.owner_digest=excluded.owner_digest RETURNING id`,[s.id,owner,expires,sealed]);
      if(result.rows?.length!==1)throw Error('subscription not saved');
    },
    async readVerifiedSubscription({principal,id}){
      const owner=identity(principal,id);
      const found=await db.query(`SELECT expires_ms,encrypted FROM private_ops40_mcp_subscriptions
        WHERE id=$1 AND owner_digest=$2 AND expires_ms>$3`,[id,owner,Date.now()]);
      if(found.rows?.length!==1)return null;
      const row=found.rows[0],expires=Number(row.expires_ms);
      if(!Number.isSafeInteger(expires)||expires<=Date.now()||expires>Date.now()+maxTTL)return null;
      try{
        const sealed=Buffer.from(row.encrypted);
        if(sealed.length<29||sealed.length>8192)return null;
        const decipher=createDecipheriv('aes-256-gcm',key,sealed.subarray(0,12));
        decipher.setAAD(aad(id,owner,expires));
        decipher.setAuthTag(sealed.subarray(12,28));
        const [url,secret]=JSON.parse(Buffer.concat([decipher.update(sealed.subarray(28)),decipher.final()]).toString('utf8'));
        if(!validSecret(secret)||subscriptionIdentity(principal,url)!==id)return null;
        return Object.freeze({id,principal,url,secret,project,verified:true,revoked:false,expiresAtMs:expires});
      }catch{return null;}
    },
    async revokeSubscription({principal,id}){
      const owner=identity(principal,id);
      await db.query('DELETE FROM private_ops40_mcp_subscriptions WHERE id=$1 AND owner_digest=$2',[id,owner]);
    }
  });
}
