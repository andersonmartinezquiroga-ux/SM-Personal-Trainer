/** Composition root for IA360's existing authenticated API and Supabase Radar.
 * Server-only. Host must supply verified session, queue and owner email lookup.
 * No credentials are returned to the browser.
 */
import { createIA360Bridge } from "./ia360-integration-bridge.mjs";
import { createIA360ApiHandler } from "./ia360-api-handler.mjs";
import { createSupabaseRadarReader } from "./supabase-radar-reader.mjs";

export function createConnectedIA360Handler({
  queue, verifySession, authenticate, resolveOwnerEmail,
  radarEndpoint, radarBridgeSecret, fetchImpl
}) {
  if (typeof verifySession !== "function" || typeof authenticate !== "function")
    throw Error("AUTH_REQUIRED");
  const radarReader = createSupabaseRadarReader({
    endpoint: radarEndpoint,
    bridgeSecret: radarBridgeSecret,
    resolveOwnerEmail,
    ...(fetchImpl ? { fetchImpl } : {})
  });
  const bridge = createIA360Bridge({ queue, radarReader, authenticate });
  return createIA360ApiHandler({ bridge, verifySession });
}
