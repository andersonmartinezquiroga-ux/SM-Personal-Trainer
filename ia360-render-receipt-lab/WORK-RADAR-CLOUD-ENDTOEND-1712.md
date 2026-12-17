# WORK — Radar aggregate private cloud read, 2026-12-17

## Scope and evidence
- Samuel expressly authorized only SELECT on `public.radar_aggregate_snapshot_lab` for `ia360_receipt_read` in the isolated Neon lab. Applied only that grant. SQL verified SELECT=true, write=false and schema CREATE=false. Independently connected with that role in a read-only transaction and verified the exact stored payload digest.
- Reused existing Render reader and Vercel protected preview; no additional service, credentials, billing, scheduling, production, main, or dispatch changes. No raw Radar records or real counts in this public repository.
- Private preview deployment source diff: 84 prior files preserved, one additional API source with its built serverless function. Browser loaded IA 360's original interface. Render deploy for commit `9b33f832a4427d86fa57a63bcc11346f90e5264e` verified live. Both remain lab/preview.
- A first browser GET to /api/radar-aggregate returned HTTP 503 / unconfirmed. After confirmed Render deploy readiness and one retry, the authenticated private preview returned state=complete. Compared the digest, timestamp, and aggregate values against the independently verified database result: exact match. The response explicitly reported aggregate_only, individual_receipts_verified=false, dispatchAuthorized=false. No secrets recorded.
- Previous preview pin allowed only receipt route, not Radar (local regression test); the previous receipt route was not retested end-to-end in this intervention. No additional polling; startup fixture proof disabled.

## Reproduce without writing or dispatching
1. In the pre-existing lab, connect as the restricted reader and execute BEGIN READ ONLY; SELECT snapshot_sha256,captured_at,payload FROM public.radar_aggregate_snapshot_lab ORDER BY captured_at DESC,snapshot_sha256 ASC LIMIT 1; ROLLBACK; compare SHA-256 to the returned payload.
2. In the authenticated private preview created for this intervention, open /api/radar-aggregate once; confirm state=complete, same digest/time and aggregate, no dispatch. Do not expose credentials or bypass preview access control.
3. If 503 occurs while the free service is starting, allow readiness and a single retry; report any continuing failure without broadening access.

## Limits / next step
This is a successful end-to-end read of a stored aggregate snapshot, not live automatic synchronization, per-record migration, independently verified individual receipts, full Radar UI integration, or proof of 24/7 availability. Next: Control may bind the verified aggregate endpoint to the existing Radar view using its access policy, showing captured_at and stale/unconfirmed states, without introducing automatic polling or writing real records. Authorization needed separately for any broader data or permission scope.
