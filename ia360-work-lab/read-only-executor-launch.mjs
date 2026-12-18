import {launchSuperbrainLab} from "./lab-launcher.mjs";
import {createExecutorHealthHandler} from "./executor-health-bridge.mjs";

/**
 * Safe starter wiring for the existing Render Playwright executor.
 * Read-only health handler only. Never submits jobs or changes external state.
 * No activation on import.
 */
export async function launchReadOnlyExecutorLab({
 env=process.env,fetchImpl=globalThis.fetch,launch=launchSuperbrainLab
}={}){
 const handlers={kairos:createExecutorHealthHandler({
  baseUrl:"https://sjm-playwright-executor.onrender.com",fetchImpl
 })};
 return launch({env,handlers});
}
