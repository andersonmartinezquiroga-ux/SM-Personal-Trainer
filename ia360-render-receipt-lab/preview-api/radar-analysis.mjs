import {getVercelOidcToken} from "@vercel/oidc";
import {previewRadarProxy} from "../radar-analysis-preview-proxy.mjs";

// Candidate route. Use only in an authenticated Vercel Preview deployment.
const handle = previewRadarProxy({environment:process.env.VERCEL_ENV,getToken:getVercelOidcToken});
export default async function handler(req,res) {
  const response=await handle(req);
  res.statusCode=response.status;
  response.headers.forEach((value,key)=>res.setHeader(key,value));
  res.end(await response.text());
}
