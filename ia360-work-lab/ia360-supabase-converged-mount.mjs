import {createSupabaseOwnerSession} from './ia360-supabase-owner-session.mjs';
import {createIA360ConvergedMount} from './ia360-converged-mount.mjs';
/** Reuse existing lab mount; configuration must come from the authorized host.
 * verifyPlannerTarget must check the existing exact branch/role; never trust
 * a request parameter or automatically promote an unverified connection.
 */
export function createIA360SupabaseConvergedMount({db,ownerSession,verifyPlannerTarget,readForOwner,privateUiOrigin}={}){
 if(typeof verifyPlannerTarget!=='function')throw Error('PLANNER_TARGET_VERIFIER_REQUIRED');
 let origin;
 try{origin=new URL(privateUiOrigin);if(origin.protocol!=='https:'||origin.origin!==privateUiOrigin)throw Error();}catch{throw Error('PRIVATE_UI_ORIGIN_REQUIRED');}
 const auth=createSupabaseOwnerSession(ownerSession);
 return createIA360ConvergedMount({db,authenticate:auth.authenticate,readForOwner,
  verifySession:async req=>{
   if(req.method==='POST'&&req.headers?.origin!==privateUiOrigin)return null;
   const session=await auth.verifySession(req);
   if(!session)return null;
   if(await verifyPlannerTarget(db)!==true)throw Error('PLANNER_TARGET_UNVERIFIED');
   return session;
  }});
}
