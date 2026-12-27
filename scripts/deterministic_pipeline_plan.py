#!/usr/bin/env python3
"""Build a deterministic fallback timeline plan from exact state segments."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from ai_video.production.deterministic_pipeline import (
    DeterministicPipelineInput,
    build_deterministic_pipeline_plan,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_json", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    request = DeterministicPipelineInput.model_validate(
        json.loads(args.input_json.read_text(encoding="utf-8"))
    )
    plan = build_deterministic_pipeline_plan(request)
    args.output.write_text(
        json.dumps(plan.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
