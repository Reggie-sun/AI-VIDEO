# Superpowers Scope

Use `superpowers` only when the task needs historical architecture, specs,
tradeoffs, phase intent, or an earlier rejected design recorded under
`docs/superpowers/specs/`. Executed implementation plans (`plans/`) and
work-specific production packages (`artifacts/`) are not indexed; open them
directly when a task names one.

Do not select this scope merely because the task is large. Current accepted
contracts, code, tests, runtime baseline, and user instructions remain higher
authority than historical design artifacts.

## Query Shape

Name the architectural surface and the decision being investigated:

```text
<owner or contract> <invariant/tradeoff> <phase or failure mode>
```

Useful examples include:

- `ProductionStateCommitter single writer recovery contract`
- `ResolvedTimeline canonical timing alternate path`
- `generated video provider lifecycle unknown outcome`

Run (prefer `.venv/bin/python` so `chromadb>=1.0` matches the local shards; plain `python` works when `.venv` is activated):

```bash
.venv/bin/python -m scripts.agent_memory --scope superpowers search \
  "<task-specific query>" --top-k 8 --json
```

This command queries the dedicated `superpowers` shard, refreshing it
incrementally first when it trails the specs. Stale last-good fragments appear
only when that bounded refresh cannot run; they are tagged and queue only that
shard for detached refresh. Missing or
legacy layout, or a library-incompatible shard, returns exit `3` after queueing
exact materialization. Follow the parent skill's non-blocking result rules and
never run a foreground recovery build.

## Interpretation

- Every hit has historical design/plan authority. It is evidence of what was
  proposed or reasoned about, not proof that runtime implementation exists.
- Reopen the exact `source` and distinguish spec, plan, roadmap, and accepted
  contract status before using a claim.
- A hit cannot authorize implementation, Provider execution, schema changes,
  migration, activation, push, or release.
- When historical design conflicts with current executable behavior, report
  the conflict and follow current code/tests plus canonical repository rules.
