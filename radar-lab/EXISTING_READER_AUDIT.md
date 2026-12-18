# Existing Radar reader — verified integration discovery
Date: 2026-12-18 UTC. Read-only inspection; no service changes.

## Existing infrastructure (do not duplicate)
- Vercel project `sjm-ia-360-privado` (`prj_yiQPYC6NPxThiOyExjEwcuIbb83U`).
- Render service `sjm-ia360-neon-reader-1612` (`srv-dchif68u01pc73b4ttp0`), root `ia360-render-receipt-lab`, branch `lab/sjm-work-neon-readonly-20261216`, autoDeploy disabled, free plan.
- Existing GitHub reader: `ia360-render-receipt-lab/neon-readonly.mjs`; `GET /api/radar-aggregate` guarded by `NEON_RADAR_AGGREGATE` and preview deployment authentication.
- Existing `radar-aggregate.mjs` reads latest `public.radar_aggregate_snapshot_lab` inside `BEGIN READ ONLY`; verifies SHA-256, strict aggregate schema, and source `Airtable`. It explicitly reports `individual_receipts_verified:false` and `dispatchAuthorized:false`.
- This aggregate-only endpoint is not a per-owner opportunities/cases/receipts API. It must not be presented as individual verified evidence.
- Existing service health `/healthz` indicates process readiness, explicitly `storage:'unverified'`; it is not evidence of DB connectivity.

## Integration decision
Reuse existing Render endpoint for aggregate summary only, via existing authenticated server-side preview path. Do not change reader role, database schema, deployments, or production.
For individual records, first identify the authoritative existing source and access controls. Only then implement a separate scoped adapter in this isolated branch, without granting extra SELECT or write rights to `ia360_receipt_read`.
Do not conflate the receipt pilot database `ia360_render_pilot` with a general Radar data store.

## Evidence gaps
No live authenticated GET, no source snapshot row or count independently read, no end-to-end persistence test, and no Node test execution yet. Check exact deployment pin and configuration using non-secret metadata only before a live test.
