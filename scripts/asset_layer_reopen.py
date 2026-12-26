"""Local, offline evidence checks for the frozen asset pilot. Print summaries only."""

import argparse
import json
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import ValidationError

from ai_video.canvas_planning import canvas_feedback_context
from ai_video.errors import AiVideoError
from ai_video.production._generation_feedback_reader import load_generation_execution_binding
from ai_video.production._video_project_reader import load_video_request_receipt
from ai_video.production.jimeng_contracts import dispatch_matches_request
from ai_video.production.models import RecoveryDisposition
from ai_video.production.paths import _read_regular_file_nofollow
from ai_video.production.project import load_production_project
from ai_video.production.shot_continuity_source_operator import _production_tree_hash
from ai_video.production.state_commit import ProductionStateCommitter
from ai_video.production.unsubmitted_retarget_references import validate_owner_models
from scripts.jimeng_reference_replay import _reopen_base


_ROOT = Path(__file__).resolve().parents[1]
_RAINY = ("20260823-v1", "20260823-v2", "20260823-v3", "20260823-v4", "20260823-v5",
          "20260824-v6", "20260825-v7", "20260825-v8", "20260826-v9")


def _require(condition):
    if not condition:
        raise ValueError("Frozen evidence does not match.")


def _error(exc):
    return exc.code.value if isinstance(exc, AiVideoError) else type(exc).__name__


def _record_rejection(row, check, exc):
    row[f"{check}_error"] = _error(exc)
    while isinstance(exc, AiVideoError):
        exc = exc.__cause__
    if isinstance(exc, ValidationError):
        row.update({check: "FAIL", "rejected_model": exc.title})


def _json(path):
    return json.loads(_read_regular_file_nofollow(path, contained_by=_ROOT).data)


def _images(bundle, attempt):
    request = load_video_request_receipt(bundle.root, attempt.video_generation_state.request)
    dispatch = ProductionStateCommitter(bundle.root).read_jimeng_dispatch(attempt.attempt_id)
    _require(dispatch.request_fingerprint == request.desired_generation_fingerprint
             and dispatch_matches_request(dispatch, request) and not request.media_bindings)
    for image in request.image_bindings:
        local = _read_regular_file_nofollow(bundle.asset_paths[image.asset_id], contained_by=bundle.root)
        _require(local.file_sha256 == image.asset_sha256)
    return request.image_bindings


def _owner_change(current, source, audit):
    retained = {a.attempt_id: a for a in current.manifest.attempts}
    correction = retained["S05-reference-owner-correction-006"]
    successor = retained["shizhen-S05-qualification-attempt-006"]
    before, after = (_reopen_base(current, a) for a in (correction, successor))
    binding = load_generation_execution_binding(current.root, source.video_generation_state.execution_binding)
    registered = {a.asset_id: a.sha256 for a in before.registry.assets}
    owners = {e.asset_id: e.canonical_owner_id for e in binding.projection.requirement.asset_evidence
              if e.role.value == "identity" and registered.get(e.asset_id) == e.asset_sha256}
    validate_owner_models(before, after, owners)
    evidence = audit / "S05-repair-006"
    intent = _json(evidence / "S05-intent.json")
    refs = [r for r in intent["generation"]["references"] if r["role"] == "character_reference"]
    blocker = _json(evidence / "reference-owner-blocker.json")
    lost = [{"asset_id": r["asset_id"], "owner_id": r["owner_id"]} for r in refs
            if not any(c.character_id == r["owner_id"] and r["asset_id"] in c.reference_asset_ids
                       for c in before.characters)]
    _require(before.project.revision == 6 and after.project.revision == 7
             and before.registry == after.registry and len(refs) == 8 and len(lost) == 5
             and len(blocker["new_asset_ids"]) == 3
             and blocker["new_paid_video_submits"] == 0 and blocker["new_permit"] is False
             and lost == blocker["missing_owner_relations"]
             and all(owners.get(r["asset_id"]) == r["owner_id"] for r in lost)
             and set(blocker["new_asset_ids"]) == set(before.asset_paths) - set(_reopen_base(current, source).asset_paths))
    try:
        canvas_feedback_context(loaded=before, row=intent, policy=binding.policy)
    except ValueError as exc:
        _require(str(exc) == "character reference needs one exact selected owner")
    else:
        raise ValueError("Expected the original owner rejection.")
    context = canvas_feedback_context(loaded=after, row=intent, policy=binding.policy)
    restored = {(r.asset_id, r.canonical_owner_id) for r in context["context"].canonical_character_references}
    _require(restored == {(r["asset_id"], r["owner_id"]) for r in refs})
    result = _json(evidence / "reconciliation-result.json")
    later = _json(audit / "S05-repair-007/post-media-gate-007.json")
    _require(successor.paid_provider_state.phase.value == result["paid_phase"] == "known_no_effect"
             and result["prior_unknown_receipt_retained"] and result["actual_cost_microunits"] == 0
             and later["verdict"] == "NOT_EVALUATED")
    return dict(checked=len(refs), missing_before=len(lost), missing_after=0,
                added_assets=len(blocker["new_asset_ids"]), paid_phase=result["paid_phase"],
                later_verdict=later["verdict"])


