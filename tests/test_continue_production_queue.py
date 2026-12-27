import hashlib
import json
import subprocess
import sys


def test_continue_queue_cli_persists_next_job(tmp_path):
    sha = "e" * 64
    candidate = {
        "artifact_sha256": sha,
        "state_transitions": [{
            "transition_id": "state", "object_id": "prop",
            "source_state": "a", "transition": "move",
            "destination_state": "b", "verdict": "FAIL",
        }],
        "gmi_review": {
            "artifact_sha256": sha, "review_scope": "assembled",
            "verdict": "FAIL", "blocking_findings": ["regression"],
            "time_ranges": ["00:01"], "audience_observations": ["repeat"],
            "context_provided": False,
        },
        "motion_evidence": {
            "source_kind": "dynamic_media", "verdict": "PASS",
            "blocking_findings": [], "time_ranges": [],
        },
        "technical_media_pass": True,
        "repeated_failure_count": 0,
    }
    source = tmp_path / "candidate.json"
    source.write_text(json.dumps(candidate), encoding="utf-8")
    queue = tmp_path / "queue.json"
    output = tmp_path / "result.json"
    subprocess.run([
        sys.executable, "scripts/continue_production_queue.py", "job-1", "city",
        str(source), "--queue", str(queue), "--output", str(output),
    ], check=True)
    result = json.loads(output.read_text())
    assert result["plan"]["action"] == "run_agent_repair"
    assert result["queue"]["active_job_id"].startswith("job-1:run-agent-repair:")
    assert queue.exists()
