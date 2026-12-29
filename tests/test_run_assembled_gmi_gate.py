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
    assert "optimization_policy:gmi_fail" in result["blockers"]
    assert result["decision"] in {"deterministic_fallback_required", "not_evaluated"}
    if result["decision"] == "deterministic_fallback_required":
        assert result["next_route"] == "deterministic_pipeline"
    else:
        assert result["next_route"] == "evidence_repair"


def _base_state(tmp_path: Path, verdict: str = "PASS") -> Path:
    state = tmp_path / "state.json"
    state.write_text(json.dumps({
        "state_transitions": [{
            "transition_id": "prop",
            "object_id": "shoe",
            "source_state": "rack",
            "transition": "place",
            "destination_state": "floor",
            "verdict": verdict,
        }],
        "technical_media_pass": True,
        "repeated_failure_count": 0,
    }), encoding="utf-8")
    return state


def test_assembled_gate_blocks_gmi_when_assembly_missing_or_forged_flag_rejected(tmp_path):
    video = tmp_path / "assembled.mp4"
    video.write_bytes(Path("tests/fixtures/generated_video/fake-video.mp4").read_bytes())
    sha = hashlib.sha256(video.read_bytes()).hexdigest()
    state = _base_state(tmp_path)
    out = tmp_path / "decision.json"
    subprocess.run([
        sys.executable, "scripts/run_assembled_gmi_gate.py", str(video), str(state),
        "--output", str(out),
    ], check=True)
    result = json.loads(out.read_text())
    assert result["decision"] == "not_evaluated"
    assert result["next_route"] == "evidence_repair"
    assert "assembly_verification_missing" in result["blockers"]
    assert "optimization_policy:gmi_not_evaluated" in result["blockers"]
    assert not out.with_name(out.stem + ".gmi.json").exists()

    malformed_review = tmp_path / "malformed-review.json"
    malformed_review.write_text(json.dumps(None), encoding="utf-8")
    malformed_out = tmp_path / "malformed-decision.json"
    subprocess.run([
        sys.executable, "scripts/run_assembled_gmi_gate.py", str(video), str(state),
        "--review-json", str(malformed_review), "--output", str(malformed_out),
    ], check=True)
    malformed_result = json.loads(malformed_out.read_text())
    assert malformed_result["decision"] == "not_evaluated"
    assert malformed_result["next_route"] == "evidence_repair"
    assert any(item.startswith("optimization_policy:input_invalid") for item in malformed_result["blockers"])

    malformed_review.write_text("{", encoding="utf-8")
    malformed_json_out = tmp_path / "malformed-json-decision.json"
    subprocess.run([
        sys.executable, "scripts/run_assembled_gmi_gate.py", str(video), str(state),
        "--review-json", str(malformed_review), "--output", str(malformed_json_out),
    ], check=True)
    malformed_json_result = json.loads(malformed_json_out.read_text())
    assert malformed_json_result["decision"] == "not_evaluated"
    assert malformed_json_result["next_route"] == "evidence_repair"
    assert any(item.startswith("optimization_policy:input_invalid") for item in malformed_json_result["blockers"])

    verify_json = tmp_path / "verify-forged.json"
    verify_json.write_text(json.dumps({"video_sha256": sha, "verdict": "pass"}), encoding="utf-8")
    forged = subprocess.run([
        sys.executable, "scripts/run_assembled_gmi_gate.py", str(video), str(state),
        "--assembly-verify-json", str(verify_json), "--output", str(tmp_path / "forged.json"),
    ], capture_output=True, text=True)
    assert forged.returncode != 0
    assert "unrecognized arguments: --assembly-verify-json" in forged.stderr


