import {readFile} from 'node:fs/promises';
const files=new Map([['/cloud/',['index.html','text/html; charset=utf-8']],['/cloud/panel.css',['panel.css','text/css; charset=utf-8']],...['panel.mjs','public_config.mjs','cloud_controls.mjs','brain_readiness.mjs','operations_evidence.mjs','radar_coverage.mjs'].map(x=>['/cloud/'+x,[x,'text/javascript; charset=utf-8']])]);
const headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src https://dfqjwlsgqetyxdrsuviy.supabase.co https://api.github.com; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",'X-Frame-Options':'DENY'};
export async function serveCloudPanel(req,res,path){
 if(!['GET','HEAD'].includes(req.method)){res.writeHead(405,{...headers,Allow:'GET, HEAD'});res.end();return;}
 if(path==='/cloud'){res.writeHead(308,{...headers,Location:'/cloud/'});res.end();return;}
 const item=files.get(path);
 if(!item){res.writeHead(404,headers);res.end();return;}
 try{const b=await readFile(new URL('./cloud/'+item[0],import.meta.url));res.writeHead(200,{...headers,'Content-Type':item[1],'Content-Length':b.length});res.end(req.method==='HEAD'?undefined:b);}
 catch{res.writeHead(503,headers);res.end();}
}
