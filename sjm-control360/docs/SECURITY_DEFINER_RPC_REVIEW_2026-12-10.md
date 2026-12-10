# Supabase SECURITY DEFINER RPC review — 2026-12-10

**Scope:** all 14 public SJM RPCs flagged by Supabase's `authenticated_security_definer_function_executable` advisor.  
**Method:** read-only catalog, function-definition, ACL, RLS-policy, constraint and cardinality inspection.  
**Disposition:** no production changes, no grants revoked, no functions replaced.

## Advisor context

The current Supabase security advisor reports **14** public SECURITY DEFINER functions executable by `authenticated`. The first seven below are business/Kairós RPCs; the other seven are the C360/Kairós control-plane and read-only overview RPCs. All 14 were inspected directly in the live PostgreSQL catalog and function definitions:

1. `sjm_business_create_org_v1(text,text)`
2. `sjm_business_member_role_v1(uuid)`
3. `sjm_crm_advance_stage_v1(uuid,text,text,uuid)`
4. `sjm_inventory_register_movement_v1(uuid,text,numeric,text,uuid)`
5. `sjm_kairos_confirm_notice_seen_v1(uuid)`
6. `sjm_kairos_notice_read_status_v1(uuid)`
7. `sjm_kairos_ui_alert_v1(text)`

All 14 are owned by `postgres`. Their ACL is `{postgres=X/postgres,authenticated=X/postgres}`; none grants EXECUTE to PUBLIC, `anon`, or `service_role`. All use a locked search path (`''` or `pg_catalog`). The advisor warning is triggered by the SECURITY DEFINER + authenticated EXECUTE combination; it is not, by itself, proof of an exploitable path.

The seven additional control-plane/read RPCs are:

| RPC | Authorization and behavior observed | Assessment |
|---|---|---|
| `sjm_c360_good_news_v1()` | Calls `sjm_c360_mobile_read_v1()` before returning shared SJM good-news, receipt and response summaries from private tables. | Protected by the live-session, confirmed-email and owner-allowlist gate. Returns global SJM dashboard information, not per-user data. |
| `sjm_c360_mobile_read_v1()` | Requires non-null `auth.uid()`, a matching live `auth.sessions` row, confirmed email, and SHA-256 email match in `sjm_ops.kairos_mentor_allowed_v1`. Returns global radar summary and delivery-error aggregates. | Strong session/allowlist gate, but it is a global owner gate, not a multi-tenant membership model. |
| `sjm_c360_owner_panel_snapshot_v1()` | Requires authenticated non-anonymous JWT, matching active session, confirmed user email, an enabled phone device belonging to that user, and exactly one distinct enabled device owner. Then calls a private postgres/service-role-only closure function and checks a read-only contract. | Explicitly single-device-owner and read-only. |
| `sjm_kairos_owner_siga_v1(text)` | Independently checks user, session, expiry and allowlist; accepts only the documented SIGA command variants; invokes private `sjm_ops.c360_siga_command_v1`. Its response explicitly reports no submission authorization or verified new submission. | Intended privileged owner command. The private worker is SECURITY INVOKER and executable only by postgres. |
| `sjm_mando18(text,integer)` | Calls the mobile-read authorization gate; validates the command set; invokes private `mando18_add` for task creation and the owner SIGA path for the zero/all-radar command. | Global control queue, not user-scoped. The private task writer is SECURITY INVOKER and postgres-only. |
| `sjm_mando18_v2(text,integer)` | Delegates to `sjm_mando18` (therefore inherits its session/allowlist gate), then adds recent advances and closure summaries. | Read extension of the same single-owner control surface. |
| `sjm_mando18_v3(text,integer,text)` | First calls the gated read path; serializes control with an advisory transaction lock; reads the global pause flag; can pause/resume the global controller or record prepare/reject/postpone decisions against the global permission queue; otherwise delegates to v2. | Privileged global control-plane endpoint. Any allowlisted account can exercise the global pause/decision controls; keep the allowlist single-owner until capability separation is designed. |

