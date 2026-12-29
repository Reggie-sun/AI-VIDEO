#!/usr/bin/env python3
"""Run the assembled GMI review and route the exact candidate automatically."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[1]
for _entry in (str(REPO_ROOT), str(REPO_ROOT / "src")):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

from ai_video.production.auto_production_control_plane import (
    AssemblyVerificationEvidence,
    AutoProductionDecision,
    AutoProductionInput,
    evaluate_auto_production,
)
from ai_video.production.motion_evidence import extract_motion_evidence

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _write_decision(path: Path, decision: AutoProductionDecision) -> None:
    path.write_text(
        json.dumps(decision.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _validate_state_evidence(path: Path, video_sha: str) -> list[str]:
    blockers: list[str] = []
    try:
        evidence = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"state_evidence_unreadable:{type(exc).__name__}"]
    if not isinstance(evidence, dict):
        return ["state_evidence_invalid_shape"]
    if evidence.get("artifact_sha256") != video_sha:
        blockers.append("state_evidence_artifact_sha_mismatch")
    source_shas = evidence.get("source_shas")
    if source_shas is not None:
        if not isinstance(source_shas, dict):
            blockers.append("state_evidence_source_shas_invalid")
        else:
            for key, value in source_shas.items():
                if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
                    blockers.append(f"state_evidence_source_sha_invalid:{key}")
    return blockers


def _assembly_evidence_from_report(report: dict) -> dict:
    junction_review = report.get("junction_review") if isinstance(report.get("junction_review"), dict) else {}
    gaps = list(junction_review.get("evidence_gaps") or report.get("evidence_gaps") or ())
    spatial = report.get("spatial_compatibility")
    if isinstance(spatial, dict):
        for gap in spatial.get("gaps") or ():
            if gap not in gaps:
                gaps.append(gap)
    candidate = {
        "video_sha256": report["video_sha256"],
        "verdict": report.get("verdict", "not_evaluated"),
        "timeline_sha256": report.get("timeline_sha256"),
        "render_report_sha256": report.get("render_report_sha256"),
        "answers_sha256": report.get("answers_sha256"),
        "deterministic_plan_sha256": report.get("deterministic_plan_sha256"),
        "evidence_gaps": gaps,
    }
    return AssemblyVerificationEvidence.model_validate(candidate).model_dump(mode="json")


def _resolve_assembly_evidence(args: argparse.Namespace, video_sha: str) -> dict | None:
    if not (args.timeline and args.render_report):
        return None
    from scripts.agent_harness_assembly import verify_assembly

    try:
        report = verify_assembly(
            video=args.video,
            timeline=args.timeline,
            render_report=args.render_report,
            answers=args.answers,
            deterministic_plan=args.deterministic_plan,
            require_spatial_plan=True,
        )
        return _assembly_evidence_from_report(report)
    except (OSError, ValueError, KeyError) as exc:
        return {
            "video_sha256": video_sha,
            "verdict": "not_evaluated",
            "evidence_gaps": [f"assembly_verify_error:{type(exc).__name__}"],
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("state_json", type=Path)
    parser.add_argument("--review-json", type=Path)
    parser.add_argument("--timeline", type=Path)
    parser.add_argument("--render-report", type=Path)
    parser.add_argument("--answers", type=Path)
    parser.add_argument("--deterministic-plan", type=Path)
    parser.add_argument("--require-assembly-verification", action="store_true")
    parser.add_argument("--state-evidence-json", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if bool(args.timeline) != bool(args.render_report):
        parser.error("--timeline and --render-report must be provided together")

    video_sha = _sha256(args.video)
    if args.state_evidence_json is not None:
        drift_blockers = _validate_state_evidence(args.state_evidence_json, video_sha)
        if drift_blockers:
            _write_decision(
                args.output,
                AutoProductionDecision(
                    decision="not_evaluated",
                    can_submit_next=False,
                    blockers=tuple(dict.fromkeys(drift_blockers)),
                    next_route="evidence_repair",
                ),
            )
            return 0

    assembly_payload = _resolve_assembly_evidence(args, video_sha)
    assembly_ok = (
        assembly_payload is not None
        and assembly_payload.get("verdict") == "pass"
        and assembly_payload.get("video_sha256") == video_sha
    )

    review_path = args.review_json
    if review_path is None and assembly_ok:
        review_path = args.output.with_name(args.output.stem + ".gmi.json")
        subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts/run_gmi_blind_review.py"),
                str(args.video),
                "--output", str(review_path),
            ],
            check=True,
        )
    try:
        payload = json.loads(args.state_json.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("state JSON must be an object")
        if review_path is not None:
            review_payload = json.loads(review_path.read_text(encoding="utf-8"))
        else:
            review_payload = None
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        _write_decision(
            args.output,
            AutoProductionDecision(
                decision="not_evaluated",
                can_submit_next=False,
                blockers=(f"optimization_policy:input_invalid:{type(exc).__name__}",),
                next_route="evidence_repair",
            ),
        )
        return 0
    payload["artifact_sha256"] = video_sha
    if review_path is not None:
        payload["gmi_review"] = review_payload
    else:
        payload["gmi_review"] = {
            "artifact_sha256": video_sha,
            "review_scope": "assembled",
            "verdict": "NOT_EVALUATED",
            "blocking_findings": [],
            "time_ranges": [],
            "audience_observations": [],
            "context_provided": False,
        }
    gmi_payload = payload.get("gmi_review") if isinstance(payload.get("gmi_review"), dict) else {}
    payload["optimization_evidence"] = {
        "artifact_sha256": video_sha,
        "gmi_artifact_sha256": gmi_payload.get("artifact_sha256"),
        "gmi_scope": gmi_payload.get("review_scope"),
        "gmi_context_provided": gmi_payload.get("context_provided"),
        "verdict": gmi_payload.get("verdict"),
    }
    payload["require_optimization_evidence"] = True
    payload["required_review_scope"] = "assembled"
    payload["require_assembly_verification"] = True
    payload["assembly_verification"] = assembly_payload
    # MotionEvidence is derived from the exact candidate every run. Caller-supplied
    # motion receipts have no artifact identity or freshness and cannot bypass
    # the technical motion check. If the local extractor is unavailable, keep a
    # structured NOT_EVALUATED receipt instead of crashing or trusting stale data.
    try:
        payload["motion_evidence"] = extract_motion_evidence(args.video).evidence.model_dump(mode="json")
    except Exception as exc:
        payload["motion_evidence"] = {
            "source_kind": "dynamic_media",
            "verdict": "NOT_EVALUATED",
            "blocking_findings": [f"motion_evidence_unavailable:{type(exc).__name__}"],
            "time_ranges": [],
        }
    payload["require_motion_evidence"] = True
    try:
        candidate = AutoProductionInput.model_validate(payload)
    except (ValidationError, ValueError) as exc:
        decision = AutoProductionDecision(
            decision="not_evaluated",
            can_submit_next=False,
            blockers=(f"optimization_policy:input_invalid:{type(exc).__name__}",),
            next_route="evidence_repair",
        )
    else:
        decision = evaluate_auto_production(candidate)
    _write_decision(args.output, decision)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
