# Private Radar panel — confirmed 2026-12-17

Samuel explicitly authorized connection exclusively between the new private view and the existing Neon reader, without costs or production changes. The new preview adds two files and retains the previous 85 original source UIDs exactly. It remains a protected preview with no production alias. The original Mando source was not edited because only a truncated copy was available; the new additive page links back to Mando and IA 360.

- Prepared UI commit: `cc49e9c82d994efe69b21e774101079fa059f2ea`. Seven local synthetic UI tests passed.
- Exact opt-in reader identity commit: `9487f1db5419d7f9cd5ba9580a72a49756876bb4`. Two signed-fixture auth tests passed. New pin is Radar-only; wrong identities, expired token, production, POST, and receipt access rejected without DB connections. Existing pins preserved.
- Render lab service free, unchanged branch and instance plan. Merged precisely one environment key `NEON_RADAR_PANEL_DEPLOYMENT_ID` without replacing any existing variable. Verified one key added, none removed. Render deploy status live, exact code commit above.
- Browser proof: opened new protected /radar-resumen.html, selected Consultar resumen once. UI displayed verified snapshot time and its actual opportunity/historical aggregate counts and all status breakdowns. They matched prior verified snapshot. UI showed individual receipts unverified and no dispatch. Browser validates SHA-256; no real values, private deployment URLs or credentials are recorded in this public handoff.
- Before authorization the new preview was rejected by the server and displayed no data. After authorization it rendered the aggregate. No new DB grant, writes, credentials, schedules, production changes, polling or paid service.

## Reproduce
Open the private preview URL supplied to Samuel, visit /radar-resumen.html, press Consultar resumen. Confirm the date, aggregate and no-dispatch label. No automatic retry or refresh. If the free service is cold and cannot confirm, the UI explicitly hides figures; try again manually after service readiness. Do not claim live Airtable synchronization or individually verified receipts.

## Still pending
Continuous source-to-Neon synchronization, full records, integration into original Mando markup, and other ecosystem motors remain separate tasks. Prior access retained in code and signed tests; old real preview routes were not independently rechecked in this intervention.
