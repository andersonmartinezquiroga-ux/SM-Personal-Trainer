// Browser adapter for the isolated, protected Preview. It never downloads a model.
export function cloudChatTransport({fetcher=globalThis.fetch,timeoutMs=20000}={}){
 return async function ask(history,draft){
  const all=Array.isArray(history)?history:[];
  const prior=all.slice(-8);
  // Capture the draft at submit; the caller owns persistence and clears only on success.
  const draftText=typeof draft==="string"?draft.trim():"";
  if(!draftText)return {state:"empty",draft};
  if(prior.length%2!==0||prior.some((m,i)=>m?.role!==(i%2?"assistant":"user")||typeof m.content!=="string"))return {state:"stale_history",draft};
  const messages=[...prior.map(({role,content})=>({role,content})),{role:"user",content:draftText}];
  try {
   const res=await fetcher("/api/chat-free-preview",{method:"POST",credentials:"same-origin",cache:"no-store",redirect:"error",
    headers:{"Content-Type":"application/json",Accept:"application/json"},body:JSON.stringify({messages}),signal:AbortSignal.timeout(timeoutMs)});
   if(res.status===401||res.status===403)return {state:"sign_in_required",draft};
   if(res.status===413)return {state:"too_long",draft};
   if(!res.ok||!res.headers.get("content-type")?.includes("application/json"))return {state:"motor_unavailable",draft};
   const raw=await res.text();if(raw.length>20000)return {state:"motor_unavailable",draft};
   const data=JSON.parse(raw);if(data.status!=="ok"||typeof data.text!=="string"||!data.text.trim())return {state:"motor_unavailable",draft};
   return {state:"complete",messages:[...all,{role:"user",content:draftText},{role:"assistant",content:data.text}],draft:""};
  } catch {return {state:"motor_unavailable",draft};}
 };
}