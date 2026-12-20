import {createIA360ApiHandler} from "./ia360-api-handler.mjs";
import {createIA360Bridge} from "./ia360-integration-bridge.mjs";
import {postgresSuperbrainStore} from "./postgres-store.mjs";

/**
 * Mount IA360 routes on an EXISTING Node HTTP server in an isolated lab.
 * The host supplies its own authenticated session verifier and read-only
 * Radar reader. Never derives identity from a request header or query.
 * Returns false for unrelated paths so the original server can handle them.
 */
export function createIA360HttpMount({db,queue,verifySession,authenticate,radarReader}){
 if(!queue&&(!db||typeof db.query!=="function"))throw Error("DB_CLIENT_REQUIRED");
 if(typeof verifySession!=="function"||typeof authenticate!=="function")throw Error("AUTH_REQUIRED");
 if(typeof radarReader!=="function")throw Error("RADAR_READER_REQUIRED");
 const bridge=createIA360Bridge({queue:queue??postgresSuperbrainStore(db),authenticate,radarReader});
 const handler=createIA360ApiHandler({bridge,verifySession});
 return async function mount(req,res){
  let pathname;
  try{pathname=new URL(req.url,"http://localhost").pathname;}catch{return false;}
  if(pathname!=="/api/ia360"&&!pathname.startsWith("/api/ia360/"))return false;
  await handler(req,res);
  return true;
 };
}
