#!/usr/bin/env python3
"""Import a validated StreamEval run into the project's fail-closed cohort gate.

StreamEval owns experiment execution, replay, and media-manifest validation.
This adapter owns the boundary into ``quality_cohort_admission``. External
scores never become promotion truth by themselves.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
import sys

if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from ai_video.production.quality_cohort_admission import evaluate_quality_cohort


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"{path}:{line_number} must contain an object")
        rows.append(value)
    return rows


def _schema(payload: Any, kind: str) -> None:
    if not isinstance(payload, dict):
        raise ValueError(f"{kind} must be an object with schema_version")
    version = payload.get("schema_version")
    allowed = {"1", "stream-eval/v1", f"stream-eval-{kind}/v1"}
    if version not in allowed:
        raise ValueError(f"{kind}: unsupported schema_version")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rows(payload: Any, *keys: str) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for key in keys:
            value = payload.get(key)
            if isinstance(value, list):
                return [row for row in value if isinstance(row, dict)]
    return []


def _index(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = row.get("case_id") or row.get("id") or row.get("case") or row.get("sample_id")
        if isinstance(key, str) and key:
            if key in result:
                raise ValueError(f"duplicate id: {key}")
            result[key] = row
        else:
            raise ValueError("case/oracle/run row is missing an id")
    return result


def _merge(*values: Any) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for value in values:
        if isinstance(value, dict):
            merged.update(value)
    return merged


def _canonical_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_.:-]*", value):
        raise ValueError(f"{label}: canonical id required")
    return value


def _candidate(entry: dict[str, Any], case: dict[str, Any], oracle: dict[str, Any], run: dict[str, Any], actual_sha: str) -> dict[str, Any]:
    # Oracle content is expected evidence only. It is never copied into the
    # candidate receipts that can influence quality admission.
    base = _merge(case, entry)
    nested = _merge(
        run.get("candidate"),
        run.get("receipts"),
    )
    if nested:
        base = _merge(base, nested)
    gmi = _merge(base.get("gmi"), base.get("gmi_review"))
    state = _merge(base.get("state"), base.get("state_receipt"))
    motion = _merge(base.get("motion"), base.get("motion_receipt"))
    audio = _merge(base.get("audio"), base.get("audio_receipt"))
    technical = _merge(base.get("technical"), base.get("technical_media"))
    human = _merge(base.get("human_review"), base.get("human"))
    if gmi:
        base.update(
            gmi_verdict=gmi.get("verdict"),
            gmi_scope=gmi.get("review_scope"),
            gmi_artifact_sha256=gmi.get("artifact_sha256"),
            gmi_context_provided=gmi.get("context_provided"),
        )
    if state:
        base["state_verdict"] = state.get("verdict")
    if motion:
        base["motion_verdict"] = motion.get("verdict")
    if audio:
        base["audio_verdict"] = audio.get("verdict")
    if technical:
        base["technical_media_pass"] = technical.get("pass")
    if human:
        base["full_av_1x"] = human.get("full_av_1x")
        base["human_go"] = human.get("human_go", human.get("decision") == "GO")
    return {
        **base,
        "style": base.get("style", base.get("visual_style", "stream_eval")),
        "artifact_sha256": actual_sha,
        "shot_class": base.get("shot_class", "unknown"),
        "source_chain_id": base.get("source_chain_id", base.get("source_id", "missing-source-chain")),
        "reference_chain_id": base.get("reference_chain_id", base.get("reference_id", "missing-reference-chain")),
        "state_chain_id": base.get("state_chain_id", base.get("state_id", "missing-state-chain")),
        "rubric_id": base.get("rubric_id", "stream-eval-rubric"),
        "held_out": bool(base.get("held_out", False)),
        "role": base.get("role", "pass"),
        "reason_codes": tuple(base.get("reason_codes", ())),
        "gmi_verdict": base.get("gmi_verdict"),
        "gmi_scope": base.get("gmi_scope"),
        "gmi_artifact_sha256": base.get("gmi_artifact_sha256"),
        "gmi_context_provided": base.get("gmi_context_provided"),
        "state_verdict": base.get("state_verdict"),
        "motion_verdict": base.get("motion_verdict"),
        "audio_verdict": base.get("audio_verdict"),
        "technical_media_pass": base.get("technical_media_pass"),
        "full_av_1x": base.get("full_av_1x"),
        "human_go": base.get("human_go"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--oracles", type=Path, required=True)
    parser.add_argument("--run-result", type=Path, required=True)
    parser.add_argument("--media-root", type=Path, default=Path.cwd())
    parser.add_argument("--c2-evidence", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    adapter_blockers: list[str] = []
    try:
        manifest = _json(args.manifest)
        _schema(manifest, "manifest")
        cases_payload = _json(args.cases) if args.cases.suffix == ".json" else {"schema_version": "1", "rows": _jsonl(args.cases)}
        oracles_payload = _json(args.oracles) if args.oracles.suffix == ".json" else {"schema_version": "1", "rows": _jsonl(args.oracles)}
        run_result = _json(args.run_result)
        _schema(cases_payload, "cases")
        _schema(oracles_payload, "oracles")
        _schema(run_result, "run-result")
        cases = _index(_rows(cases_payload, "cases", "rows", "entries"))
        oracles = _index(_rows(oracles_payload, "oracles", "rows", "entries"))
        runs = _index(_rows(run_result, "results", "runs", "entries"))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        payload = {"adapter": "stream_eval_adapter/v1", "decision": "blocked", "adapter_blockers": [f"input_invalid:{type(exc).__name__}"]}
        args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 2

    entries = _rows(manifest, "artifacts", "media", "entries")
    if not entries:
        adapter_blockers.append("manifest_artifacts_missing")
    seen_manifest_ids: set[str] = set()
    candidates: list[dict[str, Any]] = []
    capability_id = manifest.get("capability_id", "stream-eval-import")
    change_digest = manifest.get("change_digest")
    if not isinstance(capability_id, str) or not capability_id.strip():
        adapter_blockers.append("capability_id_missing")
        capability_id = "stream-eval-import"
    if not isinstance(change_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", change_digest):
        adapter_blockers.append("change_digest_missing")
        change_digest = "0" * 64

    media_root = args.media_root.resolve()
    run_status = run_result.get("status") if isinstance(run_result, dict) else None
    if run_result.get("validated") is not True and run_status not in {"validated", "ok", "passed"}:
        adapter_blockers.append("run_result_not_validated")
    try:
        manifest_sha256 = _sha256(args.manifest)
    except OSError:
        manifest_sha256 = ""
        adapter_blockers.append("manifest_unreadable")
    manifest_id = manifest.get("manifest_id") if isinstance(manifest, dict) else None
    run_id = run_result.get("run_id") if isinstance(run_result, dict) else None
    if not isinstance(manifest_id, str) or not manifest_id:
        adapter_blockers.append("manifest_id_missing")
    if not isinstance(run_id, str) or not run_id:
        adapter_blockers.append("run_id_missing")
    elif manifest_id != run_result.get("manifest_id"):
        adapter_blockers.append("manifest_run_binding_mismatch")
    if run_result.get("manifest_sha256") != manifest_sha256:
        adapter_blockers.append("run_manifest_sha256_mismatch")

    for index, entry in enumerate(entries):
        case_id = entry.get("case_id") or entry.get("id") or entry.get("case")
        if not isinstance(case_id, str) or not case_id:
            adapter_blockers.append(f"artifact:{index}:case_id_missing")
            continue
        if case_id in seen_manifest_ids:
            adapter_blockers.append(f"artifact:{case_id}:duplicate_manifest_id")
            continue
        seen_manifest_ids.add(case_id)
        relative = entry.get("path") or entry.get("media_path") or entry.get("file")
        expected = entry.get("sha256") or entry.get("artifact_sha256")
        if not isinstance(relative, str) or not isinstance(expected, str):
            adapter_blockers.append(f"artifact:{case_id}:path_or_sha_missing")
            continue
        if Path(relative).is_absolute() or ".." in Path(relative).parts:
            adapter_blockers.append(f"artifact:{case_id}:path_escape")
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            adapter_blockers.append(f"artifact:{case_id}:sha256_invalid")
            continue
        raw_media = media_root / Path(relative)
        media = raw_media.resolve()
        if not media.is_relative_to(media_root) or raw_media.is_symlink() or not media.is_file() or media.stat().st_size == 0:
            adapter_blockers.append(f"artifact:{case_id}:media_missing")
            continue
        if case_id not in cases or case_id not in oracles or case_id not in runs:
            adapter_blockers.append(f"artifact:{case_id}:join_missing")
            continue
        try:
            actual = _sha256(media)
        except OSError:
            adapter_blockers.append(f"artifact:{case_id}:media_unreadable")
            continue
        if actual != expected:
            adapter_blockers.append(f"artifact:{case_id}:sha256_mismatch")
            continue
        style_value = entry.get("style_id") or cases[case_id].get("style_id") or entry.get("style") or cases[case_id].get("style")
        shot_class_value = entry.get("shot_class_id") or cases[case_id].get("shot_class_id") or entry.get("shot_class") or cases[case_id].get("shot_class")
        try:
            style_value = _canonical_id(style_value, f"artifact:{case_id}:style")
            shot_class_value = _canonical_id(shot_class_value, f"artifact:{case_id}:shot_class")
        except ValueError as exc:
            adapter_blockers.append(str(exc))
            continue
        candidate = _candidate(entry, cases[case_id], oracles[case_id], runs[case_id], actual)
        candidate["style"] = style_value
        candidate["shot_class"] = shot_class_value
        candidates.append(candidate)

    cohort_payload = {
        "capability_id": capability_id,
        "change_digest": change_digest,
        "candidates": candidates,
    }
    c2 = _json(args.c2_evidence) if args.c2_evidence else None
    decision = evaluate_quality_cohort(cohort_payload, required_candidates=3, required_styles=3, required_shot_classes=2, c2_evidence=c2)
    output = {
        "adapter": "stream_eval_adapter/v1",
        "manifest": str(args.manifest),
        "cases": str(args.cases),
        "oracles": str(args.oracles),
        "run_result": str(args.run_result),
        "stream_eval_run_validated": True,
        "adapter_blockers": adapter_blockers,
        "quality_cohort": decision.model_dump(mode="json"),
        "decision": "blocked" if adapter_blockers or decision.decision != "admitted" else "admitted",
    }
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if output["decision"] == "admitted" and decision.can_adopt else 2


if __name__ == "__main__":
    raise SystemExit(main())
