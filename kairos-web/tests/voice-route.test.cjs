"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const cp=require("node:child_process");
const path=require("node:path");
const os=require("node:os");
const source=fs.readFileSync(path.join(__dirname,"..","index.html"),"utf8");
const helperStart=source.indexOf("function voiceModelRoute(localSelected,independentSelected){");
const helperEnd=source.indexOf("\nasync function voiceProcess(",helperStart);
assert(helperStart>=0&&helperEnd>helperStart,"voice route helper present");
const route=new Function(source.slice(helperStart,helperEnd)+"; return voiceModelRoute;")();
assert.equal(route(false,false),"mentor");
assert.equal(route(true,false),"local");
assert.equal(route(false,true),"independent");
assert.equal(route(true,true),"local","local mode takes priority when both flags true");
const a=source.indexOf("async function voiceProcess(");
const b=source.indexOf("\nfunction startVoiceCall(",a);
assert(a>0&&b>a,"voiceProcess bounded");
const voice=source.slice(a,b);
assert(voice.includes('await sendMessage(q,route==="mentor");'),"voice must honor selected model");
assert(!voice.includes("await sendMessage(q,true);"),"must not force deterministic Mentor");
assert(voice.includes('if(route==="local"&&!localModelEngine)'),"local requires loaded model");
assert(voice.includes("!standaloneModelReady"),"cloud requires configured model");
assert(voice.includes('!$("brainExternalConsent")?.checked'),"cloud requires per-question consent");
assert(voice.includes('last?.mode==="error"'),"failed model response never treated as success");
assert(voice.includes("messages.length<before+2"),"old assistant response is not replayed");
assert.equal((voice.match(/voiceCall.muted=true;voiceUpdateControls\(\);/g)||[]).length,2,
 "cloud voice pauses both on success and failed authorization");
assert(source.includes('action:"ask_independent",question:q,allow_external_processing:true'),"cloud request follows approved explicit opt-in");
assert(source.includes('if(independent){$("brainExternalConsent").checked=false;'),"cloud consent consumed each turn");
const script=source.match(/<script type="module">([\s\S]*?)<\/script>/);
assert(script&&script[1],"main browser JS module found");
const f=path.join(os.tmpdir(),"sjm-kairos-voice-check-"+process.pid+".mjs");
try{fs.writeFileSync(f,script[1]);cp.execFileSync(process.execPath,["--check",f],{stdio:"inherit"});}
finally{try{fs.unlinkSync(f)}catch{}}
console.log("PASS: 4 model routes, voice consent isolation, stale-response guard and browser JS syntax");
