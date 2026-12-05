type Env = (name: string) => string | undefined;
type Fetch = typeof fetch;
const response = (status: number, value: object) => new Response(JSON.stringify(value), {
  status, headers: {"Content-Type":"application/json","Cache-Control":"no-store"},
});
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const deviceUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
export async function handle(req: Request, env: Env, request: Fetch): Promise<Response> {
  if (req.method !== "POST") return response(405,{ok:false});
  const jwt = req.headers.get("Authorization") || "";
  if (!/^Bearer [A-Za-z0-9_.-]{20,8192}$/.test(jwt)) return response(401,{ok:false});
  const base = env("SUPABASE_URL");
  const service = env("SUPABASE_SERVICE_ROLE_KEY");
  const publicKey = env("SUPABASE_ANON_KEY");
  if (!base || !service || !publicKey) return response(503,{ok:false});
  let body;
  try {
    // Read bounded streaming bytes, not the entire arbitrary body.
    const reader=req.body?.getReader();
    if(!reader) return response(400,{ok:false});
    const chunks: Uint8Array[]=[];
    let length=0;
    for (;;) {
      const {value,done}=await reader.read();
      if(done) break;
      length+=value.length;
      if(length>512){await reader.cancel();return response(413,{ok:false});}
      chunks.push(value);
    }
    const bytes=new Uint8Array(length);
    let offset=0;
    for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
    body=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
    if (!body || typeof body!=="object" || Array.isArray(body) ||
        Object.keys(body).sort().join(",") !== "device_id,enroll" ||
        typeof body.enroll !== "boolean" || typeof body.device_id!=="string" ||
        !deviceUuid.test(body.device_id)) return response(400,{ok:false});
  } catch { return response(400,{ok:false}); }
  try {
    // The caller's verified identity alone determines the owner. Never use service key for Auth validation.
    const user=await request(base+"/auth/v1/user",{headers:{Authorization:jwt,apikey:publicKey},
        redirect:"error",signal:AbortSignal.timeout(8000)});
    if(!user.ok) return response(401,{ok:false});
    const u=await user.json();
    if(typeof u.id!=="string"||!uuid.test(u.id)) return response(401,{ok:false});
    const result=await request(base+"/rest/v1/rpc/sjm_device6_pc_heartbeat_v1",{
      method:"POST",headers:{Authorization:"Bearer "+service,apikey:service,"Content-Type":"application/json"},
      body:JSON.stringify({p_owner_id:u.id,p_device_id:body.device_id,p_enroll:body.enroll}),
      redirect:"error",signal:AbortSignal.timeout(8000)});
    if(!result.ok) return response(result.status===403?403:503,{ok:false});
    const ack=await result.json();
    if(ack.ok!==true||ack.device_id!==body.device_id||ack.scope!=="heartbeat_only"||
       ack.remote_execution!==false||ack.hardware_verified!==false||
       typeof ack.last_seen_at!=="string"||!Number.isFinite(Date.parse(ack.last_seen_at))) return response(502,{ok:false});
    // Return only contract fields, never echo arbitrary upstream data.
    return response(200,{ok:true,device_id:ack.device_id,last_seen_at:ack.last_seen_at,
       scope:"heartbeat_only",hardware_verified:false,remote_execution:false});
  } catch { return response(503,{ok:false}); }
}
