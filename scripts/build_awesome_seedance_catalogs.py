#!/usr/bin/env python3
"""Materialize rights-bound skill and case catalogs for the pinned corpus."""

from __future__ import annotations

import json
from pathlib import Path

from ai_video.production.awesome_seedance_compat import build_case_catalog, build_skill_catalog
from ai_video.production.awesome_seedance_full_repo import verify_full_repository_inventory


ROOT = Path(__file__).resolve().parents[1]
PINNED = ROOT / "third_party/awesome-seedance/67df3707a4f25f860088790fb0a74d8f99a50cbb"
INVENTORY = PINNED / "FULL_INVENTORY.json"
OUTPUT_ROOT = ROOT / "third_party/awesome-seedance"


def run() -> dict[str, object]:
    inventory = verify_full_repository_inventory(PINNED, INVENTORY)
    common = {
        "repository": inventory.repository,
        "commit": inventory.commit,
        "inventory_sha256": inventory.inventory_sha256,
    }
    cases = {**common, "schema_version": "awesome-seedance-case-catalog/1", "entries": build_case_catalog(PINNED)}
    skills = {**common, "schema_version": "awesome-seedance-skill-catalog/1", "entries": build_skill_catalog(PINNED)}
    case_path = OUTPUT_ROOT / "CASE_CATALOG-67df3707a4f25f860088790fb0a74d8f99a50cbb.json"
    skill_path = OUTPUT_ROOT / "SKILL_CATALOG-67df3707a4f25f860088790fb0a74d8f99a50cbb.json"
    case_path.write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    skill_path.write_text(json.dumps(skills, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "inventory_sha256": inventory.inventory_sha256,
        "case_count": len(cases["entries"]),
        "skill_count": len(skills["entries"]),
        "case_catalog": str(case_path),
        "skill_catalog": str(skill_path),
    }


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
