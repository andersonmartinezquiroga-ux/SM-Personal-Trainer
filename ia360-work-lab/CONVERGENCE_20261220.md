# IA 360 convergence candidate — laboratory only, 20 Dec 2026

Combined the exact upstream changes from PR 15 (base 374d767ab52d09c1dfcc5daf5e421f85e8fd2865), PR 16 (84413f924e5837c771fd24bb43212b9b8d38f249) and PR 17 (5fe8a03df215834d2a0b6db58a91123f1a6a1f89) without merging or altering their branches. Earlier snapshots of PR 16/17 do not replace the latest PR 15 fencing, approval handling, or PostgreSQL store.

- Shared browser API for Kairós, Súpercerebro, and owner-scoped Radar; backward-compatible Súpercerebro wrapper.
- One existing HTTP composition point, with injected existing authenticated session, PostgreSQL adapter, and Radar readForOwner function. No new runtime system.
- Reject blank/oversized intents and idempotency keys longer than the existing char(64) contract. Reject same owner/idempotency key with changed intent or specialist atomically (HTTP 409), not a misleading old receipt. Keep existing lease fencing and no automatic replay.
- Reject bad success payloads and mismatched receipt IDs; distinguish authorization from unavailable backend.
- No UI or API says a task is complete unless the saved reference comes from the worker. Radar data remain owner-scoped and reader-only.

Reproduce:
```
cd ia360-work-lab
node --test *.test.mjs
```
Result: **126 passing, 0 failing** on Node v24.24.0, including two new tests. The convergence test runs a real local TCP/HTTP server and the existing browser, queue, worker, Radar and handler adapters against synthetic identities and an in-memory PG-compatible test fixture. It is NOT a remote Postgres transaction, real model inference, real user login, or cloud deployment. No real opportunity, application, or order was touched.

## Exact remaining live integration boundary
The latest observed protected preview includes the aggregate route but no source or built route for /api/ia360/tasks. The Render Kairós service and the existing Radar worker use different roots and branches; the Neon reader is deliberately SELECT-only. The convergence candidate must be mounted on an explicitly authorized lab service with its REAL session verifier, queue-writer identity and owner-scoped Radar source. Supply existing approved identities only; don't reuse the Radar reader for queue writes. No replacement of the currently deployed services, no credentials, no project protection or production settings, no schedule, no paid plan. Check live service health, one authorized synthetic order through each specialist, persistent receipt after session reopen and foreign-owner denial, and a real authenticated Radar read. Do not call this 100% until those pass.

## Restricted writer compatibility — continuation, 20 Dec
A real read-only Neon connector login as the existing planner writer succeeded. The role is current (valid until 19 Jan 2027) and can SELECT the lab queue and INSERT exactly seven admission columns. It cannot UPDATE, DELETE, or explicitly INSERT attempt counters, max_attempts or timestamps. The worker identity remains separate. No grants or passwords were changed.

The convergence mount now uses the existing table via a restricted admission adapter: INSERT seven columns, ON CONFLICT DO NOTHING, then SELECT by owner/hash and compare specialist/intent. It cannot approve or claim work without a separately authorized adapter; an absent approval route stays unavailable. Database defaults provide timestamps and max_attempts=3; no automated replay is added, and the existing Node worker fails closed on expired leases. This does not authorize that worker or execute any task.

Real Neon **EXPLAIN (without ANALYZE)** under the exact planner role accepted both the INSERT statement and the owner/hash readback using the existing unique index. Synthetic fixture row count after EXPLAIN was zero. This is remote SQL-plan and permissions evidence, not execution or a cloud receipt. An actual committed synthetic order still requires a verified user session and approved hosted binding. Existing Render Radar worker has a different scoped role and only health HTTP; its DB URL is NOT suitable for the planner. There is no planner URL or Supabase owner-session binding configured among inspected service variable names. No new credential or service is created.

Run targeted regressions:
```
node --test ia360-convergence.test.mjs restricted-admission.test.mjs ia360-server-mount.test.mjs postgres-store.test.mjs
```

## Owner guard — 20 Dec 2026

Both PostgreSQL receipt adapters now require an explicit, nonblank exact owner and valid task UUID before any query. The SQL is always `WHERE id=$1 AND owner_id=$2`; neither missing-owner bypass nor mismatched-owner/receipt return is allowed. Worker-only claim/finish/heartbeat operations remain separate and unchanged. No database schema, credential, permission, production or schedule changes.

Verified against the exact convergence branch module blobs: `node --test *.test.mjs` → 136 passing, 0 failing locally (including four new direct-store regression tests). This is local synthetic coverage, not an authenticated live Render worker or hosted receipt acceptance. The existing planner DSN and verified owner-session binding still must be mounted on the approved hosted lab service; no new secrets or broad privileges. 
