"use strict";
const PRIMARY='gemini-3.5-flash-lite', SECONDARY='gemini-3.1-flash-lite';
const EXPLICIT=/^motor alternativo\s*:\s*\S/iu;
const SIMPLE=/^(?:traduce|traduzca|resume|resuma|corrige|corrija|reescribe|reescriba|simplifica|simplifique)\s+/iu;
function plain(messages){return Array.isArray(messages)&&messages.length>0&&messages.every(m=>typeof m?.content==='string');}
function choose({provider,assistant,image,messages}){
 if(provider?.id!=='gemini'||provider.model!==PRIMARY||assistant!=='kairos'||image||!plain(messages))return provider?.model;
 const last=messages.at(-1).content.trim();
 return (EXPLICIT.test(last)||(last.length<=400&&SIMPLE.test(last)))?SECONDARY:PRIMARY;
}
// Only one alternative attempt on an explicit 503 response, not timeouts, auth,
// quota, images, tools, or sensitive messages. Caller preserves one deadline.
// The same free project, and only the two allowlisted models, may be used.
function alternate({status,selected,provider,assistant,image,messages,safe}){
 return status===503&&selected===PRIMARY&&provider?.id==='gemini'&&provider.model===PRIMARY&&assistant==='kairos'&&!image&&plain(messages)&&typeof safe==='function'&&messages.every(m=>safe(m.content))?SECONDARY:null;
}
function matchesIdentity(model,reported){return typeof reported==='string'&&(reported===model||reported.startsWith(model+'-'));}
module.exports={PRIMARY,SECONDARY,choose,alternate,matchesIdentity};