def test_assembled_gate_rejects_63_char_source_sha_typo_before_gmi(tmp_path):
    video = tmp_path / "assembled.mp4"
    video.write_bytes(Path("tests/fixtures/generated_video/fake-video.mp4").read_bytes())
    sha = hashlib.sha256(video.read_bytes()).hexdigest()
    state = _base_state(tmp_path)
    evidence = tmp_path / "state-evidence.json"
    evidence.write_text(json.dumps({
        "artifact_sha256": sha,
        "source_shas": {
            "shot1a_v3": "2aa623050adf8ad65f9212e895319d953e65ccf109b619b17c9f3f9ebc47fff",
        },
    }), encoding="utf-8")
    out = tmp_path / "decision.json"
    subprocess.run([
        sys.executable, "scripts/run_assembled_gmi_gate.py", str(video), str(state),
        "--state-evidence-json", str(evidence), "--output", str(out),
    ], check=True)
    result = json.loads(out.read_text())
    assert result["decision"] == "not_evaluated"
    assert result["next_route"] == "evidence_repair"
    assert "state_evidence_source_sha_invalid:shot1a_v3" in result["blockers"]
    assert not out.with_name(out.stem + ".gmi.json").exists()


def test_assembled_gate_requires_spatial_plan_and_accepts_bound_pass(tmp_path):
    from ai_video.production.composition import resolve_composition
    from tests.production_project_factory import make_loaded_project_and_spec
    from tests.test_agent_harness_assembly import _write_plan, answers
    from tests.test_junction_review_gate import _make_video, _report

    loaded, spec = make_loaded_project_and_spec(tmp_path / "project")
    timeline = resolve_composition(loaded, spec, "0.7.103")
    video = tmp_path / "output.mp4"
    _make_video(video, frames=timeline.total_frames)
    timeline_path = tmp_path / "timeline.json"
    timeline_path.write_text(timeline.model_dump_json())
    report = _report(video, timeline)
    report.pop("timeline_frames")
    report_path = tmp_path / "render-report.json"
    report_path.write_text(json.dumps(report))
    assembly = dict(video=video, timeline=timeline_path, render_report=report_path)
    ans_path, _ = answers(assembly, tmp_path)
    plan_path = _write_plan(tmp_path, "spatial-plan.json", assembly)
    state = _base_state(tmp_path)

    # Multi-cut assembly without deterministic spatial plan must fail closed before GMI.
    out_missing_plan = tmp_path / "decision-missing-plan.json"
    subprocess.run([
        sys.executable, "scripts/run_assembled_gmi_gate.py", str(video), str(state),
        "--timeline", str(timeline_path), "--render-report", str(report_path),
        "--answers", str(ans_path), "--output", str(out_missing_plan),
    ], check=True)
    missing_plan_res = json.loads(out_missing_plan.read_text())
    assert missing_plan_res["decision"] == "not_evaluated"
    assert "assembly:missing_deterministic_spatial_plan" in missing_plan_res["blockers"]
    assert not out_missing_plan.with_name(out_missing_plan.stem + ".gmi.json").exists()

    sha = hashlib.sha256(video.read_bytes()).hexdigest()
    review = tmp_path / "review.json"
    review.write_text(json.dumps({
        "artifact_sha256": sha,
        "review_scope": "assembled",
        "verdict": "PASS",
        "blocking_findings": [],
        "time_ranges": [],
        "audience_observations": ["clear action flow"],
        "context_provided": False,
    }), encoding="utf-8")
    out = tmp_path / "decision.json"
    subprocess.run([
        sys.executable, "scripts/run_assembled_gmi_gate.py", str(video), str(state),
        "--timeline", str(timeline_path), "--render-report", str(report_path),
        "--answers", str(ans_path), "--deterministic-plan", str(plan_path),
        "--review-json", str(review), "--output", str(out),
    ], check=True)
    result = json.loads(out.read_text())
    assert not any(b.startswith("assembly") for b in result["blockers"])

    bad = subprocess.run([
        sys.executable, "scripts/run_assembled_gmi_gate.py", str(video), str(state),
        "--timeline", str(timeline_path), "--output", str(tmp_path / "bad.json"),
    ], capture_output=True, text=True)
    assert bad.returncode != 0
