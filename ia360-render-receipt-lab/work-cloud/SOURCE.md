# Existing IA360 queue adapter

Imported byte-for-byte from commit `d7134263fb0711a29f2ff672c8b7ba4a749972bd` because the existing Render service has an isolated root directory. No separate queue, schema, service, or new dependencies. The pilot startup invokes one synthetic, time-limited receipt proof, not actual model inference or external actions. All old routes and existing PostgreSQL data remain unchanged. The initial authorization must be supplied by the existing planner/owner flow; no admission or approval is granted to the worker.

- lab-pg-connection.mjs `3b0651cf8086ba7dde33ad5a810a3dcb05b12f07`
- lab-worker-role-guard.mjs `17b87586da3293e713a4b1d00948df86f6a5f3ed`
- lab-worker-tick.mjs `0f464d87c4c95741c8924915022c5a999121219b`
- postgres-store.mjs `baf5f0ec770266af074304cda83530ff8175ddd9`
- superbrain-queue.mjs `44dc163923df3b0392cf8b6a589d9b66cfab96cb`
- worker-bridge.mjs `2e3d14bf204670378dfe038bbce74a906fa9837f`
- lease-heartbeat.mjs `6f82dd5fbe97346bfff300f4784aa45be92f8bed`
- lease-guard.mjs `dd7a2543fdfaa56d12f37f250561481a5c81ac10`
- superbrain-router.mjs `03135cfe18656f0aef68be95f9d0a5d744fc1b52`