Supporting private functions were also inspected: `sjm_ops.c360_siga_command_v1(text)` and `sjm_ops.mando18_add(text,integer)` are SECURITY INVOKER and executable only by postgres; `public.sjm_c360_owner_closure_status_v1(text)` is SECURITY DEFINER but executable only by postgres/service_role, and returns a read-only closure snapshot after checking an enabled device owner.

The global control tables `sjm_ops.mando18`, `mando18_avances`, `mando18_modo`, `mando18_permisos`, and `mando18_decisiones` are postgres-owned and have postgres-only table ACLs. The `sjm_ops` schema has no USAGE grant to `anon` or `authenticated`; therefore those roles cannot query these tables directly. They are reachable only through the intended SECURITY DEFINER RPC boundary. These tables have RLS disabled, so do not grant schema/table access to API roles as a shortcut.

## Function-by-function review

| RPC | Authorization and integrity controls observed | Assessment |
|---|---|---|
| `sjm_business_create_org_v1` | Requires `auth.uid()`; validates name/sector lengths; takes an owner-scoped advisory transaction lock; prevents duplicate names per owner; enforces a 20-organization owner limit; inserts organization and owner membership atomically. | Owner-scoped multi-user business RPC. No obvious cross-owner path in the reviewed body. |
| `sjm_business_member_role_v1` | Returns a role only where `org_id=p_org_id` and `user_id=auth.uid()`. A null session matches no row. Used by the organization member-read RLS policy. | Self-scoped role lookup. |
| `sjm_crm_advance_stage_v1` | Requires `auth.uid()`; validates stage and request key; locks the opportunity row using both opportunity ID and owner ID; rejects unauthorized rows; makes retries idempotent by owner/request key; updates stage and appends a matching event in one transaction. | Owner-scoped state transition with row lock and idempotency. |
| `sjm_inventory_register_movement_v1` | Requires `auth.uid()`; validates type, positive quantity, maximum quantity, precision and note length; locks an active item by item ID and owner ID; checks stock; prevents duplicate owner/request keys; appends the movement atomically. | Owner-scoped inventory mutation with concurrency and duplicate protection. |
| `sjm_kairos_confirm_notice_seen_v1` | Requires a non-null authenticated user and a completed `notify` job owned by that user; checks receive/completion timestamps and an allowlisted result message; confirmation is unique by job ID. | Self-scoped confirmation of an eligible notification job. |
| `sjm_kairos_notice_read_status_v1` | Reads only the requested `notify` job where `owner_id=auth.uid()`; confirmation is joined on both job ID and owner ID. | Self-scoped status read. |
| `sjm_kairos_ui_alert_v1` | Calls `sjm_c360_mobile_read_v1()` before returning or changing alert state. That helper requires a non-null UID, a live matching `auth.sessions` session, a confirmed email, and a SHA-256 email match in the private owner allowlist. The reviewed internal alert/seen tables have no direct non-owner grants. | Protected by the owner/session helper; see the single-owner hardening note below. |

## RLS and table-boundary evidence

All six business tables reviewed have RLS enabled. The effective policies are owner/member scoped:

- Organizations: readable only when `sjm_business_member_role_v1(id)` returns a membership.
- Organization members: readable only by the matching `user_id=auth.uid()`.
- CRM opportunities: owner-only read; direct insert requires `owner_id=auth.uid()` and initial stage `nuevo`. No direct update/delete policy was found; stage changes go through the guarded RPC.
- CRM stage events: owner-only read; no direct authenticated insert policy.
- Inventory items: owner-only read/create/update; no direct delete policy.
- Inventory movements: owner-only read; no direct authenticated insert policy.

Additional private-table checks:

- `public.sjm_kairos_phone_jobs_v1`: RLS enabled, no policies, no authenticated table grant; direct service-role access only.
- `sjm_ops.kairos_mentor_allowed_v1`, `kairos_owner_notice_confirmation_v1`, `kairos_ui_seen_v1`, and `c360_news_reviewed_message_v1`: RLS enabled, no policies, no non-owner grants.
- `kairos_mentor_allowed_v1` has a primary key on `email_sha256`; the read-only count showed one allowlist row and one distinct hash.
- Enabled phone devices currently belong to one distinct owner.
- `kairos_ui_seen_v1` has a composite primary key `(titular,evento)`.
- CRM stage events and inventory movements each have a unique `(owner_id,request_key)` constraint. Their foreign keys include `owner_id`, preventing cross-owner references.

