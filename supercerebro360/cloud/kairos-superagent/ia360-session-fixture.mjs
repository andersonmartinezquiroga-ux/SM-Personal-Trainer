// Test only. No real sessions or remote services.
import {createServer} from 'node:http';
import {once} from 'node:events';
import {createIA360Host} from './ia360-session-host.mjs';
import {readFileSync,copyFileSync} from 'node:fs';
import {randomUUID} from 'node:crypto';
const [port,labDir,panel]=process.argv.slice(2);
const js=readFileSync(panel);
copyFileSync(new URL('./task-journal.mjs',import.meta.url),labDir+'/task-journal.mjs');
const cookie='testsession='+randomUUID();
let host;
const server=createServer((req,res)=>{
 if(req.url==='/'){
  res.setHeader('Content-Type','text/html; charset=utf-8');
  return res.end('<meta name="viewport" content="width=device-width"><sjm-radar-panel authenticated-read></sjm-radar-panel><script src="/panel.js"></script>');
 }
 if(req.url==='/panel.js'){res.setHeader('Content-Type','application/javascript');return res.end(js)}
 return host(req,res);
});
server.listen(0,'127.0.0.1');await once(server,'listening');
const origin='http://127.0.0.1:'+server.address().port;
host=createIA360Host({origin,port:Number(port),iaToken:'i'.repeat(32),labDir,kairosKey:Buffer.alloc(32,55),
 resolveSession:(c,s)=>c===cookie?'Bearer test.'+s:null,
 verifyOwnerSession:a=>({authenticated:a.startsWith('Bearer test.'),owner:true,scope:a.slice(12)})});
console.log(JSON.stringify({origin,cookie}));
