# Control: durable owner approval (disposable lab)

Run `PGLITE_MODULE=<installed PGlite entrypoint> node --test control-owner-binding.test.mjs`. Nine passing tests. The database and transaction persist across close/reopen. Concurrent test requests exercise the same embedded PostgreSQL instance; this is not a production or multi-node test.

The existing queue has one unique request key but no owner session. The lab writer adds one private, expiring binding for the exact command, request, owner, session, panel, audience and fixed position. Order and binding are committed together; failure of the binding insert rolls back the queued row. The lab singleton rejects a second distinct authorization without releasing the original. Recheck the live owner session digest, expiry, pause, revocation and exact reservation after claiming and immediately before the only possible dispatch. SQL reads carry no mutation. An existing row alone is not permission. No route exposes session digests or dispatch receipts to the browser.

The trusted-click and native-transport callbacks in tests were fixtures. Do not apply this lab DDL to production or use this writer/policy as an unattended public endpoint. A real hosting adapter must verify the signed-in owner and explicit action server-side before invoking the writer. No real authorization, send, permissions, paid provider or deployment was made.
