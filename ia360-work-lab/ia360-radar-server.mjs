import {createIA360Bridge} from "./ia360-integration-bridge.mjs";
import {createIA360ApiHandler} from "./ia360-api-handler.mjs";
import {createServerAirtableRadarReader} from "./radar-airtable-server-reader.mjs";

/** Server-only IA360 composition for existing API/queue/session adapters.
 * This is a factory, NOT a public endpoint or a new deployment.
 * The caller must supply a verified session resolver, owner-scoped authorization,
 * existing task queue, and an Airtable token from protected server configuration.
 */
export function createIA360RadarServer({
 queue,verifySession,authenticate,authorizeRadarOwner,
 airtableToken,fetchImpl
}){
 if(typeof verifySession!=="function"||typeof authenticate!=="function"||
    typeof authorizeRadarOwner!=="function")throw Error("IA360_AUTH_CONFIG_REQUIRED");
 const radarReader=createServerAirtableRadarReader({
  token:airtableToken,authorizeOwner:authorizeRadarOwner,fetchImpl
 });
 const bridge=createIA360Bridge({queue,authenticate,radarReader});
 return createIA360ApiHandler({bridge,verifySession});
}
