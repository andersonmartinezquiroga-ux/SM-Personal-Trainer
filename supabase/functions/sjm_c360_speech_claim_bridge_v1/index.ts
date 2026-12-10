// Speech-only reservation bridge. It calls the existing private Speech claim
// core through one token-gated RPC. A reservation is not a form submission.
// JWT verification is disabled for this function only; the bearer token is
// checked by PostgreSQL. No retry is attempted after an ambiguous outcome.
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
    return reply(405, { reserved: false, reason: "method_not_allowed" });
  }

  const bearer = req.headers.get("Authorization") || "";
  if (!bearer.startsWith("Bearer ") || bearer.length < 32 || bearer.length > 519) {
    return reply(401, { reserved: false, reason: "unauthorized_executor" });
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
        if (bodyBytes > 2048) {
          await reader.cancel();
          return reply(413, { reserved: false, reason: "payload_too_large" });
        }
        bodyText += new TextDecoder().decode(value);
      }
    }
  } catch (_) {
    return reply(400, { reserved: false, reason: "invalid_body" });
  }

  let identityDigest = "";
  try {
    const parsed = JSON.parse(bodyText);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)
        || Object.keys(parsed).length !== 1
        || typeof parsed.identity_digest !== "string"
        || !/^[a-f0-9]{64}$/.test(parsed.identity_digest)) {
      throw new Error("invalid");
    }
    identityDigest = parsed.identity_digest;
  } catch (_) {
    return reply(400, { reserved: false, reason: "identity_digest_invalid" });
  }

  const url = Deno.env.get("SUPABASE_URL");
  const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!url || !serviceRoleKey) {
    return reply(503, { reserved: false, reason: "claim_bridge_not_configured" });
  }

  try {
    const response = await fetch(
      url + "/rest/v1/rpc/sjm_c360_speech_claim_bridge_v1",
      {
        method: "POST",
        redirect: "error",
        headers: {
          apikey: serviceRoleKey,
          Authorization: "Bearer " + serviceRoleKey,
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({
          p_secret: bearer.slice(7),
          p_identity_digest: identityDigest,
        }),
        signal: AbortSignal.timeout(8000),
      },
    );
    if (!response.ok) {
      return reply(503, { reserved: false, reason: "claim_bridge_database_unavailable" });
    }
    const data = await response.json();
    if (!data || data.authorized !== true || data.external_submission !== false
        || data.submit_allowed !== false
        || data.case_key !== "radar3:employment:ypai-conversational-speech-contributor-co-20261125"
        || data.official_url !== "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co") {
      return reply(409, { reserved: false, reason: "claim_bridge_contract_rejected" });
    }
    if (data.reserved !== true || data.reservation_performed !== true
        || data.live_form_review_required !== true
        || typeof data.claim_id !== "string") {
      return reply(409, {
        reserved: false,
        reason: typeof data.reason === "string" ? data.reason.slice(0, 100) : "reservation_not_created",
        external_submission: false,
        submit_allowed: false,
      });
    }
    return reply(200, data);
  } catch (_) {
    // The RPC may have committed a reservation before its response was lost.
    // Never retry automatically; reconcile by exact case and UUID.
    return reply(503, { reserved: false, reason: "claim_outcome_uncertain_no_retry" });
  }
});