def _shizhen():
    root = _ROOT / "runs/shizhen-episode01-jimeng25-20261025-001"
    audit = root / "live-action-regeneration-01"
    inventory = _json(audit / "identity-reference-audit/canonical-reference-inventory.json")
    summary = {}
    for name in ("trial-S01-v3", "trial-S05-v1", "trial-S06-v1"):
        entry, = [e for e in inventory if e["root"] == name]
        bundle = load_production_project(root / name / "project.yaml")
        images = []
        if "latest_attempt" in entry:
            source, = [a for a in bundle.manifest.attempts if a.attempt_id == entry["latest_attempt"]]
            base = _reopen_base(bundle, source)
            images = [(i.asset_id, i.asset_sha256) for i in _images(base, source)]
            _require(images == [(v["id"], v["sha256"]) for v in entry["actual_images"]])
        else:
            _require(not any(a.video_generation_state for a in bundle.manifest.attempts))
            base = bundle
        actor, = [c for c in base.characters if c.character_id == "linxu"]
        hashes = {a.asset_id: a.sha256 for a in base.registry.assets}
        _require(base.project.revision == entry["project_revision"]
                 and [(i, hashes[i]) for i in actor.reference_asset_ids]
                 == [(r["id"], r["sha256"]) for r in entry["reference_assets"]])
        summary[name] = dict(revision=base.project.revision, direct=[sha for _, sha in images],
                             character=[hashes[i] for i in actor.reference_asset_ids])
        if name == "trial-S05-v1":
            summary["owner_replay"] = _owner_change(bundle, source, audit)
    return summary


def _iris():
    root = _ROOT / "outputs/ai-city-takeover/ep01/v4"
    anchor = _json(root / "face/selection.json")["anchor"]["sha256"]
    _require(_read_regular_file_nofollow(root / "face/IRIS-anchor-F1a.png", contained_by=root).file_sha256 == anchor)
    graph = defaultdict(set)
    for log in (root.parents[1] / "logs/runs.md", *root.rglob("runs.md")):
        for line in _read_regular_file_nofollow(log, contained_by=_ROOT).data.decode().splitlines():
            if not line.startswith("- `{"):
                continue
            item = json.loads(line.strip().removeprefix("- `").removesuffix("`"))
            if item.get("status") == "delivered" and Path(item["dest"]).suffix.lower() in {
                    ".png", ".jpeg", ".jpg", ".webp"}:
                graph[item["sha256"]].add(tuple(r["sha256"] for r in item.get("refs", ())))

    def trace(child, visiting):
        if child == anchor:
            return 1
        edges = graph.get(child, set())
        # Fail closed on a cycle or conflicting records. Unknown branches prove nothing.
        _require(child not in visiting and len(edges) <= 1)
        return sum(trace(parent, visiting | {child}) for parent in set(next(iter(edges), ())))

    result = {}
    for take in ("MO01-o-3", "MO02-o-2", "MO03-o-2"):
        bundle = load_production_project(root / "pilot" / f"sd-{take}" / take[:4] / "project/project.yaml")
        attempt, = [a for a in bundle.manifest.attempts if a.operation == "video_generation"]
        binding, = _images(bundle, attempt)
        _require(binding.role == "first_frame")
        image = binding.asset_sha256
        paths = trace(image, set())
        _require(image != anchor and paths > 0 and anchor in next(iter(graph[image])))
        if take == "MO01-o-3":
            _require(image == _read_regular_file_nofollow(
                root / "board/plates/p001-w1.png", contained_by=root).file_sha256)
        result[take] = dict(image=image, paths_to_anchor=paths)
    return result


