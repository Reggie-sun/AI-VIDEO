import json
import subprocess
import sys


def test_auto_production_gate_cli_returns_deterministic_fallback(tmp_path):
    sha = "b" * 64
    payload = {
        "artifact_sha256": sha,
        "state_transitions": [{
            "transition_id": "shoe-source",
            "object_id": "shoe",
            "source_state": "rack",
            "transition": "remove",
            "destination_state": "floor",
            "verdict": "FAIL",
        }],
        "gmi_review": {
            "artifact_sha256": sha,
            "verdict": "FAIL",
            "blocking_findings": ["time regression"],
            "time_ranges": ["00:20-00:33"],
            "audience_observations": ["the action repeats"],
            "context_provided": False,
        },
        "motion_evidence": {
            "source_kind": "dynamic_media",
            "verdict": "PASS",
            "blocking_findings": [],
            "time_ranges": [],
        },
        "require_motion_evidence": True,
        "technical_media_pass": True,
        "repeated_failure_count": 2,
    }
    source = tmp_path / "input.json"
    source.write_text(json.dumps(payload), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "scripts/auto_production_gate.py", str(source)],
        capture_output=True,
        text=True,
        check=True,
    )
    output = json.loads(result.stdout)
    assert output["decision"] == "deterministic_fallback_required"
    assert output["next_route"] == "deterministic_pipeline"
