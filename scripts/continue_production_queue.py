#!/usr/bin/env python3
"""Evaluate one candidate and persist the next continuous production job."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from ai_video.production.auto_production_control_plane import AutoProductionInput
from ai_video.production.continuous_production_orchestrator import (
    ProductionQueueItem,
    append_continuation,
    plan_continuation,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job_id")
    parser.add_argument("direction")
    parser.add_argument("candidate_json", type=Path)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.queue.resolve() == args.output.resolve():
        parser.error("--queue and --output must be different files")
    candidate = AutoProductionInput.model_validate(
        json.loads(args.candidate_json.read_text(encoding="utf-8"))
    )
    item = ProductionQueueItem(
        job_id=args.job_id,
        direction=args.direction,
        candidate=candidate,
    )
    plan = plan_continuation(item)
    queue = append_continuation(args.queue, plan)
    args.output.write_text(
        json.dumps({"plan": plan.model_dump(mode="json"), "queue": queue.model_dump(mode="json")}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
