# Latest private IA 360 panel integration candidate — 20 Dec

Base: exact mando.html from the existing private preview recorded in
radar-world-lab/vercel_ia360_empleo_release_20261219.json at commit
1bf6c7207483e431faf9d670cae22337d6c769cd. Only the mando page is patched.
All unrelated source/assets and Radar's existing summary route remain unchanged.
The dead unpublished Floot link is replaced by the existing Kairós private lab entry.
No new hosting project, account, login method, secret, or external operation.

## Source overlay (not deployed)
Overlay these files at the root of the same protected preview source:
- private-preview/mando.html
- private-preview/ia360-task-panel.mjs
- private-preview/ia360-task-controller.mjs
- superbrain-browser-client.mjs

The existing same-origin browser client checks GET /api/ia360/session first.
No order is sent solely for connecting, opening, refreshing, or reopening a tab.
References are scoped to the verified owner: an ambiguous send preserves its ID
and digest before network submission; a manual retry of the same reference uses
the same identity and receives a collision if the content conflicts. No intent
or credential is persisted by the panel. A different owner never sees or
submits the previous owner's reference. No automatic approval or polling.

## Existing host binding (not enabled)
- Reuse createIA360SupabaseConvergedMount (same mount, same queue, same reader).
- Use connectVerifiedIA360Planner to open the existing exact pinned Neon lab
  with the separate existing planner role. Set only the server-side existing
  scoped URL via an authorized secure runtime, never a browser or repo.
- Require the verified real Supabase user ID and existing lab-owner mapping;
  the two existing owner checks are Auth getUser and the Kairós owner's
  sjm_c360_mobile_read_v1 RPC. No role is inferred from email/client metadata.
- On POST require the exact configured private preview Origin; all admissions
  retain approval_required=true. No approval adapter or live dispatcher
  is enabled by this mount.
- The host must supply its existing verified user session token via the auth
  adapter. Opening the alternate Kairós panel alone does not transfer that
  session into the IA 360 origin.
- A real 522 occurred on Supabase login; provider health still reports sustained
  5xx. Do not migrate authentication, bypass the owner check, configure a
  new credential, change Radar's working preview pin, or deploy an unusable
  replacement. A new protected preview would require its own authorized
  reader pin. Preserve the current usable preview until the host and real owner
  session are verified.

Tests: node --test ia360-supabase-owner-session.test.mjs
  ia360-restricted-planner-host.test.mjs private-preview/ia360-task-controller.test.mjs
  ia360-convergence.test.mjs superbrain-browser-client.test.mjs ia360-api-handler.test.mjs

Real remote read-only grant check: planner role allowed the seven INSERT columns,
SELECT, and no broad INSERT, UPDATE, DELETE or extra INSERT. No SQL write in this
intervention. Earlier real synthetic admission remains uniquely stored and
approval-blocked; not executed. Browser/HTTP tests here are synthetic, not
proof of a live user session or worker.
