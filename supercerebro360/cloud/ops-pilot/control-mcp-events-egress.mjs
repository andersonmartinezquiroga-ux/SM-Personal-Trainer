// Node.js private host adapter. No default destination or wildcard allowlist.
// DNS answers are validated and the socket connects to the selected IP;
// TLS still validates the original callback hostname.
import {lookup} from 'node:dns/promises';
import {request} from 'node:https';
import {isIP} from 'node:net';

const headerNames=new Set(['content-type','webhook-id','webhook-timestamp','webhook-signature','x-mcp-subscription-id']);
const hostname=/^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*$/;
function publicIPv4(ip){
 if(isIP(ip)!==4)return false;
 const [a,b,c]=ip.split('.').map(Number);
 if(a===0||a===10||a===127||a>=224)return false;
 if(a===100&&b>=64&&b<=127)return false;
 if(a===169&&b===254||a===172&&b>=16&&b<=31||a===192&&b===168)return false;
 if(a===192&&(b===0&&c===0||b===0&&c===2||b===88&&c===99))return false;
 if(a===198&&(b===18||b===19||b===51&&c===100))return false;
 if(a===203&&b===0&&c===113)return false;
 return true;
}

export function createVerifiedEventTransport({approvedHosts}){
 if(!Array.isArray(approvedHosts)||approvedHosts.length<1||approvedHosts.length>8||
  approvedHosts.some(s=>typeof s!=='string'||!hostname.test(s)||s.endsWith('.local')||s.endsWith('.localhost')||s.endsWith('.test')||s.endsWith('.internal')))
  throw Error('exact approved callback hosts required');
 const allowed=new Set(approvedHosts);
 return async (raw,opts)=>{
  if(typeof raw!=='string'||raw.length>2048)throw Error('invalid callback');
  const u=new URL(raw);
  if(u.protocol!=='https:'||u.username||u.password||u.hash||u.port||!allowed.has(u.hostname))throw Error('callback not approved');
  if(opts?.method!=='POST'||typeof opts.body!=='string'||Buffer.byteLength(opts.body)>262144)throw Error('invalid event');
  const headers=Object.create(null);
  for(const [k,v] of Object.entries(opts.headers??{})){
   const lower=k.toLowerCase();
   if(!headerNames.has(lower)||Object.hasOwn(headers,lower)||typeof v!=='string'||v.length>4096)throw Error('invalid headers');
   headers[lower]=v;
  }
  if([...headerNames].some(k=>!headers[k])||headers['content-type']!=='application/json')throw Error('invalid headers');
  headers['content-length']=Buffer.byteLength(opts.body);
  const signal=opts.signal?AbortSignal.any([opts.signal,AbortSignal.timeout(5000)]):AbortSignal.timeout(5000);
  const addresses=await new Promise((resolve,reject)=>{
   const abort=()=>reject(Error('callback deadline'));
   if(signal.aborted){abort();return;}
   signal.addEventListener('abort',abort,{once:true});
   lookup(u.hostname,{all:true,verbatim:true}).then(resolve,reject).finally(()=>signal.removeEventListener('abort',abort));
  });
  if(signal.aborted||!addresses.length||addresses.some(x=>x.family===4&&!publicIPv4(x.address)))throw Error('invalid callback addresses');
  const pinned=addresses.find(x=>x.family===4&&publicIPv4(x.address));
  if(!pinned)throw Error('no verified public IPv4 callback');
  return new Promise((resolve,reject)=>{
   const req=request({protocol:'https:',hostname:pinned.address,servername:u.hostname,
    port:443,path:u.pathname+u.search,method:'POST',agent:false,rejectUnauthorized:true,signal,
    headers:{...headers,host:u.hostname}},res=>{
     const code=res.statusCode;
     if(!code||code>=300&&code<400){res.destroy();reject(Error('callback redirect not allowed'));return;}
     let size=0;const chunks=[];
     res.on('data',b=>{size+=b.length;if(size>32768){res.destroy();reject(Error('callback response too large'));}else chunks.push(b);});
     res.on('error',reject);
     res.on('end',()=>{
      if(signal.aborted){reject(Error('callback deadline'));return;}
      resolve({status:code,ok:code>=200&&code<300,json:async()=>JSON.parse(Buffer.concat(chunks).toString('utf8'))});
     });
   });
   req.on('error',reject);req.end(opts.body);
  });
 };
}
