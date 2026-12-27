import hashlib
import json
import subprocess
import sys
from pathlib import Path


def test_assembled_gate_routes_exact_fail_candidate(tmp_path):
    video = tmp_path / "assembled.mp4"
    video.write_bytes((Path("tests/fixtures/generated_video/fake-video.mp4")).read_bytes())
    sha = hashlib.sha256(video.read_bytes()).hexdigest()
    state = tmp_path / "state.json"
    state.write_text(json.dumps({
        "state_transitions": [{
            "transition_id": "prop",
            "object_id": "shoe",
            "source_state": "rack",
            "transition": "remove",
            "destination_state": "floor",
            "verdict": "FAIL",
        }],
        "technical_media_pass": True,
        "motion_evidence": {
            "source_kind": "dynamic_media",
            "verdict": "PASS",
            "blocking_findings": [],
            "time_ranges": [],
        },
        "repeated_failure_count": 2,
    }), encoding="utf-8")
    review = tmp_path / "review.json"
    review.write_text(json.dumps({
        "artifact_sha256": sha,
        "review_scope": "assembled",
        "verdict": "FAIL",
        "blocking_findings": ["time regression"],
        "time_ranges": ["00:20-00:33"],
        "audience_observations": ["the action repeats"],
        "context_provided": False,
    }), encoding="utf-8")
    out = tmp_path / "decision.json"
    subprocess.run([
        sys.executable, "scripts/run_assembled_gmi_gate.py", str(video), str(state),
        "--review-json", str(review), "--output", str(out),
    ], check=True)
    result = json.loads(out.read_text())
    assert result["decision"] in {"deterministic_fallback_required", "not_evaluated"}
    if result["decision"] == "deterministic_fallback_required":
        assert result["next_route"] == "deterministic_pipeline"
    else:
        assert result["next_route"] == "evidence_repair"
