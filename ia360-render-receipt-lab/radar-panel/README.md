# IA 360 — existing Mando / Radar aggregate display candidate

17 Dec 2026. No change to the currently working preview, Render service, Neon role, production, schedules, or dispatch.

This additive module targets the **single existing h2 "Radar Mundial"** in /mando.html (observed in the private preview). It appends a manual read control, never changes the existing links or operations, and uses the existing same-origin /api/radar-aggregate GET. It never embeds data, writes records, calls a paid model, persists aggregate data, polls, or retries automatically. It validates the fixed response contract, SHA-256, counts and timestamp; reports the snapshot explicitly rather than live synchronized data. The 24-hour warning is a display decision, not a refresh schedule. Clear data on hide/page navigation, 401/403, or any unconfirmed response. No proof of continuous session checking while a visible page has no new request.

## Verification
`node --test radar-aggregate-panel.test.mjs`: 7 passing tests, synthetic JSON/DOM only (no expense, no private rows), covering validation, duplicates, errors, stale state, no background work, late completion and hiding the page.

## Integrate
Use the current protected preview source, not a stale earlier version. Add the module to the existing source tree as /radar-aggregate-panel.mjs; add exactly one script before the closing body in mando.html:

`<script type="module" src="/radar-aggregate-panel.mjs"></script>`

Do not reconstruct mando.html from a truncated Vercel file response. Current read of that source was truncated and the exact complete file was not located on the inspected integration branch. Control, which recovered the full sources, should supply the exact original source and preserve all other original artifacts. A new deployment also has a new exact deployment-identity pin; coordinate the narrow preview pin with the existing reader and preserve the already-proven preview access. No project-wide auth, database GRANT, new credentials, public preview, production alias or recurring schedules. Before deployment verify the latest source and current project owner. Test only a single manual read after the new protected preview is ready, verify date and digest, and ensure existing links survive. If access is not explicitly within scope, obtain approval first.

Current state: cloud GET previously verified; module verified in local synthetic tests only; not yet mounted in a cloud preview. Continuous source synchronization is separate; no changes to the source or database were done here.
