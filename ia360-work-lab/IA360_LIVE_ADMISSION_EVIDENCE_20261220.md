# Live isolated admission evidence — 20 Dec 2026

This is evidence of a **real PostgreSQL commit in the existing isolated lab**, not an application login, a remote worker receipt, or an external order. The result complements the preceding EXPLAIN and the separate earlier Render receipt pilot; do not repeat the fixture or dispatch it.

## Existing boundaries

- Exact existing role: `ia360_lab_planner_writer`, using the seven permitted INSERT columns in `public.ia360_superbrain_tasks_lab`. No permissions, credentials, production, main, schedules, services, or billing changed.
- Synthetic owner: `synthetic-ia360-convergence-20261220-597dba6e`; synthetic task: `f8759e30-b56b-4a46-96aa-86308d121019`; specialist `kairos`; synthetic idempotency digest `72694a75cd2aeafb9df56aa6a54469ecd60578f1ee004e7e7fce463b28c723bc`.
- Intent: `Synthetic IA360 lab admission, no dispatch, no external action`. No owner account data or credentials used. Approval remains required and no external action is enabled.
- Table has UNIQUE(owner_id,idempotency_hash) and the planner cannot UPDATE or DELETE. Table RLS is not enabled; the server must continue to authorize and scope all queries by a verified owner. A scoped zero-row read is not proof of database-enforced row-level security.

## Actual one-time remote results

1. INSERT using the existing restricted adapter SQL shape (status queued, approval_required true, ON CONFLICT(owner_id,idempotency_hash) DO NOTHING): one row committed, attempt_count 0.
2. Separate request with another candidate UUID and the same owner/hash: zero rows inserted.
3. Separate read connection: same original UUID, one copy, approval_required true, attempt_count 0, no receipt yet, zero matches for a different synthetic owner, zero rows eligible to execute.
4. Leave this synthetic approval-blocked fixture untouched. No worker execution, approval, or receipt was attempted.

## What is genuinely live

The existing free Render Neon reader was repaired and deployed from its isolated branch, commit 1c5a67e81419c643cd991c25dbfff4e8eabd54a0. Startup verified the stored Radar snapshot; the protected preview then performed an authorized read and confirmed the updated copy in the UI. No snapshot contents in this repo.

## Exact live authentication blocker

A secure sign-in on the existing Kairós private lab panel ended with no verified session and no order sent. Provider edge logs confirmed an HTTP 522 on the password-token endpoint, and a subsequent read-only Supabase database diagnostic also timed out. No credential rejection was established. The project health checks separately reported sustained Data API and Kairós edge function 5xx failures. No password or account settings were changed; do not bypass owner authentication or use database administration credentials as application credentials.

Wait for the original Supabase service to recover, verify the real owner session and existing gateway's scoped identity mapping, bind the already prepared restricted planner adapter to an authorized existing protected host, then accept a new synthetic user-session task and check the receipt across reopening. Do not claim the synthetic queue test above as a completed task.
