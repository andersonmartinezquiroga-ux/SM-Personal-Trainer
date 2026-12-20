/** Server-only adapter for the existing Supabase Radar reader.
 * Inject into createIA360Bridge({ radarReader, ... }).
 * Never expose bridgeSecret or service-role credentials to a browser.
 */
export function createSupabaseRadarReader({ endpoint, bridgeSecret, resolveOwnerEmail, fetchImpl = fetch }) {
  if (typeof endpoint !== "string" || !/^https:\/\/[^/]+\/functions\/v1\/sjm_radar_floot_read_v1$/.test(endpoint)) throw Error("RADAR_ENDPOINT_INVALID");
  if (typeof bridgeSecret !== "string" || !bridgeSecret) throw Error("RADAR_SECRET_REQUIRED");
  if (typeof resolveOwnerEmail !== "function") throw Error("OWNER_RESOLVER_REQUIRED");
  return async function radarReader({ ownerId, query = {} }) {
    if (typeof ownerId !== "string" || !ownerId.trim()) throw Error("UNAUTHORIZED");
    // Email MUST be resolved from authenticated server-side identity, never from query/body.
    const email = await resolveOwnerEmail(ownerId);
    if (typeof email !== "string" || !email.includes("@")) throw Error("UNAUTHORIZED");
    const page = Number(query.page ?? 0);
    if (!Number.isSafeInteger(page) || page < 0 || page > 10000) throw Error("RADAR_INVALID_PAGE");
    const action = query.action === "preparation" ? "preparation" : "records";
    const response = await fetchImpl(endpoint, {
      method: "POST",
      headers: { "content-type": "application/json", "x-sjm-bridge-secret": bridgeSecret },
      body: JSON.stringify({ email, page, action }),
      redirect: "error",
      signal: AbortSignal.timeout(10000)
    });
    if (response.status === 401 || response.status === 403) throw Error("UNAUTHORIZED");
    if (!response.ok) throw Error("RADAR_BACKEND_UNAVAILABLE");
    const data = await response.json();
    if (data?.ok !== true || data?.readOnly === false) throw Error("RADAR_BACKEND_UNAVAILABLE");
    return data;
  };
}