def _rainy_station(version):
    source = _ROOT / "runs" / f"shot-continuity-rainy-station-p0-{version}" / "production"
    row = {"version": version, "reader": "NOT_EVALUATED", "prepared": "NOT_EVALUATED",
           "recovery": "NOT_EVALUATED"}
    _require(source.resolve(strict=True) == source)
    original = _production_tree_hash(source)
    # No caller-provided destination. Never give recover() a path in the real run.
    with TemporaryDirectory(prefix="asset-p0-", dir="/tmp") as temporary:
        copy = Path(temporary) / "production"
        shutil.copytree(source, copy, symlinks=True)
        _require(copy.resolve(strict=True) == copy and _production_tree_hash(copy) == original)
        owner = ProductionStateCommitter(copy)
        manifest = owner._read_manifest()
        pointer = manifest.active_p0_qualification_prepared
        _require(pointer is not None)
        row.update(before=manifest.manifest_revision, schema=manifest.schema_version,
                   pointer=pointer.content_hash, attempts=len(manifest.attempts))
        try:
            _require(load_production_project(copy / "project.yaml").manifest == manifest)
            row["reader"] = "PASS"
        except (AiVideoError, OSError, ValueError) as exc:
            _record_rejection(row, "reader", exc)
        try:
            receipt, stacks, policies, _, inputs = owner.reopen_p0_qualification_prepared()
            sources = owner.reopen_p0_qualification_source_stacks()
            _require(receipt.content_hash == pointer.content_hash)
            row.update(prepared="PASS", inputs=len(inputs), policies=len(policies), sources=len(sources),
                       candidates=[s.materialization_status for s in stacks])
        except (AiVideoError, OSError, ValueError) as exc:
            _record_rejection(row, "prepared", exc)
        row["read_unchanged"] = _production_tree_hash(copy) == original
        if row["read_unchanged"]:
            try:
                result = owner.recover()
                after = load_production_project(copy / "project.yaml").manifest
                selected = after.active_p0_qualification_prepared
                active = {i.path: i.sha256 for i in result.items if i.disposition is RecoveryDisposition.ACTIVE}
                row["dispositions"] = dict(Counter(i.disposition.value for i in result.items))
                _require(selected is not None and selected.content_hash == row.get("pointer")
                         and active.get(selected.path) == selected.file_sha256
                         and row["before"] == result.manifest_revision_before
                         and after.manifest_revision == result.manifest_revision_after)
                row["recovery"] = "PASS"
            except (AiVideoError, OSError, ValueError) as exc:
                _record_rejection(row, "recovery", exc)
        row["after"] = owner._read_manifest().manifest_revision
        row["copy_unchanged"] = _production_tree_hash(copy) == original
    row["source_unchanged"] = _production_tree_hash(source) == original
    row["tree_sha256"] = original
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=("all", "selection", "p0"), default="all")
    scope = parser.parse_args().scope
    forbidden = Counter()

    def deny_effects(event, _args):
        if event.startswith(("socket.", "subprocess.")) or event in {"os.system", "os.exec", "os.posix_spawn"}:
            forbidden[event] += 1
            raise PermissionError("No network or external process in this check.")

    sys.addaudithook(deny_effects)
    failed = False
    if scope != "p0":
        for label, check in (("F2", _shizhen), ("F3", _iris)):
            try:
                print(json.dumps({label: check()}, sort_keys=True))
            except (AiVideoError, OSError, ValueError, KeyError, TypeError) as exc:
                failed = True
                print(json.dumps({"sample": label, "status": "NOT_EVALUATED", "error": _error(exc)}))
    for version in (() if scope == "selection" else _RAINY):
        try:
            row = _rainy_station(version)
            if (row["reader"] != "PASS" or row["prepared"] != "PASS" or row["recovery"] != "PASS"
                    or not row["copy_unchanged"] or not row["source_unchanged"]):
                failed = True
            print(json.dumps(row, sort_keys=True))
        except (AiVideoError, OSError, ValueError) as exc:
            failed = True
            print(json.dumps({"version": version, "status": "NOT_EVALUATED", "error": _error(exc)}))
    print(json.dumps({"blocked_io": dict(forbidden)}))
    return int(failed or bool(forbidden))


if __name__ == "__main__":
    raise SystemExit(main())
