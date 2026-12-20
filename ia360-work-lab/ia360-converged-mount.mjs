import {createIA360HttpMount} from "./ia360-server-mount.mjs";
import {createRadarReader} from "./radar-reader-adapter.mjs";
/** One composition point for existing lab HTTP service. Caller injects its
 * existing DB, session checks and strictly owner-scoped Radar read function.
 * No new DB, worker, credentials, server, scheduler, or remote calls on import.
 */
export function createIA360ConvergedMount({db,verifySession,authenticate,readForOwner}){
  return createIA360HttpMount({db,verifySession,authenticate,radarReader:createRadarReader({readForOwner})});
}
