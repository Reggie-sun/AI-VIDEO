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
        "optimization_evidence": {
            "artifact_sha256": sha,
            "gmi_artifact_sha256": sha,
            "gmi_scope": "assembled",
            "gmi_context_provided": False,
            "verdict": "FAIL",
        },
        "motion_evidence": {
            "source_kind": "dynamic_media",
            "verdict": "PASS",
            "blocking_findings": [],
            "time_ranges": [],
        },
        "require_motion_evidence": True,
        "assembly_verification": {
            "video_sha256": sha,
            "verdict": "pass",
            "timeline_sha256": "1" * 64,
            "render_report_sha256": "2" * 64,
            "answers_sha256": "3" * 64,
        },
        "require_assembly_verification": True,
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


def test_auto_production_gate_cli_blocks_unverified_json_pass_and_accepts_live_verify(tmp_path):
    import hashlib
    from ai_video.production.composition import resolve_composition
    from tests.production_project_factory import make_loaded_project_and_spec
    from tests.test_agent_harness_assembly import _write_plan, answers
    from tests.test_junction_review_gate import _make_video, _report

    sha = "b" * 64
    forged_payload = {
        "artifact_sha256": sha,
        "state_transitions": [{
            "transition_id": "shoe-source",
            "object_id": "shoe",
            "source_state": "rack",
            "transition": "place",
            "destination_state": "floor",
            "verdict": "PASS",
        }],
        "gmi_review": {
            "artifact_sha256": sha,
            "review_scope": "assembled",
            "verdict": "PASS",
            "blocking_findings": [],
            "time_ranges": [],
            "audience_observations": ["clear action"],
            "context_provided": False,
        },
        "optimization_evidence": {
            "artifact_sha256": sha,
            "gmi_artifact_sha256": sha,
            "gmi_scope": "assembled",
            "gmi_context_provided": False,
            "verdict": "PASS",
        },
        "motion_evidence": {
            "source_kind": "dynamic_media",
            "verdict": "PASS",
            "blocking_findings": [],
            "time_ranges": [],
        },
        "assembly_verification": {
            "video_sha256": sha,
            "verdict": "pass",
            "timeline_sha256": "1" * 64,
            "render_report_sha256": "2" * 64,
            "answers_sha256": "3" * 64,
        },
        "require_assembly_verification": True,
        "technical_media_pass": True,
        "repeated_failure_count": 0,
    }
    forged = tmp_path / "forged.json"
    forged.write_text(json.dumps(forged_payload), encoding="utf-8")
    blocked = subprocess.run(
        [sys.executable, "scripts/auto_production_gate.py", str(forged)],
        capture_output=True, text=True, check=True,
    )
    blocked_out = json.loads(blocked.stdout)
    assert blocked_out["decision"] == "not_evaluated"
    assert blocked_out["next_route"] == "evidence_repair"
    assert "unverified_json_cannot_certify_assembly_pass" in blocked_out["blockers"]

    partial = subprocess.run(
        [sys.executable, "scripts/auto_production_gate.py", str(forged), "--video", str(forged)],
        capture_output=True, text=True,
    )
    assert partial.returncode != 0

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

    video_sha = hashlib.sha256(video.read_bytes()).hexdigest()
    live_payload = dict(forged_payload)
    live_payload["artifact_sha256"] = video_sha
    live_payload["gmi_review"] = dict(forged_payload["gmi_review"], artifact_sha256=video_sha)
    live_json = tmp_path / "live.json"
    live_json.write_text(json.dumps(live_payload), encoding="utf-8")
    live = subprocess.run(
        [
            sys.executable, "scripts/auto_production_gate.py", str(live_json),
            "--video", str(video), "--timeline", str(timeline_path),
            "--render-report", str(report_path), "--answers", str(ans_path),
            "--deterministic-plan", str(plan_path),
        ],
        capture_output=True, text=True, check=True,
    )
    live_out = json.loads(live.stdout)
    assert live_out["decision"] == "ready_for_user_review"
    assert live_out["next_route"] == "user_review"
