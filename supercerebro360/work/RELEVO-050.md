# SC360-72H-20261211-05 — WORK 01 autonomy acceptance

Date: 11-Dec-2026 (Colombia)
Scope: Súpercerebro WORK 01 only. No Radar activation.

## Base and isolated work

- Repository: `andersonmartinezquiroga-ux/SM-Personal-Trainer`
- Base branch: `lab/sjm-supercerebro-045-role-router`
- Exact base commit: `7221e17ef8273d1479ca3cafc0d3850b7a1e6f53`
- Isolated implementation branch: `lab/sc360-work01-72h-acceptance-20261211`
- Tested implementation head: `9b90f225227c3b3497816ced013a8492638df1d3`
- CI workflow: [SJM WORK 01 — autonomy acceptance](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/workflows/sjm-work01-360-acceptance.yml)

## What changed

- `work01.py`: durable role-tagged queue, per-role claims and recovery, role-bound job identities, compatibility migration for existing SQLite jobs.
- `mission_service.py`: bounded concurrent execution across existing roles 01, 02, 04 and 06, with one fallback queue for other pre-existing profiles. No additional worker clones were created.
- Role-bound job IDs prevent identical payloads assigned to different profiles from being incorrectly deduplicated; legacy payload-only job IDs remain readable for continuity.
- `missions.py`: approval-required low-level creation, role assignment per stage, SHA-256 re-verification, append-only lifecycle events and delivery records.
- `mission_planner.py`: owner-supplied multi-role plans, role/tool validation, explicit approval and rejection, proposal audit records.
- `work_panel.py`: manual plans now create approval requests; no direct route bypasses approval; verified downloads are recorded.
- `mission_panel.py`: pending approvals expose per-stage role assignments.
- `acceptance_lifecycle.py`: manual acceptance path now explicitly approves before execution.
- `test_work01_360_acceptance.py`: real loopback HTTP + SQLite + filesystem integration, four-stage mission, rejection/auth tests, crash/restart and concurrency checks.
- `.github/workflows/sjm-work01-360-acceptance.yml`: isolated Python regression and acceptance CI.

## Acceptance evidence

CI result: **64 tests passed, 0 failed**, 8.717 seconds, Python 3.12.3.

The new end-to-end test used an owner-supplied plan and real local worker execution across four stages:
1. Role 01 — calculator.
2. Role 02 — offline research over synthetic supplied text.
3. Role 04 — static HTML delivery.
4. Role 06 — read-only workspace diagnostic.

It verified:
- Unauthenticated mission receipt and approval requests return HTTP 401.
- A valid proposal remains inert until explicit approval.
- Rejected proposals cannot later be approved.
- Role 02 cannot execute a role-01 calculator tool; the request is rejected before persistence.
- All four role queues overlap in the concurrency barrier test.
- Every artifact is read back, checked against its SHA-256 evidence, downloaded through the authenticated panel and recorded as delivered.
- A child process is terminated after claiming stage 02; a fresh scheduler process recovers the running job, increments its attempt from 1 to 2 and completes the same mission.
- Mission/proposal events record receipt, plan, approval request, approval, mission creation, queued/verified/recovered stages, completion and delivery.

### Reproducible command

From `supercerebro360/work`:

```bash
PYTHONPATH=.. python3 -m unittest -v \
  test_work01 \
  test_work_tools \
  test_missions \
  test_mission_planner \
  test_mission_service \
  test_work_panel \
  test_continuity \
  test_panel_integration \
  test_work01_360_acceptance
```

### Captured acceptance output

```json
{
  "mission_id": "892edb88df8573896aad6382558554f0baf33dfb5ef8dd100b68afb454a8ff47",
  "roles": ["01", "02", "04", "06"],
  "verified_steps": 4,
  "recovered_stage": {"role": "02", "attempts": 2},
  "artifacts": [
    {"name": "calculator.py", "sha256": "cd3daab7e0cbbbe351070b74e5d191b257508b4e3fa15d5dab2e735de5217c3b"},
    {"name": "research.json", "sha256": "c39f0b014f7cf54a221c59b3d48f95645b282a04a44b4eeb6a2b8964bc0d6c60"},
    {"name": "index.html", "sha256": "bb6253b70de4706441bb1cfe5ffd7428b21b295db76d7c6f21f6a1501d23e629"},
    {"name": "diagnostic.json", "sha256": "76a3d3ad8063e08ce8ef30c3f7586733e21b52cac94a2564e3bf28e329551b09"}
  ]
}
```

Parallel execution output: `{"jobs_completed":4,"roles":["01","02","04","06"]}`.

## Concrete blocker / limits

- The accepted four-stage run used a deterministic owner-supplied plan. It exercised the real HTTP panel, SQLite queue, worker tools, filesystem artifacts, hashes, downloads and scheduler restart; it did **not** use live Qwen/Ollama inference to generate the four-stage plan.
- Real local-model multi-role planning and a supervised acceptance on Samuel's PC remain unverified. No claim of fully autonomous natural-language planning or 24/7 owner-device operation is made.
- Roles 01/02/04/06 are the only roles explicitly proven concurrent here. The remaining existing profiles are routed through the single fallback queue; no seven worker clones were created.

## Safety

All changes are confined to the isolated branch. No changes to `main`, production, permissions, personal data, external submissions, deployments, paid services or Radar tasks were made. The CI runner is GitHub-hosted on this public repository; no model downloads or paid API calls were used.
