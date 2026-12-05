// Draft. Deploy with verify_jwt=true after migration review.
const response = (status: number, value: object) => new Response(JSON.stringify(value), {
  status, headers: {"Content-Type":"application/json","Cache-Control":"no-store"},
});
Deno.serve(async (req) => {
  if (req.method !== "POST") return response(405,{ok:false});
  const jwt = req.headers.get("Authorization") || "";
  if (!/^Bearer [A-Za-z0-9_.-]{20,8192}$/.test(jwt)) return response(401,{ok:false});
  const base = Deno.env.get("SUPABASE_URL");
  const service = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!base || !service) return response(503,{ok:false});
  try {
    const raw = await req.text();
    if (raw.length > 512) return response(413,{ok:false});
    const body = JSON.parse(raw);
    if (!body || Array.isArray(body) ||
        Object.keys(body).sort().join(",") !== "device_id,enroll" ||
        typeof body.enroll !== "boolean" ||
        !/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(body.device_id))
      return response(400,{ok:false});
    // Never accept a client-supplied owner ID. Validate the access token with Auth.
    const user = await fetch(base+"/auth/v1/user",{
      headers:{Authorization:jwt,apikey:service},redirect:"error",signal:AbortSignal.timeout(8000),
    });
    if (!user.ok) return response(401,{ok:false});
    const u=await user.json();
    if (!u.id) return response(401,{ok:false});
    const result=await fetch(base+"/rest/v1/rpc/sjm_device6_pc_heartbeat_v1",{
      method:"POST",headers:{Authorization:"Bearer "+service,apikey:service,"Content-Type":"application/json"},
      body:JSON.stringify({p_owner_id:u.id,p_device_id:body.device_id,p_enroll:body.enroll}),
      redirect:"error",signal:AbortSignal.timeout(8000),
    });
    if (!result.ok) return response(result.status===403?403:503,{ok:false});
    const ack=await result.json();
    if(ack.ok!==true||ack.device_id!==body.device_id||ack.scope!=="heartbeat_only"||ack.remote_execution!==false||ack.hardware_verified!==false)
      return response(502,{ok:false});
    return response(200,ack);
  } catch { return response(400,{ok:false}); }
});
