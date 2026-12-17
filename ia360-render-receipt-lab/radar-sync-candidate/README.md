# Radar aggregate synchronization candidate — 17 Dec 2026

Reuses the existing lab table and reader. No new service, provider, scheduler, schema, grant, credential, or production change.

## Sources and contract
- Airtable SJM RESULTADOS — Operación Independiente / Oportunidades y envíos: only record ID for deduplication and Estado for aggregation. Never persist IDs or record details. Use the currently authenticated Airtable connector and resolved table/field identifiers.
- Airtable SJM 360 - Respaldo y vigilancia / Expedientes 4 proyectos: metadata total only. Separate from opportunity rows; do not add them as unique cases.
- A current read-only source scan on 17 Dec matched the existing verified snapshot SHA-256 exactly. No write was necessary. Actual private counts/digest are not recorded in this public repo.
- Existing Neon table has SHA primary key, payload hash and size checks. Its existing service principal has SELECT only; existing owner is the only writing principal, with broader database capabilities. Never hand that owner credential to the UI/reader or an unattended process. No narrow writer has been authorized or provisioned.

## Tested executable candidate
`node --test radar-sync.test.mjs` — 4 passing tests using synthetic pages and actual local SQLite UPSERT execution (not a remote Postgres execution). Source failures and inconsistencies fail closed before publishing. The adapter takes an already-authorized source reader and a separately approved narrowly scoped writer as explicit injected functions. No runnable daemon, no periodic polling. The source API does not provide a transactional snapshot across all pages; counts/cursor/IDs are checked but concurrent updates with unchanged totals cannot be completely excluded. Treat capture time as last observation, not as a real-time transactional guarantee.

The pre-existing primary key identifies content, not observations. Without refreshing captured_at for a repeated digest, a state A → B → A would leave the old A timestamp and show B incorrectly. The proposed UPSERT keeps payload and digest immutable and only advances captured_at for a verified repeat, preventing duplicate rows and stale same-content replays. Tradeoff: first-observed timestamps of identical states are not retained; no new schema is proposed. Timestamp ties across different payloads are not a total historical sequence. Remote Postgres test and explicit writer approval remain necessary. Publication parameters are valid for at most ten minutes, reject future values, and must match the validated aggregate.

## Next step
Use the same authorized source and existing lab target; if the user expressly approves a single publication, execute only the parameterized UPSERT in the identified isolated branch/table, verify one row and the latest returned SHA/time, and confirm the reader still cannot write. Do not change reader permissions. If automatic operation is approved later, reuse an existing authorized execution path only if it can enforce table-scoped rights and a no-cost bounded trigger. The existing daily Radar task is intentionally in low-consumption mode, and no edits to it were made. No cron or new service. Without a scoped writer and explicit trigger authorization, automatic publication is blocked. The current private UI remains operational with the prior stored capture date.
