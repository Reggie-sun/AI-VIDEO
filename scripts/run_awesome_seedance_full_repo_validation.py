#!/usr/bin/env python3
"""Run the pinned upstream compatibility validation in isolation."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import time

from ai_video.production.awesome_seedance_compat import run_upstream_validate_plan
from ai_video.production.awesome_seedance_full_repo import verify_full_repository_inventory


ROOT = Path(__file__).resolve().parents[1]
PINNED = ROOT / "third_party/awesome-seedance/67df3707a4f25f860088790fb0a74d8f99a50cbb"
INVENTORY = PINNED.parent / "FULL_INVENTORY-67df3707a4f25f860088790fb0a74d8f99a50cbb.json"


def run() -> dict[str, object]:
    inventory = verify_full_repository_inventory(PINNED, INVENTORY)
    plan = {
        "duration_seconds": 4,
        "references": [{"id": "Image1"}],
        "shots": [{
            "id": 1,
            "start": 0,
            "end": 4,
            "action": "walk",
            "camera": "wide",
            "audio": "steps",
            "entry_state": "outside",
            "exit_state": "door",
            "references": ["Image1"],
        }],
    }
    parity = run_upstream_validate_plan(plan, repository_root=PINNED)
    started = time.monotonic()
    upstream = subprocess.run(
        ["npm", "test"],
        cwd=PINNED,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    return {
        "schema_version": "awesome-seedance-full-validation/1",
        "repository": inventory.repository,
        "commit": inventory.commit,
        "inventory_sha256": inventory.inventory_sha256,
        "file_count": len(inventory.files),
        "compat_plan_parity": parity.as_dict(),
        "upstream_test_returncode": upstream.returncode,
        "upstream_test_duration_seconds": round(time.monotonic() - started, 3),
        "upstream_test_stdout_tail": upstream.stdout[-12000:],
        "upstream_test_stderr_tail": upstream.stderr[-12000:],
        "canonical_execution_owner": "ProductionStateCommitter",
        "provider_execution_owner": "JimengVideoProvider/JimengCliTransport",
    }


if __name__ == "__main__":
    result = run()
    output = PINNED.parent / "FULL_VALIDATION_RECEIPT-67df3707a4f25f860088790fb0a74d8f99a50cbb.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "inventory_sha256": result["inventory_sha256"],
        "file_count": result["file_count"],
        "compat_passed": result["compat_plan_parity"]["passed"],
        "upstream_test_returncode": result["upstream_test_returncode"],
        "receipt": str(output),
    }, ensure_ascii=False))
