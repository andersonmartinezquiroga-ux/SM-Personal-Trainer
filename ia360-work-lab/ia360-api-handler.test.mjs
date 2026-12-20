import assert from "node:assert/strict";
import {test} from "node:test";
import {Readable} from "node:stream";
import {createIA360ApiHandler} from "./ia360-api-handler.mjs";
function request(method,url,body,auth=true){
 const req=Readable.from(body?[JSON.stringify(body)]:[]);
 req.method=method;req.url=url;req.headers={authorization:auth?"Bearer synthetic":""};
 return req;
}
async function invoke(handler,req){
 const res={status:0,headers:null,body:"",writeHead(status,headers){this.status=status;this.headers=headers;},end(data){this.body=data;}};
 await handler(req,res);return {status:res.status,body:JSON.parse(res.body)};
}
test("authenticated task submission, receipt and Radar routes",async()=>{
 const calls=[];
 const bridge={
  async submit(s,t){calls.push(["submit",s,t]);return {id:t.id,status:"queued"};},
  async approve(s,id){calls.push(["approve",s,id]);return id==="known"?{id,approvalRequired:false}:null;},
  async receipt(s,id){calls.push(["receipt",s,id]);return id==="known"?{id,status:"queued"}:null;},
  async radar(s,q){calls.push(["radar",s,q]);return {records:[]};}
 };
 const handler=createIA360ApiHandler({bridge,verifySession:async req=>req.headers.authorization==="Bearer synthetic"?"verified-owner":null});
 assert.equal((await invoke(handler,request("POST","/api/ia360/tasks",{id:"abc"}))).status,202);
 assert.equal((await invoke(handler,request("GET","/api/ia360/tasks/known"))).status,200);
 assert.equal((await invoke(handler,request("POST","/api/ia360/tasks/known/approve"))).status,200);
 assert.equal((await invoke(handler,request("POST","/api/ia360/tasks/missing/approve"))).status,404);
 assert.equal((await invoke(handler,request("POST","/api/ia360/tasks/known/approve",null,false))).status,401);
 assert.equal((await invoke(handler,request("GET","/api/ia360/tasks/missing"))).status,404);
 assert.equal((await invoke(handler,request("GET","/api/ia360/radar?region=5"))).status,200);
 assert.equal((await invoke(handler,request("POST","/api/ia360/tasks",{id:"abc"},false))).status,401);
 assert.equal(calls.length,6);
 assert.equal(calls[0][1],"verified-owner");
});
