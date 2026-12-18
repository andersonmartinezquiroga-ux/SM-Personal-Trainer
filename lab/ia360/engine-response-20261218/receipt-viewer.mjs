// Read-only receipt viewer for the existing cloud pilot contract.
// GET only: no POST, no retry, no fallback to another user's receipt.
export function createReceiptViewer({fetcher=fetch, endpoint='/api/pilot'}={}) {
 let active=null, revision=0;
 return {
  get active(){return active&&{...active}},
  reset(){revision++;active=null},
  async refresh({signal}={}){
   const ticket=++revision;
   let response;
   try {response=await fetcher(endpoint,{method:'GET',credentials:'include',cache:'no-store',signal});}
   catch {return {ok:false,kind:'network',receipt:active};}
   if(ticket!==revision)return {ok:false,kind:'stale'};
   if(response.status===401||response.status===403){active=null;return {ok:false,kind:'auth'};}
   if(response.status===503)return {ok:false,kind:'unavailable',receipt:active};
   if(response.status!==200)return {ok:false,kind:'http',status:response.status,receipt:active};
   let data;try{data=await response.json()}catch{return {ok:false,kind:'invalid',receipt:active}};
   if(ticket!==revision)return {ok:false,kind:'stale'};
   if(!data||typeof data!=='object'||Array.isArray(data))return {ok:false,kind:'invalid',receipt:active};
   if(data.state==='empty'){active=null;return {ok:true,state:'empty'};}
   if(!/^[a-zA-Z0-9_-]{1,200}$/.test(data.id||''))return {ok:false,kind:'invalid',receipt:active};
   if(data.state==='accepted'){active={id:data.id,state:'accepted'};return {ok:true,...active};}
   if(data.state==='complete'&&typeof data.receipt==='string'&&data.receipt.length>0){active={id:data.id,state:'complete',receipt:data.receipt,result:data.result??null};return {ok:true,...active};}
   return {ok:false,kind:'invalid',receipt:active};
  }
 };
}
