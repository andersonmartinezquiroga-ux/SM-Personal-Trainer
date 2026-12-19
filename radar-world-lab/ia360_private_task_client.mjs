/* IA 360 laboratory task client. Not loaded by the deployed UI.
 * Caller must provide a verified Supabase Auth access token obtained through
 * the actual UI login. Never persist bearer tokens or auto-retry a POST.
 */
export function makeLabTaskClient({ gatewayOrigin, getAccessToken, fetchImpl = fetch }) {
  const url = new URL(gatewayOrigin);
  if (url.protocol !== "https:" || url.username || url.password ||
      url.search || url.hash || url.pathname !== "/" ||
      typeof getAccessToken !== "function" || typeof fetchImpl !== "function") {
    throw new Error("invalid_private_gateway_configuration");
  }
  const root = url.origin;
  async function request(method, path, payload) {
    let token;
    try { token = await getAccessToken(); }
    catch (_) { return { ok: false, status: 503, error: "session_verification_unavailable", resubmit: false }; }
    if (typeof token !== "string" || token.length < 16 ||
        token.length > 4096 || /[\s\x00-\x1f\x7f]/.test(token)) {
      return { ok: false, status: 401, error: "session_required", resubmit: false };
    }
    let response;
    try {
      response = await fetchImpl(root + path, {
        method, cache: "no-store", credentials: "omit",
        headers: {
          "Authorization": "Bearer " + token,
          "Accept": "application/json",
          ...(method === "POST" ? { "Content-Type": "application/json" } : {})
        },
        ...(method === "POST" ? { body: JSON.stringify(payload) } : {})
      });
    } catch (_) {
      return { ok: false, status: 503, error: "gateway_unavailable", resubmit: false };
    }
    let body;
    try { body = await response.json(); }
    catch (_) { return { ok: false, status: 503, error: "invalid_gateway_response", resubmit: false }; }
    if (!body || typeof body !== "object" || Array.isArray(body)) {
      return { ok: false, status: 503, error: "invalid_gateway_response", resubmit: false };
    }
    return { ...body, ok: response.ok, status: response.status, resubmit: false };
  }
  return Object.freeze({
    submit: (task) => {
      if (!task || typeof task !== "object" || Array.isArray(task)) {
        return Promise.resolve({ ok: false, status: 400, error: "invalid_task", resubmit: false });
      }
      return request("POST", "/lab/tasks", task);
    },
    receipt: (taskId) => {
      if (typeof taskId !== "string" ||
          !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(taskId)) {
        return Promise.resolve({ ok: false, status: 400, error: "invalid_task_id", resubmit: false });
      }
      return request("GET", "/lab/tasks/" + taskId + "/receipt");
    }
  });
}
