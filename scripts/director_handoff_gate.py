#!/usr/bin/env python3
"""Validate the director Shot handoff contract without invoking a provider."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from pydantic import ValidationError

from ai_video.production.director_handoff import DirectorHandoffDraft


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    try:
        payload = json.loads(args.draft.read_text(encoding="utf-8"))
        draft = DirectorHandoffDraft.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValidationError, ValueError) as exc:
        result = {
            "decision": "blocked",
            "can_submit": False,
            "blockers": [f"handoff_invalid:{type(exc).__name__}"],
            "next_route": "evidence_repair",
        }
    else:
        result = {
            "decision": "pass",
            "can_submit": True,
            "schema_version": draft.schema_version,
            "handoff_count": len(draft.handoffs),
            "blockers": [],
            "next_route": "director_preflight",
        }
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if result["can_submit"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
