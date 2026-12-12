# Radar Mundial 18: candidate and acceptance lab

This laboratory-only branch keeps production function bodies out of Git. No deployment, cron changes, permissions, production writes, or actions are performed. The tests open only an ephemeral PostgreSQL-compatible PGlite database.

- Obtain a read-only **private** JSON snapshot with function names and bodies from the authorized system. The three exact contracts are the operational batch, advance writer and UUID-cycle writer. Do not commit this input. The generator pins its hashes and fails on drift.
- Run `node build-batch.cjs fixture-input < /private/contracts.json | node batch-acceptance.cjs` with PGlite available (or set `PGLITE_PACKAGE` to an existing package path). This uses exact baseline bodies and synthetic rows; tests bounded fairness, closed America gate, write behavior, no live closures and matching body hash after rollback.
- Run `node --test closure-gate.test.cjs`. This pure function only marks candidates eligible for review against an already independently verified source bundle, which is intentionally unwired. It never authorizes a write. The worker record alone cannot qualify, including `completed` or a positive number of sources.

Observed fault: a two-hour boost for explicit search orders expires, allowing perpetual instructions to take the batch. Candidate reserves up to three places in each lane and lets the other lane fill unused capacity. Cap is six; routing, handoff and pause contracts are unchanged. Reverting the test transaction restores the baseline body and gates. Persisting an advance and closing an order are separate. Do not finish an order if an authenticated independent evidence join does not exist; this branch provides no such production source.

All flow inputs are disposable fixture data except function bodies supplied privately by the authorized operator. Protect that snapshot, and never pass names, credentials, search results, or output records to this code. Release and operational acceptance are not claimed.
