# Joint engine proof (private Render laboratory)
Existing modules are vendored unmodified because the service builds under ia360-render-receipt-lab:
- Kairós: commit 5ee86553c7ec8e5807f9617a0af1b505fa0208da, supercerebro360/cloud/kairos-superagent; planning-memory.mjs blob 616aca907a401601cde3d849ac14528d1ba19a9d, planning.mjs blob 99384f23f263294895c8d4972ed6f021b1372db8, task-journal.mjs blob 8cce49eea067d6bb2487371664edcd7168c9339c.
- Súpercerebro: supercerebro360/work/data_report.py, lab/sjm-work-ejecucion-independiente-20261216, blob 4b44fb941ed36994bda36e7aed636f4d6ce9c491.
- Existing Neon task store, lease and worker contract; no new database, permissions, scheduler or public endpoint.
- `sjm-inline-v1:<sha256>:<base64url JSON>` in the current result_ref column retains the complete bounded synthetic report and Kairós dependency evidence; decoding checks hash and owner/task identity. This is a laboratory receipt, not a general-purpose format migration.
- Single exact approved synthetic job; one claim, no external actions, no LLM inference. Python3 and Node22+ required; `npm test` checks originals, queue profile, scope and receipt.
