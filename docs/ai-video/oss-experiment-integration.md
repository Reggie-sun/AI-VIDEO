# OSS Experiment Integration

## Integrated boundary

The project uses external open-source tools as experiment and advisory layers.
They do not own promotion truth.

| Layer | Tool | Boundary |
| --- | --- | --- |
| Experiment protocol | StreamEval | `cases.jsonl`, `oracles.jsonl`, SHA-256 media manifest, run validation and replay |
| Generation shell | CineCrew / AI-Video-Factory | Jobs, artifacts, queue, prompt/model snapshots and partial reruns through a future provider adapter |
| Camera reference | Motion Previs Studio | Camera, pose, depth and `reference_video` bundles after Registry/SHA binding |
| Camera screening | camera-motion-language | Return-pan/drift advisory. `NEEDS_REVIEW` never becomes PASS |
| Take management | Circle Take | Exact MP4, prompt/seed comparison, local QC and reshoot lists |
| Trajectory benchmark | iWorld-Bench | Camera-following advisory for explicit trajectory inputs |

## StreamEval adapter

Use `scripts/stream_eval_adapter.py` to import a validated external run into
the existing cohort gate.

```bash
PYTHONPATH=src:. python scripts/stream_eval_adapter.py \
  --manifest manifest.json \
  --cases cases.jsonl \
  --oracles oracles.jsonl \
  --run-result run-result.json \
  --media-root . \
  --output stream-eval-admission.json
```

The adapter requires a validated `run-result.json` bound to the manifest by
`manifest_id`, `run_id`, and the manifest's recomputed SHA-256. It recomputes
every media SHA before creating candidates and uses no-follow file opens. It
rejects missing or duplicate joins, path escape, symlinked or empty media,
unsupported schema versions, SHA drift, missing case identity, and missing
change digest. Oracle files are expected outcomes only. Trusted receipts come
from the validated run result. The imported decision then goes through `quality_cohort_admission`,
which still requires the project rules for independent artifacts, shot classes,
held-out coverage, chain independence, failure baselines, GMI binding, human
GO, and C1/C2 adoption.

The adapter mirrors the project's minimum cohort gate of three pass artifacts,
three distinct styles, and two distinct shot classes. It does not invent a
full cross-product matrix requirement.

## License and isolation

MIT and Apache-2.0 tools may be connected through adapters after their own
dependency and NOTICE review. GPL/AGPL projects such as DreamLayer-Eval and
Narrascape remain separate processes or reference implementations. External
scores never bypass exact artifact SHA, blind GMI, human acceptance, or the
current fail-closed promotion policy.
