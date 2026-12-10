# Supabase SECURITY DEFINER RPC review — 2026-12-10

**Scope:** the seven remaining SJM RPCs flagged by Supabase's `authenticated_security_definer_function_executable` advisor.  
**Method:** read-only catalog, function-definition, ACL, RLS-policy, constraint and cardinality inspection.  
**Disposition:** no production changes, no grants revoked, no functions replaced.

## Advisor context

The current Supabase security advisor reports **14** public SECURITY DEFINER functions executable by `authenticated`. Seven other SJM functions were reviewed in the America/Control 360 preflight. This document covers the remaining seven:

1. `sjm_business_create_org_v1(text,text)`
2. `sjm_business_member_role_v1(uuid)`
3. `sjm_crm_advance_stage_v1(uuid,text,text,uuid)`
4. `sjm_inventory_register_movement_v1(uuid,text,numeric,text,uuid)`
5. `sjm_kairos_confirm_notice_seen_v1(uuid)`
6. `sjm_kairos_notice_read_status_v1(uuid)`
7. `sjm_kairos_ui_alert_v1(text)`

All seven are owned by `postgres`. Their ACL is `{postgres=X/postgres,authenticated=X/postgres}`; none grants EXECUTE to PUBLIC, `anon`, or `service_role`. All use a locked search path (`''` or `pg_catalog`). The advisor warning is triggered by the SECURITY DEFINER + authenticated EXECUTE combination; it is not, by itself, proof of an exploitable path.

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

An isolated candidate now moves read receipts entirely to the existing owner/event table and leaves shared workflow state unchanged. It passed 22/22 assertions on PostgreSQL 17, including concurrent acknowledgements, expiry handling, legacy owner_seen compatibility, invalid-session rejection, and a rollback that refuses to run while multiple owners remain allowlisted. Candidate and rollback are recorded in the branch. **No production change was made**; the live allowlist and enabled device owner counts remain one each.

## Decision

- No blanket revoke of authenticated EXECUTE is recommended: these functions are intended RPC entry points and the reviewed bodies contain explicit user/owner checks.
- No SECURITY INVOKER conversion is recommended without redesigning their table access; several operations intentionally rely on the private postgres-owned execution context.
- Preserve the locked search paths and owner-scoped RLS policies.
- The isolated per-owner read-state correction is tested but not deployed. Keep the production single-owner assumption explicit until that migration is separately approved and applied.
- Treat this as a static authorization review, not a dynamic penetration test. No JWT impersonation, writes, RPC submissions, or production mutations were performed.

**Conclusion:** the seven warnings are explained by authenticated RPC exposure with owner/self checks and private-table boundaries. No immediate cross-owner access path was identified in the inspected definitions and policies. The KAIRÓS global-alert/single-owner coupling has an isolated, tested correction, but it remains a production hardening item until the migration is separately approved and applied.
