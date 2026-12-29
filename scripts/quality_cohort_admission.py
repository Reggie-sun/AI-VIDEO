#!/usr/bin/env python3
"""Evaluate whether exact media receipts are sufficient for a quality cohort."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from ai_video.production.quality_cohort_admission import evaluate_quality_cohort


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path)
    parser.add_argument("--required-candidates", type=int, default=3)
    parser.add_argument("--required-styles", type=int, default=3)
    parser.add_argument("--required-shot-classes", type=int, default=2)
    parser.add_argument(
        "--c2-evidence",
        type=Path,
        help="JSON receipt containing all C2 adoption confirmations",
    )
    args = parser.parse_args()
    c2_evidence = None
    if args.c2_evidence is not None:
        c2_evidence = json.loads(args.c2_evidence.read_text(encoding="utf-8"))
    decision = evaluate_quality_cohort(
        json.loads(args.matrix.read_text(encoding="utf-8")),
        required_candidates=args.required_candidates,
        required_styles=args.required_styles,
        required_shot_classes=args.required_shot_classes,
        c2_evidence=c2_evidence,
    )
    print(json.dumps(decision.model_dump(mode="json"), ensure_ascii=False, indent=2))
    return 0 if decision.decision == "admitted" and decision.can_adopt else 2


if __name__ == "__main__":
    raise SystemExit(main())
