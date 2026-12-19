# IA 360 — private preview integration blocker (2026-12-19)

## Evidence (read-only inspection)
- Confirmed private preview deployment: `dpl_Fj8kbc47riK15kZdzFdtiJbBjhdV`, URL `https://sjm-ia-360-privado-cvt7mkp8m-sjm-pruebas.vercel.app`.
- Vercel deployment source tree contains `src/api/brain.js`, `src/api/chat.js`, `src/ia360-app.js` and other UI modules.
- Inspected deployed `src/api/brain.js`: it rejects requests whose `Origin` is not in the two-item allowlist (`https://sjm-ia-360-privado.vercel.app` and `https://sjm-ia-360-privado-sjm-pruebas.vercel.app`). The confirmed private preview URL is **not listed**. Therefore browser calls to this endpoint from the preview are *likely* to fail 403; a real authenticated browser request has NOT yet verified this.
- Inspected deployed `src/api/chat.js`: cloud chat requires `IA360_ACCESS_TOKEN` and `OPENROUTER_API_KEY`; if absent it returns 503, and mismatched bearer returns 401. Their actual configuration was NOT checked. No secret values were accessed.
- GitHub lab branch `lab/ia360-work-autonomo-1812` contains authenticated intake, receipt, and recovery composition. Workflow runs #92 and later runs passed, but this is NOT proof that the deployed Vercel UI calls the lab service.

## Safe next correction
1. Locate the authoritative editable source for the *deployed* Vercel preview, preserving its UI. Do not assume the GitHub lab branch is the deployed source.
2. Add a narrowly scoped origin allowlist entry for the exact preview hostname **in the authoritative source**, not a wildcard, then create a new **private preview only**. Verify actual `POST /api/brain` behavior with authenticated session and no secrets in logs.
3. Keep end-user authentication distinct from Vercel OIDC; do not connect an unauthenticated browser directly to Neon.
4. Reuse existing lab Neon queue, Render worker and authenticated receipt adapter. The queue writer requires an existing suitably authorized role; do not grant permissions or create credentials without explicit authorization.
5. Test task creation, idempotency, worker approval hold, reopening the Motorola browser and retrieving the same receipt without resubmission.
6. Do not promote to production or trigger external submissions.

## Acceptance
Not complete until the exact private preview is tested end-to-end with real session authentication and durable receipt recovery. No claims of 100% or cloud autonomy based solely on static files or CI.
