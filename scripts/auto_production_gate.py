#!/usr/bin/env python3
"""Run the pure Agent-led auto-production control decision on a JSON input."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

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


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_live_assembly(args: argparse.Namespace, video_sha: str) -> dict:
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
        junction = report.get("junction_review") if isinstance(report.get("junction_review"), dict) else {}
        gaps = list(junction.get("evidence_gaps") or report.get("evidence_gaps") or ())
        spatial = report.get("spatial_compatibility")
        if isinstance(spatial, dict):
            for gap in spatial.get("gaps") or ():
                if gap not in gaps:
                    gaps.append(gap)
        evidence = {
            "video_sha256": report["video_sha256"],
            "verdict": report.get("verdict", "not_evaluated"),
            "timeline_sha256": report.get("timeline_sha256"),
            "render_report_sha256": report.get("render_report_sha256"),
            "answers_sha256": report.get("answers_sha256"),
            "deterministic_plan_sha256": report.get("deterministic_plan_sha256"),
            "evidence_gaps": gaps,
        }
        return AssemblyVerificationEvidence.model_validate(evidence).model_dump(mode="json")
    except (OSError, ValueError, KeyError) as exc:
        return {
            "video_sha256": video_sha,
            "verdict": "not_evaluated",
            "evidence_gaps": [f"assembly_verify_error:{type(exc).__name__}"],
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_json", type=Path)
    parser.add_argument("--video", type=Path)
    parser.add_argument("--timeline", type=Path)
    parser.add_argument("--render-report", type=Path)
    parser.add_argument("--answers", type=Path)
    parser.add_argument("--deterministic-plan", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    live_inputs = (args.video, args.timeline, args.render_report)
    if any(live_inputs) and not all(live_inputs):
        parser.error("--video, --timeline, and --render-report must be provided together")
    try:
        payload = json.loads(args.input_json.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("input JSON must be an object")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        result = AutoProductionDecision(
            decision="not_evaluated",
            can_submit_next=False,
            blockers=(f"optimization_policy:input_invalid:{type(exc).__name__}",),
            next_route="evidence_repair",
        )
        rendered = json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            print(rendered, end="")
        return 0
    live_verified = all(live_inputs)
    if live_verified:
        video_sha = _sha256(args.video)
        payload["artifact_sha256"] = video_sha
        payload["assembly_verification"] = _verify_live_assembly(args, video_sha)
        payload["require_assembly_verification"] = True
        gmi = payload.get("gmi_review") if isinstance(payload.get("gmi_review"), dict) else {}
        payload["optimization_evidence"] = {
            "artifact_sha256": video_sha,
            "gmi_artifact_sha256": gmi.get("artifact_sha256"),
            "gmi_scope": gmi.get("review_scope"),
            "gmi_context_provided": gmi.get("context_provided"),
            "verdict": gmi.get("verdict"),
        }
        payload["require_optimization_evidence"] = True
    try:
        candidate = AutoProductionInput.model_validate(payload)
    except (ValueError, TypeError) as exc:
        result = AutoProductionDecision(
            decision="not_evaluated",
            can_submit_next=False,
            blockers=(f"optimization_policy:input_invalid:{type(exc).__name__}",),
            next_route="evidence_repair",
        )
    else:
        result = evaluate_auto_production(candidate)
    if not live_verified and result.decision == "ready_for_user_review":
        result = AutoProductionDecision(
            decision="not_evaluated",
            can_submit_next=False,
            blockers=("unverified_json_cannot_certify_assembly_pass",),
            next_route="evidence_repair",
        )
    rendered = json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
