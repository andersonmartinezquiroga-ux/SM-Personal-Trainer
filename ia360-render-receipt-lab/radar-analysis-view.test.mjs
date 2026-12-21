import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash,webcrypto} from "node:crypto";
import {once} from "node:events";
import {createServer} from "node:http";
import {analyzeRadarSnapshot} from "./radar-engine-analysis.mjs";
import {mountRadarAnalysis} from "./radar-analysis-view.mjs";
const raw={schema:1,source:"Airtable",historical_records:5,opportunities_total:12,opportunity_statuses:[{status:"Pendiente respuesta",count:12}],scope:"aggregate_only",individual_receipts_verified:false,dispatchAuthorized:false};
const digest=createHash("sha256").update(JSON.stringify(raw)).digest("hex");
function setup(fetcher){
  const doc={createElement(){return {setAttribute(){},addEventListener(_e,fn){this.clicked=fn;},remove(){}};}};
  const children=[],root={ownerDocument:doc,append(...els){children.push(...els);}};
  const view=mountRadarAnalysis(root,{fetcher,subtle:webcrypto.subtle});
  return {view,button:children[0],message:children[1]};
}
test("private view shows both original motors through the readonly HTTP route",async(t)=>{
  const snapshot={state:"complete",summary:raw,snapshot_sha256:digest,captured_at:"2026-01-01T00:00:00.000Z"};
  const s=createServer(async(req,res)=>{
    if(req.url!=="/api/radar-analysis"||req.method!=="GET"){res.writeHead(405).end();return;}
    const result=await analyzeRadarSnapshot(snapshot);
    res.writeHead(200,{"content-type":"application/json"}).end(JSON.stringify(result));
  });
  s.listen(0,"127.0.0.1");await once(s,"listening");t.after(()=>s.close());
  const {view,button,message}=setup((url,options)=>fetch("http://127.0.0.1:"+s.address().port+url,options));
  assert.equal(button.disabled,true);
  view.setSnapshot(digest);await button.clicked();
  assert.match(message.textContent,/12 oportunidades y 5 expedientes/);
  assert.match(message.textContent,/No es una búsqueda nueva/);
  view.dispose();
});
test("denied analysis keeps the summary independent",async()=>{
  const {view,button,message}=setup(async()=>new Response(null,{status:403}));
  view.setSnapshot(digest);await button.clicked();
  assert.match(message.textContent,/no tiene acceso/);
});
test("ignore previous result after user changes copy or leaves",async()=>{
  let resolve;
  const {view,button,message}=setup(()=>new Promise(r=>resolve=r));
  view.setSnapshot(digest);
  const request=button.clicked();view.setSnapshot(null);
  resolve(new Response(null,{status:403}));await request;
  assert.equal(message.textContent,"");assert.equal(button.disabled,true);
});