# Asset Layer Payload Fidelity

`PayloadFidelityReceipt` is created after the selected adapter has serialized its final payload and immediately before transport. It compares the authored prompt, reference order and required constraint texts against the actual payload.

A `PASS` receipt requires equal prompt hashes, no truncation, exact reference order, no missing constraint IDs and no conflict paths. The receipt is bound to the request hash and its own hash.

Receipts declare `binding_scope`. `offline_pre_transport` is diagnostic only and cannot unlock the preview gate. `transport_wire` is required for a provider-consumption PASS. The current contracts do not synthesize a wire receipt automatically. Callers must create it at the final adapter serialization boundary.

A transport receipt must include `wire_body_sha256`. An offline diagnostic receipt is never a provider gate PASS. Cross-gate callers should also compare request hash and constraint package hash against the semantic review receipt before production adoption.
