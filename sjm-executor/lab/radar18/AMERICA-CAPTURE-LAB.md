# Radar 18: one existing America feed, evidence adapter in lab only

The existing America feed handoff uses an official-feed aggregate tied to board and request timestamp. Its handoff selects a SIGA order, not the explicit Buscar cycle; the processed feed cursor clears its request ID and the durable summary does not carry the Buscar order ID or cycle UUID. No matching independently authenticated response can be inferred from that aggregate. We did not fetch the feed or inspect individual opportunities.

The adapter uses the same existing feed identity for **one** hypothetical, explicitly scoped board cycle in the America route. It requires a request reservation that the scheduler can recover independently, plus the collector's Ed25519 statement correlating exact order, radar, route, cycle UUID, request ID, full-feed scope, digest and observation window. The signer public key and reservation are trusted application inputs, not taken from a worker message. An HTTP 200, a recent match, or *any* live existing unscoped Buscar order cannot satisfy these conditions by itself. A positive result means **reviewable only**, never authorizes a write or records a closure.

    node --test america-capture.test.cjs

Tests use ephemeral keys and fake capture records, no connectors, network, datasets or secrets. No production trusted collector or request reservation registry has been added; do not retrofit a signature onto historical data or count this as a completed action. No cost, permission, schema or deployment change.
