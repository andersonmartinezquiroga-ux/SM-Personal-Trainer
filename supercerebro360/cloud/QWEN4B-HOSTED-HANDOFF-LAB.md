# Qwen 4B hosted handoff — one laboratory request

- Isolated candidate: `81c6a4cfd6d2dae3e1bb05a9895cd61432879368`.
- [GitHub Actions 49213808515, job 151399452976](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/49213808515/job/151399452976).
- For one fixed synthetic request, a standard hosted runner invoked real `qwen3:4b` once. The pinned model digest matched WORK060. The result passed validation; a second process opening the same SQLite journal returned the identical signed-by-hash result without another inference call.
- Receipt SHA-256: `ace02b4c40dc484a22a294a7d4876d8d5de75866694de43de9e6f025f9638c7d`. This is evidence integrity, not an identity signature.
- The first attempt ended at a transport failure downloading the runtime, before any inference. The successful attempt used a bounded retry for download only; no automatic replay after inference is allowed.
- Acceptance proved only this cloud laboratory request. The runner is ephemeral, no hosted always-on service is implied, no Supabase/Render connection or credentials were tested, and the panel button remains diagnostic-only. Do not repeat the test merely to prove availability. For integration, bind the same request and its exact receipt to one authorized persistent hosted runtime; do not repurpose public CI logs to carry private prompts.
