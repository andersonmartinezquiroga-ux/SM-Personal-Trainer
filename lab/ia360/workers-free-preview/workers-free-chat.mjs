// Candidate for an existing, protected Worker. Not a public entry point.
// Keep the Cloudflare account on Workers Free and use its native AI binding.
export const MODEL="@cf/mistral/mistral-7b-instruct-v0.1";
const json=(status,data)=>Response.json(data,{status,headers:{"cache-control":"private, no-store"}});
export function makePreviewChat({verifySession,environment}){
 if(typeof verifySession!=="function")throw TypeError("A verified owner session is required");
 return async (request,env)=>{
  if(environment!=="preview")return json(404,{status:"not_found"});
  if(request.method!=="POST")return json(405,{status:"method_not_allowed"});
  if(request.headers.get("origin")!==new URL(request.url).origin)return json(403,{status:"forbidden"});
  let identity;
  try {identity=await verifySession(request);}catch{return json(503,{status:"unavailable"});}
  if(identity?.owner!==true)return json(401,{status:"sign_in_required"});
  if(!env.AI?.run)return json(503,{status:"motor_no_disponible"});
  const reader=request.body?.getReader();if(!reader)return json(400,{status:"invalid_message"});
  const decoder=new TextDecoder("utf-8",{fatal:true});let raw="",total=0;
  try{
   for(;;){const {done,value}=await reader.read();if(done)break;total+=value.byteLength;if(total>24000){await reader.cancel();return json(413,{status:"message_too_large"});}raw+=decoder.decode(value,{stream:true});}
   raw+=decoder.decode();
  }catch{return json(400,{status:"invalid_message"});}finally{reader.releaseLock();}
  let payload;
  try{payload=JSON.parse(raw);}catch{return json(400,{status:"invalid_message"});}
  if(Object.keys(payload??{}).join()!=="messages"||!Array.isArray(payload.messages)||!payload.messages.length||payload.messages.length>9)return json(400,{status:"invalid_message"});
  const messages=payload.messages;
  if(messages.length%2!==1||messages.some((m,i)=>m?.role!==(i%2?"assistant":"user")||typeof m.content!=="string"||!m.content.trim()||Object.keys(m).length!==2))return json(400,{status:"invalid_message"});
  const bounded = messages.map(m=>({role:m.role,content:m.content}));
  try{
   const result=await env.AI.run(MODEL,{messages:[{role:"system",content:"Responde en español claro y breve. No afirmes haber ejecutado tareas externas."},...bounded],max_tokens:384});
   if(typeof result?.response!=="string"||!result.response.trim())return json(503,{status:"motor_no_disponible"});
   return json(200,{status:"ok",text:result.response,model:MODEL});
  }catch{return json(503,{status:"motor_no_disponible"});}
 };
}