## Conditional hardening item — global alert state

`sjm_kairos_ui_alert_v1` writes `alert_state='owner_seen'` on the shared `c360_news_reviewed_message_v1` row, while `kairos_ui_seen_v1` records per-owner visibility. The current state is single-owner (one allowlist row and one enabled device owner), so the reviewed live configuration is consistent with that design.

However, the mobile-read helper checks membership in the allowlist but does not itself enforce that the allowlist contains exactly one owner. If a second owner were added later, the shared `alert_state` update could cause one owner's acknowledgement to affect another owner's view.

An isolated candidate now moves read receipts entirely to the existing owner/event table and leaves shared workflow state unchanged. It passed [22/22 assertions on PostgreSQL 17](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48631809441), including concurrent acknowledgements, expiry handling, legacy owner_seen compatibility, invalid-session rejection, and a rollback that refuses to run while multiple owners remain allowlisted. Candidate and rollback are recorded in the branch. **No production change was made**; the live allowlist and enabled device owner counts remain one each.

A separate capability-separation prototype now has its own [design and PostgreSQL acceptance suite](KAIROS_CONTROL360_CAPABILITY_MODEL_2026-12-10.md). Its isolated PostgreSQL 17 run [48670510483](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48670510483) passed **43/43 assertions**, including scoped radar access, pending-review-only queue requests, legacy MANDO18/SIGA denial for limited profiles, access grant/revoke, and immediate revocation. It remains a model-only test; no production capability table or RPC was installed.

Important boundary: this alert-read correction does **not** make the rest of the SJM control plane multi-owner safe. Adding another row to the existing allowlist would also grant access to global C360 summaries, task-queue commands, and the pause/resume/decision controls exposed by `sjm_mando18`, `sjm_mando18_v2`, `sjm_mando18_v3`, and `sjm_kairos_owner_siga_v1`. The owner-panel snapshot separately rejects more than one enabled device owner. Before adding another owner, split alert-viewer access from global control-owner capability and give each endpoint the intended capability check.

## RLS and remaining advisor findings

Supabase also reports 192 informational `rls_enabled_no_policy` findings. A read-only catalog review of the SJM public tables surfaced by this warning found five public KAIRÓS tables (browser proof, phone codes, phone devices, execution gates, and phone jobs) with RLS enabled and grants only to `service_role`; none grants table access to `anon` or `authenticated`. The seven relations found with anon/authenticated grants among the broader no-policy set are Supabase-managed `storage` and `realtime` relations, not SJM public tables. No PUBLIC table grants were found in that review. Do not add permissive policies to private tables just to silence this informational advisor, and do not change Supabase-managed storage/realtime tables as part of this SJM work.

One separate warning remains: Auth leaked-password protection is disabled. This is a project Auth setting, not a SQL permission issue. It requires an explicit dashboard decision; see [Supabase password security](https://supabase.com/docs/guides/auth/password-security#password-strength-and-leaked-password-protection).

## Decision

- No blanket revoke of authenticated EXECUTE is recommended: these are intended RPC entry points and the reviewed bodies contain explicit session, owner, allowlist or delegated capability checks.
- No SECURITY INVOKER conversion is recommended without redesigning table access; several operations intentionally rely on private postgres-owned execution contexts.
- Preserve locked search paths and owner-scoped RLS policies.
- The isolated per-owner read-state correction is tested but not deployed.
- Keep the production KAIRÓS allowlist at one owner until alert-viewer access is separated from global control-owner capabilities.
- Treat this as a static authorization review, not a dynamic penetration test. No JWT impersonation, writes, RPC submissions, or production mutations were performed.

**Conclusion:** all 14 advisor-listed RPCs were inspected. No PUBLIC/anon EXECUTE grant was found. The key residual design risk is capability overreach if a second owner is added to the global allowlist; the per-owner alert-read candidate alone does not resolve that broader control-plane boundary.
