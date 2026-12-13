# SJM360 — IA360 SQLCipher gateway lab

## Scope
- Base: approved SQLCipher lab commit 52c4048dec5104b00db630c88593efae3bfe612f.
- Only the real WORK/IA360 gateway integration is tested: work_panel.make_server, GET /ia360/, POST /api/chat-memory and the existing PrivateChatMemory-compatible adapter contract.
- Synthetic-only data and deterministic fake model transport. No Qwen inference, production, main, deployment, device, Radar, candidate or original database migration.

## Server-only key injection
- New gateway helper create_sqlcipher_lab_memory reads exactly 32 raw bytes from a server-side input stream.
- New opt-in CLI flag: --chat-memory-sqlcipher-lab.
- The SQLCipher key is read from stdin by the server process, not argv, environment variables, HTTP request, browser page, repository constant or logs.
- The legacy plaintext lab option remains separate and mutually exclusive. SQLCipher mode refuses startup when the key is missing or invalid; it never falls back to stdlib SQLite.
- The integration fixture creates a fresh random key at runtime and sends it only to the server child over stdin. No fixed key is committed.

## HTTP acceptance
1. Start the actual gateway HTTP handler in a separate child process using SQLCipherPrivateChatMemory.
2. Write one synthetic voluntary turn to conversation A and another to conversation B using authenticated loopback HTTP.
3. Stop and restart the server process with the same in-memory test key and same temporary root.
4. Read both conversations through HTTP and assert A sees only A's marker and B sees only B's marker.
5. Start a new server with a different key. HTTP reads and writes must fail closed (503); compare the full encrypted directory snapshot before and after to prove no database, WAL, SHM or other file was changed.
6. Start with no key: adapter creation is rejected before creating either plaintext or encrypted SQLite. With no memory adapter configured, the real gateway exposes no memory route (404) and serves the stateless IA360 page only.
7. Inspect the served IA360 HTML and captured server stdout/stderr to ensure the SQLCipher key is absent. Scan all temporary disk artifacts for the key and synthetic phrases.

## Reproducible command
Install the pinned SQLCipher driver and run:
    python3 acceptance_ia360_sqlcipher_gateway.py

The test does not run test_private_chat_memory_sqlcipher.py; the isolated SQLCipher acceptance is not repeated. It runs only the HTTP gateway integration.

## Limits still open
- The test key is ephemeral and delivered to the server process only. A real persistent key store is not implemented; select and validate OS-backed secure storage (Android Keystore on Android, and the appropriate protected OS key store on desktop).
- The existing plaintext SQLite file remains untouched and unencrypted. No migration, backup conversion, rollback plan or key rotation has been performed.
- No production gateway has been enabled. The new CLI mode is opt-in and lab-only.
- A real deployment must define lifecycle, recovery, revocation, backup/restore, rotation, and loss-of-key behavior before any real memory is retained.
