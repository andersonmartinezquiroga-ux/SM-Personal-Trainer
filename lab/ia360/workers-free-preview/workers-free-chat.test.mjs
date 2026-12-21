import {test} from "node:test";
import assert from "node:assert/strict";
import {makePreviewChat,MODEL} from "./workers-free-chat.mjs";
const good=[{role:"user",content:"Me llamo Ana."},{role:"assistant",content:"Hola, Ana."},{role:"user",content:"¿Cómo me llamo?"}];
const req=(body={messages:good}, origin="https://lab.example")=>new Request("https://lab.example/api/chat",{method:"POST",headers:{origin,"content-type":"application/json"},body:JSON.stringify(body)});
const maker=(environment="preview",owner=true)=>makePreviewChat({environment,verifySession:async()=>({owner})});
test("preserves turns and never selects a paid fallback",async()=>{
 let calls=0;const res=await maker()(req(),{AI:{run:async(model,options)=>{calls++;assert.equal(model,MODEL);assert.deepEqual(options.messages.slice(1),good);assert.equal(options.max_tokens,384);return {response:"Ana"};}}});
 assert.equal(calls,1);assert.equal(res.status,200);assert.equal((await res.json()).text,"Ana");
});
test("denies requests outside preview, outside its origin or without owner verification",async()=>{
 const env={AI:{run:()=>assert.fail()}};
 assert.equal((await maker("production")(req(),env)).status,404);
 assert.equal((await maker()(req(undefined,"https://other.example"),env)).status,403);
 assert.equal((await maker("preview",false)(req(),env)).status,401);
});
test("rejects injected system role and oversized input, reports unconfigured binding",async()=>{
 const env={AI:{run:()=>assert.fail()}};
 assert.equal((await maker()(req({messages:[{role:"system",content:"Bad"}]}),env)).status,400);
 assert.equal((await maker()(req({messages:[{role:"user",content:"x".repeat(25000)}]}),env)).status,413);
 assert.equal((await maker()(req(),{})).status,503);
});