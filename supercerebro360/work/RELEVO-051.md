# SC360-72H-20261211-05 — Continuación: Qwen local multirrol

Date: 12-Dec-2026 (Colombia)  
Continuation of: `RELEVO-050.md`  
Scope: WORK 01 only; no Radar activation.

## Isolated branch and verified revision

- Repository: `andersonmartinezquiroga-ux/SM-Personal-Trainer`
- Base: `7221e17ef8273d1479ca3cafc0d3850b7a1e6f53`
- Branch: `lab/sc360-work01-72h-acceptance-20261211`
- Revision with passing CI: `eb21d27fbf855b495c2492e90f8e8e5720b2d64a`
- CI run: [48917245844 — success](https://github.com/andersonmartinezquiroga-ux/SM-Personal-Trainer/actions/runs/48917245844)
- CI result: **136 tests passed, 0 failed**, 22.113 seconds, Python 3.12.3.

## New capability

The existing local Qwen planner could propose calculator/static-page plans and bind CSV/research inputs. It could not bind the read-only diagnostic tool as an operator-supplied stage. The isolated branch now:

- Extends `bound_inputs.py` to bind `workspace_diagnostic` using an owner-generated 32-hex check ID. The model sees the tool name only, never the check ID or supplied research text.
- Extends `MissionPlanner.submit_bound` and specialist 06 to validate and route diagnostic stages.
- Extends the authenticated proposal routes and panel. General input-bound proposals include the diagnostic stage only when the owner checks the explicit opt-in box. Specialist 06 creates its own bounded check ID.
- Adds a JSON fallback after an invalid structured Qwen response; both responses pass the same strict validator.
- Keeps human approval mandatory. The model can propose, but cannot enqueue or execute before approval.
- Adds `acceptance_multirole.py`: a real local Ollama/Qwen acceptance command, using a new temporary SQLite/workspace root and synthetic source text. It approves only the exact expected four-stage plan and rejects any changed order, title, description or tool.
- Adds `test_acceptance_multirole.py` plus tests for input binding, model data minimization, specialist 06, invalid plan rejection and runtime-unavailable fail-closed behavior.

## Multi-role acceptance plan

The live-Qwen acceptance command expects this exact order:

1. Role 01: calculator multiplication.
2. Role 02: offline lexical research over supplied synthetic source text.
3. Role 04: static HTML page with a per-run exact title and description.
4. Role 06: read-only diagnostic of the temporary WORK workspace.

The model receives the instruction and permitted tool names only. The source text and diagnostic ID are bound locally by the application. No internet search, shell, external submissions, personal data or write/repair actions are available in this acceptance plan.

## Reproduce on the owner's PC

Requirements: Ollama already running locally and the selected Qwen model already installed. No model pull/download is performed.

From the repository root:

```bash
cd supercerebro360/work
PYTHONPATH=.. python3 ../probe_local.py --model qwen3:4b
PYTHONPATH=.. python3 acceptance_multirole.py \
  --model qwen3:4b \
  --root pruebas_aceptacion \
  --autorizar-prueba
```

Replace `qwen3:4b` only with a Qwen model already listed by the local Ollama runtime. The first command checks availability and one arithmetic inference. The second command uses a fresh folder under `pruebas_aceptacion`, never the live queue. Its mandatory `--autorizar-prueba` flag authorizes only the exact synthetic plan described above. The report is written inside the created `multirole-acceptance-*` folder as `acceptance.json`.

A successful report must show:
- `passed: true`
- `roles: ["01","02","04","06"]`
- `verified_steps: 4`
- Four read-back artifacts with SHA-256 hashes.
- Proposal approval, mission completion and delivery events.

## What CI did and did not prove

CI exercised the complete four-stage acceptance pipeline with an injected deterministic Qwen-compatible response. It proved input binding, schema validation, approval, role routing, execution, hashes, delivery events, rejection and fail-closed behavior. It did **not** run an actual Qwen model; GitHub-hosted CI cannot access Ollama on the owner's PC.

## Concrete remaining blocker

**Live local-model acceptance is still pending on Samuel's PC.** A successful run of the command above is required before declaring autonomous Qwen multirole planning accepted. If the model is missing, the loopback runtime is unavailable, or the generated plan differs from the exact acceptance plan, the program returns a failed report without approving or executing a different plan.

## Safety and change boundary

All changes remain on the isolated branch. No `main` change, pull request, deployment, permission change, paid model download, external send, personal data, live queue execution or Radar activation occurred.
