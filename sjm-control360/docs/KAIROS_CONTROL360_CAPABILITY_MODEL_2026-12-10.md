# KAIRÓS / CONTROL 360 — capability separation and multi-user boundary

**Date:** 2026-12-10  
**Status:** architecture plus additive migration/rollback candidate prepared; 43/43 model assertions and 45/45 production-shaped candidate/access/rollback/reapplication assertions passed in disposable PostgreSQL 17. No production migration applied.  
**Branch:** \`control360/america-relay-assignment-isolated-20261210\`

## Why this is the next safety boundary

The live system currently has one row in \`sjm_ops.kairos_mentor_allowed_v1\` and one enabled phone-device owner. That is a valid single-owner operating assumption, but it is not a safe multi-user permission model.

Read-only inspection of the live function definitions and catalog established these facts:

- \`sjm_c360_mobile_read_v1()\` returns global C360 summary data and checks membership in the shared owner allowlist.
- \`sjm_mando18_v2(text,integer)\` delegates to \`sjm_mando18\` and returns all pending global tasks and global permission-request summaries.
- \`sjm_mando18_v3(text,integer,text)\` delegates to the global read path and exposes global pause/resume plus \`preparar\`, \`rechazar\`, and \`posponer\` decisions.
- \`sjm_mando18(text,integer)\` permits \`siga\`, \`pendientes\`, \`seguimiento\`, \`depurar\`, \`reparar\`, and \`buscar\`. For \`siga\` with radar 0 it invokes the owner SIGA path.
- The private \`sjm_ops.mando18_add(text,integer)\` expands radar 0 to **all 18 radars**. It also checks the global pause flag.
- The global \`sjm_ops.mando18\` queue has no requester/user column. The \`mando18_avances\`, \`mando18_modo\`, \`mando18_permisos\`, and \`mando18_decisiones\` tables are postgres-owned, have owner-only ACLs, and are in the private \`sjm_ops\` schema.
- \`sjm_c360_owner_panel_snapshot_v1()\` separately checks that there is exactly one enabled device owner.
- The private \`sjm_ops\` schema has no USAGE grant to \`anon\` or \`authenticated\`; the public RPC functions are the intended access boundary.

Therefore, adding a second email to the old allowlist would give that account far more than alert access. It could expose global dashboards, global queue information, and global pause/decision commands. The alert-read correction alone does not fix that wider privilege coupling.

## Capability model proposed

Authorization is database-backed and checked at the RPC boundary using the current \`auth.uid()\`, a live \`auth.sessions\` row matching JWT \`session_id\`, a confirmed email, and an active capability grant. It does not trust client-supplied user IDs, \`user_metadata\`, or stale role claims in a JWT. Revocation is checked against the database on each sensitive call.

The capability table belongs in the private \`sjm_ops\` schema, with RLS enabled, no permissive policies, and no direct grants to \`anon\` or \`authenticated\`. A private helper is postgres-owned, has an empty locked search path, is SECURITY DEFINER only inside the non-exposed schema, and is executable only by postgres-owned public RPC wrappers. Each public RPC keeps a narrow, authenticated-only EXECUTE grant and checks one explicit capability.

### Profiles and allowed scope

| Profile | Capabilities | Scope | Explicitly cannot do |
|---|---|---|---|
| System owner | \`alerts.read\`, \`alerts.acknowledge\`, \`dashboard.read\`, \`radars.read\`, \`workqueue.read\`, \`workqueue.submit\`, \`workqueue.review\`, \`control.siga\`, \`control.pause\`, \`control.resume\`, \`control.decide\`, \`owner.panel.read\`, \`access.manage\` | All radars and global controls | Not delegable through the user-facing access-management RPC |
| \`alerts_viewer\` | \`alerts.read\`, \`alerts.acknowledge\` | Own alert-read receipts | No radar, dashboard, queue, SIGA, pause/resume, decisions, or access administration |
| \`radar_viewer\` | \`radars.read\` | Explicitly assigned radar 1–18 | No other radar, queue, global dashboard, or control |
| \`radar_operator\` | \`radars.read\`, \`workqueue.read\`, \`workqueue.submit\` | Explicitly assigned radar 1–18 | Cannot directly enqueue into the global queue, run SIGA, pause/resume, or decide global permissions |

The model includes \`workqueue.submit\` as a request-only capability. A radar operator can create a pending request tied to their authenticated user ID and assigned radar. It remains \`pending_review\`; it is **not dispatched** into the legacy global \`mando18\` queue. Only the system owner can approve it for manual dispatch. This is intentional because the current global queue does not record the requester and the legacy \`mando18_add(...,0)\` fans out to all radars.

### Capability rules

- Radar-scoped capabilities require an exact \`radar_scope\` from 1 through 18. Scope 0 is never a wildcard for these permissions.
- Global capabilities require scope 0.
- The helper rejects unknown capabilities, anonymous sessions, missing or expired sessions, unconfirmed users, revoked grants, expired grants, and scope mismatches.
- A user with \`user_metadata.role = 'system_owner'\` receives no privilege unless a database capability row grants it.
- The access-management RPC can grant only \`alerts_viewer\`, \`radar_viewer\`, or \`radar_operator\`. It cannot grant \`system_owner\`, \`access.manage\`, or any global control capability.
- A caller cannot grant or revoke their own access. Target accounts must be email-confirmed. Every grant/revoke is audited with actor, target, profile, scope, action, and count.
- Alert acknowledgements remain per-user in the existing owner/event pattern.
- Legacy global RPCs stay owner-only. They must not become the generic interface for limited users.
- The owner-panel snapshot remains restricted to the single enabled device owner until a separate device-sharing model is designed.
- Service-role internal workers remain service-role-only; no service key is placed in a browser or Android client.

## RPC boundary map for a production implementation

| Existing or future endpoint | Required capability |
|---|---|
| \`sjm_kairos_ui_alert_v1\` / per-owner alert-read endpoint | \`alerts.read\`; additionally \`alerts.acknowledge\` when marking an event seen |
| \`sjm_c360_mobile_read_v1()\` and \`sjm_c360_good_news_v1()\` | \`dashboard.read\` (system owner only; global summary) |
| \`sjm_kairos_owner_siga_v1(text)\` | \`control.siga\` |
| \`sjm_mando18_v3\` with \`pausar\` / \`reanudar\` | \`control.pause\` / \`control.resume\` |
| \`sjm_mando18_v3\` with \`preparar\` / \`rechazar\` / \`posponer\` | \`control.decide\` |
| Legacy \`sjm_mando18\`, \`sjm_mando18_v2\`, and global \`sjm_mando18_v3\` read/queue operations | Keep owner-only; do not delegate global queue reads |
| New \`sjm_kairos_radar_read_v1(radar)\` | \`radars.read\` for that exact radar |
| New \`sjm_kairos_queue_read_v1(radar)\` | \`workqueue.read\` for that exact radar |
| New \`sjm_kairos_queue_request_v1(radar,task)\` | \`workqueue.submit\` for that exact radar; creates pending review only |
| New \`sjm_kairos_queue_review_v1(request,decision)\` | \`workqueue.review\` (system owner only) |
| \`sjm_c360_owner_panel_snapshot_v1()\` | \`owner.panel.read\` plus the existing single-enabled-device-owner check |
| New access-management endpoint | \`access.manage\`; only safe profiles are delegable |
| `sjm_kairos_my_access_v1()` | Authenticated caller can inspect only their own active capabilities and radar scopes |
| `sjm_kairos_queue_requests_read_v1(text)` | `workqueue.review`; owner-only listing of pending and reviewed scoped requests |
| `sjm_kairos_access_admin_email_v1(...)` | `access.manage`; owner-only delegation by confirmed email, maximum 90 days |

The live \`sjm_kairos_owner_siga_v1\` and existing \`sjm_mando18*\` functions have authenticated-only grants but currently rely on the broad legacy allowlist/mobile-read gate. The table above is a required future integration contract, not a claim that those production functions have already been changed.

## Latest isolated CI evidence

GitHub Actions run: [48670510483](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48670510483)  
Result: **43/43 assertions passed; 0 failed**, on disposable PostgreSQL 17.12.  
Artifact: `kairos-capability-boundary` (ID `16466273414`).  
The run created and dropped its own database and temporary `authenticated`/`anon` roles. The report records `model_only=true` and `production_changed=false`.

The 43 assertions include the legacy `sjm_mando18` and `sjm_mando18_v2` global queue endpoints, the separate `sjm_kairos_owner_siga_v1` endpoint, safe `radar_operator` profile grant/revoke, and proof that a scoped operator request does not dispatch into the global queue.

## Final live production recheck — 2026-12-10 23:16 UTC

Read-only transaction on PostgreSQL 17.11 confirmed:

- `transaction_read_only=on`.
- One row in the legacy owner allowlist; one confirmed account matches it; one enabled device owner.
- The proposed `sjm_ops.kairos_principal_capabilities_v1` table does not exist in production.
- The proposed `sjm_ops.kairos_queue_requests_v1` table does not exist in production.
- The live global queue currently has 20 open rows; its latest `creado` timestamp is 2026-12-07 22:29:00 UTC.
- The six inspected public RPCs remain postgres-owned SECURITY DEFINER functions with empty locked search paths and the original `{postgres,authenticated}` EXECUTE ACL. No new function, role, grant, table, policy, or queue request was added.
- The live `sjm_kairos_ui_alert_v1` still has the original shared `owner_seen` update; the per-owner correction remains an isolated candidate.

The prototype and its synthetic request table exist only in the temporary CI database. The live allowlist remains single-owner.

## Additive rollout candidate

The next-stage candidate is documented in [KAIROS_SCOPED_CAPABILITY_ROLLOUT_2026-12-10.md](KAIROS_SCOPED_CAPABILITY_ROLLOUT_2026-12-10.md). It adds six narrow RPCs and three private tables without replacing the eight legacy owner RPCs. Delegated profiles expire within 90 days by default; queue requests remain pending review and are never auto-dispatched.

CI run [48680703517](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48680703517) passed **45/45** production-shaped migration, access-control, rollback, and reapplication assertions on disposable PostgreSQL 17.12. The tested RPC surface includes caller-only access discovery, owner request listing, and confirmed-email delegation. A fresh production read-only recheck confirmed the candidate objects are still absent; the live allowlist and enabled device owner remain single-owner.

## Prototype and acceptance test

Files:

- Test: \`sjm-control360/tests/kairos_capability_boundary_postgres.py\`
- Workflow: \`.github/workflows/kairos-capability-boundary.yml\`
- Report: \`sjm-control360/evidence/kairos-capability-boundary.json\` (created by CI)

The test builds the proposed private capability model and synthetic public RPC wrappers in a disposable PostgreSQL 17 database. It verifies:

1. Per-user alert acknowledgements are not shared.
2. Radar viewer access is restricted to the exact assigned radar.
3. Radar operator queue reads are scoped to the assigned radar.
4. Operator requests are attributed to the authenticated user and remain pending review.
5. Operator requests do not write to or dispatch through the global queue.
6. Scope 0 cannot be used to read or submit work for all radars.
7. Operators and alert viewers cannot read the global dashboard or call global pause, resume, decision, or SIGA commands.
8. The system owner retains the explicit global capabilities.
9. Only the system owner can review pending work requests or manage access.
10. The access-management endpoint cannot grant a system-owner profile or allow self-escalation.
11. Revocation takes effect immediately without waiting for JWT refresh.
12. Expired grants, revoked grants, anonymous sessions, stale sessions, and unconfirmed accounts fail closed.
13. Client-supplied \`user_metadata\` cannot elevate privileges.
14. The private schema, capability table, helper, and audit records are inaccessible directly to API roles.
15. Public RPC grants are authenticated-only; no PUBLIC or anon EXECUTE is introduced.
16. Private model tables have RLS enabled, no policies, and no non-owner grants.
17. The owner panel fails closed if a second enabled device owner appears.

## Rollout sequence — no production change in this task

1. Complete the synthetic PostgreSQL test and inspect its CI output.
2. Review the current production owner identity mapping in a read-only transaction; require exactly one confirmed owner matching the existing allowlist.
3. Prepare a separate, fail-closed migration candidate for the capability and audit tables. Bootstrap only that one owner with the system-owner capabilities.
4. Update each public RPC one at a time to enforce its exact capability; preserve function owner, SECURITY mode, locked search path, and ACL. Keep all legacy global RPCs owner-only.
5. Add the new scoped read/request RPCs. Do not route limited users through \`sjm_mando18(...,0)\`.
6. Test with synthetic users against disposable PostgreSQL and a staging project before requesting production approval.
7. Only after explicit approval, apply a reversible production migration. Keep the existing allowlist as a temporary break-glass check until the replacement is verified; do not add a second allowlist row as a shortcut.

Rollback must first revoke all non-owner capability grants and verify that only the original owner remains enabled. It may then restore the original RPC definitions and preserve capability/audit history for investigation. Never drop the capability or audit tables as a rollback shortcut.

## Explicit non-actions

- No Supabase production DDL/DML, role grants, RLS policy changes, Auth hook changes, or RPC replacements.
- No additional user was added to the live allowlist or device registry.
- No live alert was acknowledged.
- No global queue item was created, approved, or dispatched.
- No SIGA cycle, radar task, pause/resume, permission decision, cron run, or external submission was triggered.
- No changes to \`main\`, production deployment, or application release.
