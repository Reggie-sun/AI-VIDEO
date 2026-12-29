import json
import subprocess
import sys

from ai_video.production.quality_cohort_admission import evaluate_quality_cohort
from ai_video.production.optimization_policy import POLICY_DIGEST, POLICY_VERSION

CAPABILITY_ID = "continuity-capability-v1"
CHANGE_DIGEST = "c" * 64


def matrix(candidates):
    return {
        "capability_id": CAPABILITY_ID,
        "change_digest": CHANGE_DIGEST,
        "candidates": candidates,
    }


matrix_payload = matrix


def candidate(
    index: int,
    *,
    shot_class: str,
    held_out: bool = False,
    role: str = "pass",
    gmi_verdict: str = "PASS",
):
    return {
        "style": f"style-{index}",
        "artifact_sha256": f"{index:064x}",
        "shot_class": shot_class,
        "source_chain_id": f"source-{index}",
        "reference_chain_id": f"reference-{index}",
        "state_chain_id": f"state-{index}",
        "rubric_id": "rubric-v1",
        "held_out": held_out,
        "role": role,
        "reason_codes": () if role == "pass" else ("CONFOUNDED",),
        "gmi_verdict": gmi_verdict,
        "gmi_scope": "assembled",
        "gmi_artifact_sha256": f"{index:064x}",
        "gmi_context_provided": False,
        "state_verdict": "PASS" if role == "pass" else "FAIL",
        "motion_verdict": "PASS" if role == "pass" else "FAIL",
        "audio_verdict": "PASS" if role == "pass" else "FAIL",
        "technical_media_pass": role == "pass",
        "full_av_1x": role == "pass",
        "human_go": role == "pass",
    }


def admitted_candidates():
    return [
        candidate(1, shot_class="closeup"),
        candidate(2, shot_class="wide"),
        candidate(3, shot_class="closeup", held_out=True),
        candidate(4, shot_class="wide", role="failure_baseline", gmi_verdict="FAIL"),
    ]


def test_quality_cohort_requires_real_receipts_and_policy_evidence():
    decision = evaluate_quality_cohort(matrix([candidate(1, shot_class="closeup")]))
    assert decision.decision == "blocked"
    assert "cohort_count:1<3" in decision.blockers
    assert "policy:pass_artifacts:1<3" in decision.blockers
    assert "policy:held_out_pass_missing" in decision.blockers
    assert "policy:failure_baseline_missing" in decision.blockers


def test_policy_floor_cannot_be_lowered_by_callers():
    decision = evaluate_quality_cohort(
        matrix([candidate(1, shot_class="closeup")]),
        required_candidates=1,
        required_shot_classes=1,
    )
    assert decision.decision == "blocked"
    assert "policy:pass_artifacts:1<3" in decision.blockers
    assert "policy:shot_classes:1<2" in decision.blockers


def test_quality_cohort_admits_three_independent_passes_two_shot_classes_and_baseline():
    decision = evaluate_quality_cohort(matrix(admitted_candidates()))
    assert decision.decision == "admitted"
    assert decision.policy_decision == "admitted"
    assert decision.distinct_shot_classes == 2
    assert decision.held_out_pass_count == 1
    assert decision.failure_baseline_count == 1


def test_quality_cohort_blocks_reused_independence_chain():
    candidates = admitted_candidates()
    candidates[2]["state_chain_id"] = candidates[0]["state_chain_id"]
    decision = evaluate_quality_cohort(matrix(candidates))
    assert decision.decision == "blocked"
    assert "policy:state_chain_reused" in decision.blockers


def test_quality_cohort_requires_gmi_exact_artifact_binding():
    candidates = admitted_candidates()
    candidates[0]["gmi_artifact_sha256"] = "b" * 64
    decision = evaluate_quality_cohort(matrix(candidates))
    assert decision.decision == "blocked"
    assert "candidate:style-1:gmi_artifact_identity_mismatch" in decision.blockers


def test_quality_cohort_blocks_without_held_out_pass():
    candidates = admitted_candidates()
    candidates[2]["held_out"] = False
    decision = evaluate_quality_cohort(matrix(candidates))
    assert decision.decision == "blocked"
    assert "policy:held_out_pass_missing" in decision.blockers


def test_quality_cohort_c2_requires_all_adoption_confirmations():
    c1 = evaluate_quality_cohort(matrix(admitted_candidates()))
    c2 = {
        "capability_id": CAPABILITY_ID,
        "change_digest": CHANGE_DIGEST,
        "policy_version": POLICY_VERSION,
        "policy_digest": POLICY_DIGEST,
        "cohort_digest": c1.cohort_digest,
        "regression_tests_passed": True,
        "regression_receipt_sha256": "1" * 64,
        "spec_skill_updated": True,
        "spec_skill_receipt_sha256": "2" * 64,
        "independent_review_passed": True,
        "independent_review_receipt_sha256": "3" * 64,
        "user_confirmed": True,
        "user_confirmation_receipt_sha256": "4" * 64,
        "owner_verified": True,
        "owner_receipt_sha256": "5" * 64,
    }
    decision = evaluate_quality_cohort(
        matrix(admitted_candidates()), c2_evidence=c2
    )
    assert decision.decision == "admitted"
    assert decision.can_adopt is True
    assert decision.next_route == "adopt"

    blocked = evaluate_quality_cohort(
        matrix(admitted_candidates()),
        c2_evidence={**c2, "owner_verified": False},
    )
    assert blocked.decision == "blocked"
    assert blocked.can_adopt is False
    assert "policy:c2:owner_verified_missing" in blocked.blockers


