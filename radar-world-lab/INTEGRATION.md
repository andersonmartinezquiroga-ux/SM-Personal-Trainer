# Radar Mundial SJM — integration boundary (laboratory)

## Confirmed on 2026-12-18
- GitHub Actions run 50322562937: admission, SQLite queue and worker self-tests passed.
- Existing Render service `sjm-playwright-executor` runs branch `sjm-executor-render`, with auto-deploy OFF.
- Its `sjm-executor/workflow_engine.py` inspects and prepares only: no external submission or receipt.
- Inspected Neon laboratory branch `br-long-poetry-aw1aojd0`: `public.ia360_superbrain_tasks_lab` exists, with zero tasks at inspection. The schema already has idempotency, lease and attempt fields, but no lease fencing token.

## Next integration gates
1. Compare `ia360_superbrain_tasks_lab` existing contract against `neon_queue_lab.sql`. Prefer extending/reusing the existing table if compatible, not duplicating infrastructure. **Do not apply SQL without confirming the isolated branch and permissions.**
2. Add a non-destructive task runner to the existing Render service, keeping production branch untouched. For free Render web service, background execution is not guaranteed; use an externally triggered, authenticated, idempotent job endpoint or an approved scheduler.
3. Wire one synthetic task through Neon -> executor -> Neon; close client, retry, verify no duplicate or stale-worker finalization.
4. Wire one real verified opportunity, prepare draft only. Require per-case authorization before any submission.
5. External receipt must come from provider/email/portal evidence; no fabricated acknowledgments.

## Existing modules
- `radar_admission.py`: cost/eligibility/duplicate gate.
- `radar_queue.py`: SQLite single-host laboratory lease queue.
- `radar_worker.py`: synthetic integration, no external submissions.
- `neon_queue_lab.sql`: staged migration, not applied.
