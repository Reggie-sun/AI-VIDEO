# Director Layer Contract

Every Shot handoff must declare the state and evidence needed to continue into
the next Shot.

The contract is stored as `director-handoff/v1` and is checked by
`scripts/director_handoff_gate.py` before director preflight.

Each handoff contains:

- `exit_state` and `entry_state`
- a unique `transition_id`
- `predecessor_occurrence_id` for every Shot after the first
- `camera_path_or_static` and a camera receipt
- `camera_owner` with one bounded owner per Shot
- at least one `audio_event` with owner and receipt
- source, reference, state, camera, and audio receipt identifiers
- independent source, reference, and state chain identifiers

The CLI requires `--handoff-contract`; there is no implicit draft-only bypass.
The first Shot has no predecessor. Every later Shot must name the immediately
previous occurrence and repeat its predecessor `exit_state` as its own
`entry_state`.

`camera_motion.json`, a prompt statement, or a design rehearsal cannot satisfy
the real-media quality gate. After generation, the exact MP4, motion, audio,
state, GMI, and human receipts still enter the existing assembled control
plane and C1/C2 promotion policy.
