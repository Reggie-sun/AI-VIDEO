#!/usr/bin/env python3
"""Validate and bind a GMI blind review to one exact local video artifact."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from ai_video.production.auto_production_control_plane import GmiBlindReview


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("review_json", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    artifact_sha256 = _sha256(args.video)
    payload = json.loads(args.review_json.read_text(encoding="utf-8"))
    required_fields = {"artifact_sha256", "review_scope", "verdict", "blocking_findings", "time_ranges", "audience_observations", "context_provided"}
    missing = sorted(required_fields - set(payload))
    if missing:
        raise SystemExit(f"GMI review missing required fields: {', '.join(missing)}")
    if payload.get("artifact_sha256") != artifact_sha256:
        raise SystemExit("GMI review artifact_sha256 does not match the exact video")
    if payload.get("review_scope") != "assembled":
        raise SystemExit("GMI review scope must be assembled")
    if type(payload.get("context_provided")) is not bool or payload["context_provided"] is not False:
        raise SystemExit("GMI review context_provided must be false")
    review = GmiBlindReview.model_validate(payload)
    rendered = json.dumps(review.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
