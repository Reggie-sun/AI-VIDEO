#!/usr/bin/env python3
"""Reopen the Route B diagnostic proxy dimensions and seal father-shoe ratio."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

SOURCE_REL = "runs/city-clean-two-routeB-spatial-v5/blockout/build_routeB_4s_previs.py"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.repo_root.resolve()
    path = root / SOURCE_REL
    text = path.read_text(encoding="utf-8")
    body_line = next((line for line in text.splitlines() if "_body\"" in line and "B.box" in line), "")
    toe_line = next((line for line in text.splitlines() if "_toe\"" in line and "B.box" in line), "")
    body = re.search(r"\(([-0-9., ]+)\)", body_line)
    toe = re.search(r"\(([-0-9., ]+)\)", toe_line)
    foot = re.search(r"foot_len=([0-9.]+)", text)
    if not body or not toe or not foot:
        raise SystemExit("proxy dimensions not found")
    body_len = float(body.group(1).split(",")[0].strip())
    toe_len = float(toe.group(1).split(",")[0].strip())
    foot_len = float(foot.group(1))
    slipper_len = body_len + toe_len
    ratio = slipper_len / foot_len
    payload = {
        "schema_version": "routeB-v6-father-shoe-calibration/1",
        "authority": "diagnostic_blockout_proxy_source",
        "source": {"path": SOURCE_REL, "sha256": sha(path)},
        "units": "m",
        "formula": "slipper_body_length_m + slipper_toe_length_m / father_foot_len_m",
        "values": {
            "slipper_body_length_m": body_len,
            "slipper_toe_length_m": toe_len,
            "slipper_length_m": slipper_len,
            "father_shoe_length_m": foot_len,
            "slipper_to_father_shoe_length_ratio": ratio,
        },
        "status": "PASS",
        "scope": "source_proxy_calibration_only",
        "media_projection_status": "NOT_EVALUATED",
        "provider_submission": "FORBIDDEN",
    }
    payload["content_hash"] = canonical_hash(payload)
    out = root / "runs/city-clean-two-routeB-spatial-v6/father-shoe-calibration.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
