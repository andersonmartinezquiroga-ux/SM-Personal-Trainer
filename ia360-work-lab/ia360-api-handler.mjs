/** Mountable IA360 API handler; inject the existing authenticated bridge.
 * No new secrets, no public bypass, no production side effects.
 */
export function createIA360ApiHandler({bridge, verifySession}) {
 if (!bridge || typeof verifySession !== "function") throw Error("AUTH_REQUIRED");
 return async function handle(req,res) {
  const send=(status,data)=>{res.writeHead(status,{"content-type":"application/json; charset=utf-8","cache-control":"no-store"});res.end(JSON.stringify(data));};
  try {
   const url=new URL(req.url,"http://localhost");
   const parts=url.pathname.split("/").filter(Boolean);
   if(parts[0]!=="api"||parts[1]!=="ia360") return send(404,{ok:false,error:"NOT_FOUND"});
   const session=await verifySession(req);
   if (!session) return send(401,{ok:false,error:"UNAUTHORIZED"});
   if(req.method==="GET"&&parts[2]==="session"&&parts.length===3){
    const info=await bridge.sessionInfo(session);
    return send(200,{ok:true,session:info});
   }
   if(req.method==="POST"&&parts[2]==="tasks"&&parts.length===3){
    let body="";for await(const chunk of req){body+=chunk;if(body.length>16384)return send(413,{ok:false,error:"TOO_LARGE"});}
    let task;try{task=JSON.parse(body);}catch{return send(400,{ok:false,error:"INVALID_JSON"});}
    const result=await bridge.submit(session,task);
    return send(202,{ok:true,task:result});
   }
   if(req.method==="POST"&&parts[2]==="tasks"&&parts[3]&&parts[4]==="approve"&&parts.length===5){
    const result=await bridge.approve(session,parts[3]);
    return result?send(200,{ok:true,task:result}):send(404,{ok:false,error:"NOT_FOUND"});
   }
   if(req.method==="GET"&&parts[2]==="tasks"&&parts[3]&&parts.length===4){
    const result=await bridge.receipt(session,parts[3]);
    return result?send(200,{ok:true,task:result}):send(404,{ok:false,error:"NOT_FOUND"});
   }
   if(req.method==="GET"&&parts[2]==="radar"&&parts.length===3){
    const result=await bridge.radar(session,Object.fromEntries(url.searchParams));
    return send(200,{ok:true,result});
   }
   return send(405,{ok:false,error:"METHOD_NOT_ALLOWED"});
  }catch(e){
   if(e.message==="TASK_IDEMPOTENCY_CONFLICT")return send(409,{ok:false,error:"TASK_IDEMPOTENCY_CONFLICT"});
   if(e.message==="UNAUTHORIZED")return send(401,{ok:false,error:"UNAUTHORIZED"});
   if(["INVALID_TASK","INVALID_TASK_ID","SPECIALIST_NOT_ALLOWED","RADAR_INVALID_PAGE"].includes(e.message))
    return send(400,{ok:false,error:e.message});
   return send(503,{ok:false,error:"BACKEND_UNAVAILABLE"});
  }
 };
}
