const text = new TextEncoder();
const tokenDecoder = new TextDecoder('utf-8',{fatal:true});
const b64 = (v) => Uint8Array.from(atob(v.replace(/-/g,'+').replace(/_/g,'/')), c=>c.charCodeAt(0));
const decode = (v) => JSON.parse(tokenDecoder.decode(b64(v)));
const bad=()=>false;
export async function authenticatedPreview(req, env, fetchKeys=fetch, now=Math.floor(Date.now()/1000)) {
  const {VERCEL_TEAM_SLUG:slug,VERCEL_TEAM_ID:team,VERCEL_PROJECT_NAME:project,VERCEL_PROJECT_ID:pid,VERCEL_DEPLOYMENT_ID:deployment,VERCEL_ISSUER_MODE:mode}=env;
  if (!slug || !/^[-\w]+$/.test(slug) || !project || !team?.startsWith('team_') || !pid?.startsWith('prj_') || !deployment?.startsWith('dpl_') || !['team','global'].includes(mode)) return bad();
  const auth = req.headers.get('authorization') ?? '';
  if (auth.length > 8192 || !/^Bearer [A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(auth)) return bad();
  const [h,p,s] = auth.slice(7).split('.');
  const issuer=mode==='team'?'https://oidc.vercel.com/'+slug:'https://oidc.vercel.com';
  try {
    const head=decode(h), claims=decode(p);
    if (head.alg!=='RS256' || head.typ!=='JWT' || typeof head.kid!=='string' || head.crit!==undefined) return bad();
    if (claims.iss!==issuer || claims.aud!=='https://vercel.com/'+slug || claims.sub!==`owner:${slug}:project:${project}:environment:preview` ||
        claims.owner_id!==team || claims.project_id!==pid || claims.deployment_id!==deployment || claims.environment!=='preview' ||
        ![claims.nbf,claims.iat,claims.exp].every(Number.isSafeInteger) || claims.nbf>now || claims.iat>now || claims.exp<=now || claims.exp-claims.iat>7200) return bad();
    let jwks;
    if (env.VERCEL_PINNED_JWKS !== undefined) {
      if (typeof env.VERCEL_PINNED_JWKS !== 'string' || env.VERCEL_PINNED_JWKS.length > 8192) return bad();
      jwks=JSON.parse(env.VERCEL_PINNED_JWKS);
      if (!Array.isArray(jwks.keys) || jwks.keys.length > 4 || jwks.keys.some(k => k.d || k.p || k.q || k.dp || k.dq || k.qi || k.oth)) return bad();
    } else {
      const keysResponse=await fetchKeys(issuer+'/.well-known/jwks',{redirect:'error',signal:AbortSignal.timeout(4000)});
      if(!keysResponse.ok) return bad();
      jwks=await keysResponse.json();
    }
    const keys=jwks.keys?.filter(k=>k.kid===head.kid && k.kty==='RSA' && (!k.alg || k.alg===head.alg) && (!k.use || k.use==='sig'));
    if(keys?.length!==1)return bad();
    const key=await crypto.subtle.importKey('jwk',keys[0],{name:'RSASSA-PKCS1-v1_5',hash:'SHA-256'},false,['verify']);
    return await crypto.subtle.verify('RSASSA-PKCS1-v1_5',key,b64(s),text.encode(h+'.'+p));
  }catch{return bad()}
}