def test_legacy_style_constraint_remains_available():
    candidates = admitted_candidates()
    for item in candidates:
        item["style"] = "city"
    decision = evaluate_quality_cohort(matrix(candidates), required_styles=3)
    assert decision.decision == "blocked"
    assert "distinct_styles:1<3" in decision.blockers


def test_legacy_style_floor_remains_default_api_behavior():
    candidates = admitted_candidates()
    for item in candidates:
        item["style"] = "city"
    decision = evaluate_quality_cohort(matrix(candidates))
    assert decision.decision == "blocked"
    assert "distinct_styles:1<3" in decision.blockers


def test_current_matrix_is_blocked(tmp_path):
    matrix = tmp_path / "matrix.json"
    matrix.write_text(json.dumps(matrix_payload([])), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "scripts/quality_cohort_admission.py", str(matrix)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert json.loads(result.stdout)["decision"] == "blocked"


def test_cli_can_complete_c2_adoption(tmp_path):
    matrix = tmp_path / "matrix.json"
    matrix.write_text(json.dumps(matrix_payload(admitted_candidates())), encoding="utf-8")
    c1 = evaluate_quality_cohort(matrix_payload(admitted_candidates()))
    c2 = tmp_path / "c2.json"
    c2.write_text(
        json.dumps({
            "capability_id": CAPABILITY_ID,
            "change_digest": CHANGE_DIGEST,
            "policy_version": POLICY_VERSION,
            "policy_digest": POLICY_DIGEST,
            "cohort_digest": c1.cohort_digest,
            "regression_tests_passed": True,
            "regression_receipt_sha256": "1" * 64,
            "spec_skill_updated": True,
            "spec_skill_receipt_sha256": "2" * 64,
            "independent_review_passed": True,
            "independent_review_receipt_sha256": "3" * 64,
            "user_confirmed": True,
            "user_confirmation_receipt_sha256": "4" * 64,
            "owner_verified": True,
            "owner_receipt_sha256": "5" * 64,
        }),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            sys.executable,
            "scripts/quality_cohort_admission.py",
            str(matrix),
            "--c2-evidence",
            str(c2),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["can_adopt"] is True
    assert payload["next_route"] == "adopt"


def test_cli_c1_only_never_returns_adoption_success(tmp_path):
    matrix = tmp_path / "matrix.json"
    matrix.write_text(json.dumps(matrix_payload(admitted_candidates())), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "scripts/quality_cohort_admission.py", str(matrix)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    payload = json.loads(result.stdout)
    assert payload["policy_decision"] == "admitted"
    assert payload["can_adopt"] is False


def test_nested_receipt_shape_is_diagnosed():
    raw = candidate(1, shot_class="closeup")
    raw.update(
        {
            "gmi": {"artifact_sha256": raw["artifact_sha256"], "review_scope": "assembled", "context_provided": False, "verdict": "NOT_EVALUATED"},
            "state": {"verdict": "NOT_EVALUATED"},
            "motion": {"verdict": "NOT_EVALUATED"},
            "audio": {"verdict": "NOT_EVALUATED"},
            "technical": {"pass": False},
            "human_review": {"full_av_1x": False, "decision": "NOT_EVALUATED"},
        }
    )
    for key in (
        "gmi_verdict", "gmi_scope", "gmi_context_provided", "state_verdict",
        "motion_verdict", "audio_verdict", "technical_media_pass", "full_av_1x", "human_go",
    ):
        raw.pop(key, None)
    decision = evaluate_quality_cohort(matrix([raw]))
    assert "candidate:style-1:gmi_verdict_missing" not in decision.blockers
    assert "candidate:style-1:gmi:NOT_EVALUATED" in decision.blockers
    assert "candidate:style-1:human_go_missing" in decision.blockers


def test_malformed_nested_receipt_fails_closed_without_traceback():
    raw = candidate(1, shot_class="closeup")
    raw.update({"gmi": None, "state": {}, "motion": {}, "audio": {}, "technical": {}, "human_review": {}})
    decision = evaluate_quality_cohort(matrix([raw]))
    assert decision.decision == "blocked"
    assert any("candidate:0:invalid" in blocker for blocker in decision.blockers)


def test_non_object_candidate_fails_closed_without_traceback():
    decision = evaluate_quality_cohort(matrix(["malformed"]))
    assert decision.decision == "blocked"
    assert "candidate:0:invalid:non_object" in decision.blockers


def test_malformed_nested_receipt_is_rejected_even_with_top_level_fields():
    raw = candidate(1, shot_class="closeup")
    raw.update({"gmi": None, "state": {}, "motion": {}, "audio": {}, "technical": {}, "human_review": {}})
    decision = evaluate_quality_cohort(matrix([raw]))
    assert decision.decision == "blocked"
    assert any("candidate:0:invalid:ValueError" in blocker for blocker in decision.blockers)


def test_failure_baseline_still_requires_blind_exact_gmi_binding():
    candidates = admitted_candidates()
    candidates[-1]["gmi_artifact_sha256"] = "0" * 64
    candidates[-1]["gmi_context_provided"] = True
    decision = evaluate_quality_cohort(matrix(candidates))
    assert decision.decision == "blocked"
    assert "candidate:style-4:gmi_artifact_identity_mismatch" in decision.blockers
    assert "candidate:style-4:gmi_context" in decision.blockers
