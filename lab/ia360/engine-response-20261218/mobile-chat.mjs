// IA 360 mobile chat adapter. Laboratory only; no provider credentials or deployment.
import { normalizeEngineReply } from './engine-response.mjs';
export function createMobileChat({fetcher=fetch, storage, endpoint='/api/chat', taskEndpoint='/api/tasks', speech, now=()=>Date.now()}) {
 const key='ia360.mobile.chat.v1';
 const safeParse=()=>{try{const v=JSON.parse(storage?.getItem(key)||'[]');return Array.isArray(v)?v.filter(m=>m&&['user','assistant'].includes(m.role)&&typeof m.text==='string').slice(-100):[]}catch{return []}};
 let history=safeParse(), pending=false;
 const persist=()=>{try{storage?.setItem(key,JSON.stringify(history));return true}catch{return false}};
 const append=(role,text)=>{history.push({role,text,time:now()});history=history.slice(-100);persist()};
 const request=async(url,opts)=>{try{return await fetcher(url,opts)}catch{return null}};
 return {
  get history(){return history.map(m=>({...m}))},
  get pending(){return pending},
  clear(){history=[];persist()},
  async send(text,{signal}={}){
   if(pending)return {ok:false,kind:'busy'};
   if(typeof text!=='string'||!text.trim())return {ok:false,kind:'empty_input'};
   pending=true;const prompt=text.trim();append('user',prompt);
   try{
    const response=await request(endpoint,{method:'POST',credentials:'include',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:prompt}),signal});
    let payload=null;try{payload=await response?.json()}catch{}
    const result=normalizeEngineReply(response?.status??0,payload);
    if(result.ok)append('assistant',result.text);
    return result;
   }finally{pending=false}
  },
  async submitTask({taskId,agent,instruction}){
   if(!/^[a-zA-Z0-9_-]{8,100}$/.test(taskId||'')||!['supercerebro','kairos'].includes(agent)||typeof instruction!=='string'||!instruction.trim())return {ok:false,kind:'invalid_task'};
   const r=await request(taskEndpoint,{method:'POST',credentials:'include',headers:{'Content-Type':'application/json','Idempotency-Key':taskId},body:JSON.stringify({taskId,agent,instruction:instruction.trim()})});
   if(!r)return {ok:false,kind:'network'};
   if(r.status===401||r.status===403)return {ok:false,kind:'auth'};
   if(![200,201,202].includes(r.status))return {ok:false,kind:'service',status:r.status};
   try{const data=await r.json();return data?.id||data?.taskId?{ok:true,data}:{ok:false,kind:'invalid_receipt'}}catch{return {ok:false,kind:'invalid_receipt'}}
  },
  async getTask(taskId){
   if(!/^[a-zA-Z0-9_-]{8,100}$/.test(taskId||''))return {ok:false,kind:'invalid_task'};
   const r=await request(taskEndpoint+'/'+encodeURIComponent(taskId),{method:'GET',credentials:'include'});
   if(!r)return {ok:false,kind:'network'};
   if(r.status===401||r.status===403)return {ok:false,kind:'auth'};
   if(r.status!==200)return {ok:false,kind:'service',status:r.status};
   try{const data=await r.json();return data?.id||data?.taskId?{ok:true,data}:{ok:false,kind:'invalid_receipt'}}catch{return {ok:false,kind:'invalid_receipt'}}
  },
  speak(text,{lang='es-CO',rate=1}={}){
   if(!speech||typeof speech.speak!=='function'||typeof text!=='string'||!text.trim())return false;
   speech.speak(text,{lang,rate});return true;
  }
 };
}
