import {test} from "node:test";
import assert from "node:assert/strict";
import {once} from "node:events";
import {createServer} from "node:http";
import {makePreviewChat} from "./workers-free-chat.mjs";
import {cloudChatTransport} from "./cloud-chat-transport.mjs";
test("browser transport connects two turns through private HTTP over the chat contract",async(t)=>{
 const call=[];const handler=makePreviewChat({environment:"preview",verifySession:async req=>({owner:req.headers.get("cookie")==="fixture=owner"})});
 const s=createServer(async(req,res)=>{
  if(req.url!=="/api/chat-free-preview"){res.writeHead(404).end();return;}
  const body=[];for await(const chunk of req)body.push(chunk);
  const out=await handler(new Request("http://127.0.0.1:"+s.address().port+req.url,{method:req.method,headers:req.headers,body:Buffer.concat(body)}),
   {AI:{run:async(_m,opt)=>{call.push(opt.messages);return {response:call.length===1?"Hola, Ana.":"Te llamas Ana."};}}});
  res.writeHead(out.status,Object.fromEntries(out.headers));res.end(await out.text());
 });
 s.listen(0,"127.0.0.1");await once(s,"listening");t.after(()=>s.close());
 const origin="http://127.0.0.1:"+s.address().port;
 const ask=cloudChatTransport({fetcher:(path,opts)=>fetch(origin+path,{...opts,headers:{...opts.headers,origin,cookie:"fixture=owner"}})});
 const first=await ask([],"Me llamo Ana");assert.equal(first.state,"complete");
 const second=await ask(first.messages,"¿Cómo me llamo?");assert.equal(second.messages.at(-1).content,"Te llamas Ana.");
 assert.equal(call.length,2);assert.equal(call[1][1].content,"Me llamo Ana");
 assert.equal(second.draft,"");
});
test("does not discard drafts or retry on denied access and unavailable provider",async()=>{
 for(const [status,state] of [[401,"sign_in_required"],[403,"sign_in_required"],[503,"motor_unavailable"],[413,"too_long"]]){
  let tries=0;const ask=cloudChatTransport({fetcher:async()=>{tries++;return new Response(null,{status});}});
  assert.deepEqual(await ask([],"Mi borrador"),{state,draft:"Mi borrador"});assert.equal(tries,1);
 }
});
test("bounds transmitted context without deleting earlier history",async()=>{
 const prior=Array.from({length:12},(_,i)=>({role:i%2?"assistant":"user",content:"turno "+i}));
 const ask=cloudChatTransport({fetcher:async(_path,opts)=>{assert.equal(JSON.parse(opts.body).messages.length,9);return Response.json({status:"ok",text:"Listo"});}});
 const r=await ask(prior,"Siguiente");assert.equal(r.messages.length,14);assert.deepEqual(r.messages.slice(0,12),prior);
});