// Speech-only private official receipt writer bridge.
// JWT verification is disabled for this function only because the existing
// executor token is checked by the PostgreSQL SECURITY DEFINER writer.
// No applicant profile fields are accepted; no retry is attempted.
Deno.serve(async (req: Request) => {
  const reply = (status: number, data: unknown) => new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "no-referrer",
    },
  });

  if (req.method !== "POST") {
    return reply(405, { recorded: false, reason: "method_not_allowed" });
  }

  const bearer = req.headers.get("Authorization") || "";
  if (!bearer.startsWith("Bearer ") || bearer.length < 32 || bearer.length > 519) {
    return reply(401, { recorded: false, reason: "unauthorized_executor" });
  }

  let bodyText = "";
  let bodyBytes = 0;
  try {
    const reader = req.body?.getReader();
    if (reader) {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        bodyBytes += value.byteLength;
        if (bodyBytes > 8192) {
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

  // Reject cross-case or cross-role payloads before using the service key.
  if (payload.contract !== "sjm_speech_official_receipt_writer_v1"
      || payload.case_key !== "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
      || payload.application_url !== "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
      || payload.role_label !== "Conversational Speech Contributor") {
    return reply(400, { recorded: false, reason: "exact_speech_case_required" });
  }

  const url = Deno.env.get("SUPABASE_URL");
  const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!url || !serviceRoleKey) {
    return reply(503, { recorded: false, reason: "writer_bridge_not_configured" });
  }

  try {
    const result = await fetch(
      url + "/rest/v1/rpc/sjm_c360_speech_official_receipt_writer_v1",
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
    if (!data || data.recorded !== true || data.readback_verified !== true
        || data.claim_state !== "receipt_verified"
        || data.case_key !== "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
        || data.application_url !== "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
        || data.role_label !== "Conversational Speech Contributor") {
      return reply(409, {
        recorded: false,
        reason: typeof data?.reason === "string" ? data.reason.slice(0, 100) : "writer_rejected",
      });
    }
    return reply(200, data);
  } catch (_) {
    // The RPC may have committed before a lost reply. Never retry.
    return reply(503, { recorded: false, reason: "writer_outcome_uncertain_no_retry" });
  }
});
