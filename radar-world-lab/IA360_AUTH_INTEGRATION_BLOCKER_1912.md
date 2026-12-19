# IA 360 private gateway — verified integration blocker (2026-12-19)

## Observed, not assumed
- Protected Vercel preview HTML returns HTTP 200 through authenticated Vercel fetch.
- The deployed `ia360-app.js` uses `POST /api/brain` with JSON `{messages:chat}` and no bearer authorization header. This is an AI chat endpoint, **not** the task gateway.
- `GET /api/brain` returns HTTP 405 (`Solo POST.`), confirming the route exists, not that task submission works.
- The separate lab gateway expects `Authorization: Bearer <verified Supabase access token>` for `POST /lab/tasks` and `GET /lab/tasks/<uuid>/receipt`. Server validates the token using Supabase Auth `/auth/v1/user`; anonymous chat is not an identity.
- Neon restricted role `ia360_lab_planner_writer` was verified with SELECT, INSERT on seven task columns, and no UPDATE on immutable identity fields.
- Render Radar worker currently starts `python render_worker_server.py`; it exposes health only, and must not be replaced by a public task gateway.
- Existing Render reader is read-only. Neither Render service advertises the required `IA360_*` gateway environment variable names.

## Safe acceptance sequence
1. Identify the **actual user-authentication provider** of the private UI; do not infer Supabase Auth from an unrelated Supabase project.
2. Establish a verified session bridge to the gateway (or explicitly design a separate authenticated login); do not forward Puter tokens or anonymous chat calls as Supabase bearer credentials.
3. Choose a private/TLS host with enforceable origin and access restrictions; do not reuse the public Radar worker or reader, and do not turn off Vercel deployment protection.
4. Configure the gateway only with existing authorized laboratory credentials and verified matching owner IDs; keep external actions disabled and approvals required.
5. Prove: unauthorized request -> 401 without DB; unavailable auth -> 503 without DB; authenticated synthetic task -> exactly one receipt; reload/reopen -> same receipt; wrong owner -> no access.
6. Only then connect the UI task action to the gateway and verify on Motorola.

**Not verified:** UI login identity, private gateway host, deployed authenticated task endpoint, or Motorola end-to-end execution. No deployment is authorized by this document.
