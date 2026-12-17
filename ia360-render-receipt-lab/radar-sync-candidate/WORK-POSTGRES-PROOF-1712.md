# WORK — real Postgres temporary-table synchronization proof

17 Dec 2026; isolated existing Neon lab branch, not production. Executed in one transaction using a temporary table with `LIKE public.radar_aggregate_snapshot_lab INCLUDING ALL` and `ON COMMIT DROP`. Only synthetic payloads, no real records or credentials. Public table checked before and after: same row count and latest timestamp; no durable changes to the real aggregate, no role or permission modification.

## Results
- First content A: one row returned.
- Exact replay A at same time: zero rows returned.
- Different content B: one row returned.
- Later re-observation of A: one row returned, same content hash as first A, later timestamp.
- Stale replay A: zero rows returned.
- Two distinct payloads total after all operations, latest content A, exact SHA integrity for both.

This verifies the candidate UPSERT semantics on real PostgreSQL rather than only SQLite. It does not establish automatic execution, transactional Airtable capture, or a deployed writer. Use the previously tested `radar-sync.mjs` with a narrowly scoped approved writer; retain the current application reader's SELECT-only rights. Existing isolated Render reader has no authorized Airtable runtime connection and there is no separately authorized table-scoped writer. Do not transfer owner credentials or enable a new paid service, schedule, or broad permission. A one-shot real update requires a fresh complete observation and explicit write scope; prefer no publication if unchanged unless the user approves refreshing the last-observed timestamp. If persistent synchronization is desired, first establish an authorized bounded trigger, a read-only Airtable runtime identity for the two source bases, and a dedicated writer with only required table/column permissions. A ChatGPT task is not proof of independent cloud operation.
