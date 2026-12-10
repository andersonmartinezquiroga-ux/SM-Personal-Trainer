// Private writer bridge for the existing SJM executor token.
// Deploy with --no-verify-jwt: this endpoint authenticates the existing
// SUBMISSION_TOKEN explicitly and never accepts applicant profile data.
Deno.serve(async (req: Request) => {
  const reply = (status: number, data: unknown) => new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
  });

  if (req.method !== "POST") {
    return reply(405, { recorded: false, reason: "method_not_allowed" });
  }

  const bearer = req.headers.get("Authorization") || "";
  if (!bearer.startsWith("Bearer ") || bearer.length < 32 || bearer.length > 519) {
    return reply(401, { recorded: false, reason: "unauthorized_executor" });
  }

  let bodyText = "";
  try {
    const reader = req.body?.getReader();
    if (reader) {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        if (bodyText.length + value.length > 8192) {
          await reader.cancel();
          return reply(413, { recorded: false, reason: "payload_too_large" });
        }
        bodyText += new TextDecoder().decode(value);
      }
    }
  } catch (_) {
    return reply(400, { recorded: false, reason: "invalid_body" });
  }

  let payload: Record<string, unknown>;
  try {
    const parsed = JSON.parse(bodyText);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)
        || Object.keys(parsed).length !== 1 || !parsed.payload
        || typeof parsed.payload !== "object" || Array.isArray(parsed.payload)) {
      throw new Error("invalid");
    }
    payload = parsed.payload as Record<string, unknown>;
  } catch (_) {
    return reply(400, { recorded: false, reason: "payload_object_required" });
  }

  const url = Deno.env.get("SUPABASE_URL");
  const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!url || !serviceRoleKey) {
    return reply(503, { recorded: false, reason: "writer_bridge_not_configured" });
  }

  try {
    const result = await fetch(
      url + "/rest/v1/rpc/sjm_c360_official_receipt_writer_v1",
      {
        method: "POST",
        redirect: "error",
        headers: {
          apikey: serviceRoleKey,
          Authorization: "Bearer " + serviceRoleKey,
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({ p_secret: bearer.slice(7), p_payload: payload }),
        signal: AbortSignal.timeout(8000),
      },
    );
    if (!result.ok) {
      return reply(result.status === 409 ? 409 : 503, {
        recorded: false,
        reason: result.status === 409 ? "receipt_conflict" : "writer_database_unavailable",
      });
    }
    const data = await result.json();
    if (!data || data.recorded !== true || data.readback_verified !== true) {
      return reply(409, {
        recorded: false,
        reason: typeof data?.reason === "string" ? data.reason.slice(0, 100) : "writer_rejected",
      });
    }
    return reply(200, data);
  } catch (_) {
    // The RPC may have committed before a transport failure. Never retry here.
    return reply(503, { recorded: false, reason: "writer_outcome_uncertain_no_retry" });
  }
});
