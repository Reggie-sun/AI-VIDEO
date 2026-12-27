#!/usr/bin/env python3
"""Run the assembled GMI review and route the exact candidate automatically."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from ai_video.production.auto_production_control_plane import (
    AutoProductionInput,
    evaluate_auto_production,
)
from ai_video.production.motion_evidence import extract_motion_evidence


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("state_json", type=Path)
    parser.add_argument("--review-json", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    review_path = args.review_json
    if review_path is None:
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
    payload = json.loads(args.state_json.read_text(encoding="utf-8"))
    payload["artifact_sha256"] = _sha256(args.video)
    payload["gmi_review"] = json.loads(review_path.read_text(encoding="utf-8"))
    payload["required_review_scope"] = "assembled"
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
    decision = evaluate_auto_production(AutoProductionInput.model_validate(payload))
    args.output.write_text(json.dumps(decision.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
