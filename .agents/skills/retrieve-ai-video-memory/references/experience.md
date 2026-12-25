# Experience Scope

Use `experience` for reusable runtime lessons, actual failures, recovery
evidence, Provider/model observations, continuity work, media-quality findings,
and prior production decisions recorded under `docs/record_for_agent/`.

The same scope includes `docs/record_for_agent/learning/**/*.md` as
`authority=advisory_learning` and `document_kind=learning_claim`. These files
answer what the project currently claims to know from multiple exact sources;
they remain advisory and must expose confirmation/adoption state. Ordinary
records continue to answer what happened and retain
`authority=advisory_experience`. Records marked `retrieval: retired` are not
indexed. Auto-generated `runs/<run_id>/SUMMARY.md` files are not indexed; read
one directly only when a record cites that exact run.

## Query Shape

Build a compact query from the current task:

```text
<surface or provider> <failure/quality/decision> <important identifier>
```

Useful examples include:

- `H3 cross-shot identity continuity terminal frame`
- `Seedance fetched candidate native audio failure`
- `ProductionStateCommitter recovery unknown outcome`

Run (prefer `.venv/bin/python` so `chromadb>=1.0` matches the local shards; plain `python` works when `.venv` is activated):

```bash
.venv/bin/python -m scripts.agent_memory --scope experience search \
  "<task-specific query>" --top-k 8 --json
```

This command queries the experience shard, refreshing it incrementally first
when it trails the records. Stale last-good fragments appear only when that
bounded refresh cannot run; they are explicitly tagged and their shard is queued
for detached refresh. Missing/legacy layout or a library-incompatible shard
returns exit `3` after queueing exact materialization.
Follow the parent skill's non-blocking result rules and never run a foreground
recovery build.

Prefer one precise query. A second query is justified only when the first
reveals a distinct historical term, owner, or failure signature needed by the
task. Do not broaden merely because the result abstains.

## Interpretation

- `authority=advisory_experience` records lived project lessons, not current
  runtime truth.
- `authority=advisory_learning` is a scoped, revisable synthesis. Reopen the
  claim, verify its exact supporting/counter evidence, active/pending lanes,
  candidate checkpoint confirmation, adoption state, supersession, and current
  target before relying on it.
- Reopen the returned `source` before relying on a specific claim, path,
  receipt, hash, or historical outcome.
- Recheck current code, tests, manifests, receipts, and runtime evidence before
  acting on retrieved history.
