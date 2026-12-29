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
        "optimization_evidence": {
            "artifact_sha256": sha,
            "gmi_artifact_sha256": sha,
            "gmi_scope": "assembled",
            "gmi_context_provided": False,
            "verdict": "FAIL",
        },
        "motion_evidence": {
            "source_kind": "dynamic_media", "verdict": "PASS",
            "blocking_findings": [], "time_ranges": [],
        },
        "assembly_verification": {
            "video_sha256": sha,
            "verdict": "pass",
            "timeline_sha256": "1" * 64,
            "render_report_sha256": "2" * 64,
            "answers_sha256": "3" * 64,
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


def test_continue_queue_cli_rejects_overwriting_queue_with_report(tmp_path):
    candidate = {
        "artifact_sha256": "e" * 64,
        "state_transitions": [{
            "transition_id": "state", "object_id": "prop", "source_state": "a",
            "transition": "move", "destination_state": "b", "verdict": "PASS",
        }],
        "gmi_review": {
            "artifact_sha256": "e" * 64, "review_scope": "assembled",
            "verdict": "PASS", "blocking_findings": [], "time_ranges": [],
            "audience_observations": [], "context_provided": False,
        },
        "motion_evidence": {
            "source_kind": "dynamic_media", "verdict": "PASS",
            "blocking_findings": [], "time_ranges": [],
        },
        "assembly_verification": {
            "video_sha256": "e" * 64,
            "verdict": "pass",
            "timeline_sha256": "1" * 64,
            "render_report_sha256": "2" * 64,
            "answers_sha256": "3" * 64,
        },
        "technical_media_pass": True,
        "repeated_failure_count": 0,
    }
    source = tmp_path / "candidate.json"
    source.write_text(json.dumps(candidate), encoding="utf-8")
    queue = tmp_path / "queue.json"
    result = subprocess.run([
        sys.executable, "scripts/continue_production_queue.py", "job-1", "city",
        str(source), "--queue", str(queue), "--output", str(queue),
    ], capture_output=True, text=True)
    assert result.returncode != 0
    assert "must be different files" in result.stderr
