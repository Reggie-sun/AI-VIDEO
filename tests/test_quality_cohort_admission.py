import json
import subprocess
import sys

from ai_video.production.quality_cohort_admission import evaluate_quality_cohort


SHA = "a" * 64


def candidate(style: str):
    return {
        "style": style,
        "artifact_sha256": SHA,
        "gmi_verdict": "PASS",
        "gmi_scope": "assembled",
        "gmi_context_provided": False,
        "state_verdict": "PASS",
        "motion_verdict": "PASS",
        "audio_verdict": "PASS",
        "technical_media_pass": True,
        "full_av_1x": True,
        "human_go": True,
    }


def test_quality_cohort_requires_real_receipts_and_styles():
    decision = evaluate_quality_cohort({"candidates": [candidate("city")]})
    assert decision.decision == "blocked"
    assert "cohort_count:1<3" in decision.blockers
    assert "distinct_styles:1<3" in decision.blockers


def test_quality_cohort_admits_three_independent_style_receipts():
    decision = evaluate_quality_cohort({"candidates": [candidate("city"), candidate("anime"), candidate("wuxia")]})
    assert decision.decision == "admitted"


def test_current_style_matrix_is_blocked(tmp_path):
    matrix = tmp_path / "matrix.json"
    matrix.write_text(json.dumps({"candidates": []}), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "scripts/quality_cohort_admission.py", str(matrix)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert json.loads(result.stdout)["decision"] == "blocked"


def test_nested_receipt_shape_is_diagnosed():
    raw = {
        "style": "city", "artifact_sha256": SHA,
        "gmi": {"review_scope": "assembled", "context_provided": False, "verdict": "NOT_EVALUATED"},
        "state": {"verdict": "NOT_EVALUATED"},
        "motion": {"verdict": "NOT_EVALUATED"},
        "audio": {"verdict": "NOT_EVALUATED"},
        "technical": {"pass": False},
        "human_review": {"full_av_1x": False, "decision": "NOT_EVALUATED"},
    }
    decision = evaluate_quality_cohort({"candidates": [raw]})
    assert "candidate:city:gmi:NOT_EVALUATED" in decision.blockers
    assert "candidate:city:human_go_missing" in decision.blockers
