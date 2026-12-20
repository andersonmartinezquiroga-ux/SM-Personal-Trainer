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
