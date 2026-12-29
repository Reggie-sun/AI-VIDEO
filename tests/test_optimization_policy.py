from ai_video.production.optimization_policy import (
    C1Evidence,
    C2AdoptionEvidence,
    OptimizationPolicyDecision,
    OptimizationSingleCandidateEvidence,
    POLICY_DIGEST,
    POLICY_VERSION,
    evaluate_c1,
    evaluate_c2,
    evaluate_single_candidate,
)
import pytest

CAPABILITY_ID = "continuity-capability-v1"
CHANGE_DIGEST = "c" * 64


def _candidate(index: int, *, shot_class: str, held_out: bool = False) -> dict:
    return {
        "role": "pass",
        "artifact_sha256": f"{index:064x}",
        "shot_class": shot_class,
        "source_chain_id": f"source-{index}",
        "reference_chain_id": f"reference-{index}",
        "state_chain_id": f"state-{index}",
        "rubric_id": "continuity-v1",
        "held_out": held_out,
        "verdict": "PASS",
        "scope": "GLOBAL",
        "reason_codes": [],
    }


def _failure_baseline() -> dict:
    return {
        "role": "failure_baseline",
        "artifact_sha256": "f" * 64,
        "shot_class": "closeup",
        "source_chain_id": "baseline-source",
        "reference_chain_id": "baseline-reference",
        "state_chain_id": "baseline-state",
        "rubric_id": "continuity-v1",
        "held_out": False,
        "verdict": "FAIL",
        "scope": "LOCAL_ONLY",
        "reason_codes": ["NON_CONVERGED"],
    }


def _admitted_c1():
    return evaluate_c1({
        "capability_id": CAPABILITY_ID,
        "change_digest": CHANGE_DIGEST,
        "candidates": [
            _candidate(1, shot_class="closeup"),
            _candidate(2, shot_class="action", held_out=True),
            _candidate(3, shot_class="wide"),
            _failure_baseline(),
        ]
    })


def _c2_evidence(c1, **overrides):
    payload = {
        "capability_id": c1.capability_id,
        "change_digest": c1.change_digest,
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
    payload.update(overrides)
    return payload


def test_c1_admits_three_independent_passes_with_held_out_and_baseline():
    decision = _admitted_c1()
    assert decision.decision == "admitted"
    assert decision.verdict == "PASS"
    assert decision.scope == "GLOBAL"
    assert decision.next_route == "c2_review"
    assert decision.pass_count == 3
    assert decision.distinct_artifacts == 3
    assert decision.distinct_shot_classes == 3
    assert decision.held_out_pass_count == 1
    assert decision.failure_baseline_count == 1


def test_c1_requires_held_out_pass_and_failure_baseline():
    decision = evaluate_c1({
        "capability_id": CAPABILITY_ID,
        "change_digest": CHANGE_DIGEST,
        "candidates": [
            _candidate(1, shot_class="closeup"),
            _candidate(2, shot_class="action"),
            _candidate(3, shot_class="closeup"),
        ]
    })
    assert decision.decision == "blocked"
    assert decision.verdict == "NOT_EVALUATED"
    assert "held_out_pass_missing" in decision.blockers
    assert "failure_baseline_missing" in decision.blockers


def test_c1_blocks_reused_artifact_chain_and_rubric_mismatch():
    first = _candidate(1, shot_class="closeup")
    second = _candidate(1, shot_class="action", held_out=True)
    third = _candidate(3, shot_class="wide")
    third["rubric_id"] = "other-rubric"
    decision = evaluate_c1({
        "capability_id": CAPABILITY_ID,
        "change_digest": CHANGE_DIGEST,
        "candidates": [first, second, third, _failure_baseline()],
    })
    assert decision.decision == "blocked"
    assert "pass_artifacts_not_distinct" in decision.blockers
    assert "source_chain_reused" in decision.blockers
    assert "reference_chain_reused" in decision.blockers
    assert "state_chain_reused" in decision.blockers
    assert "rubric_mismatch" in decision.blockers


def test_c1_rejects_local_only_pass_candidate():
    candidate = _candidate(1, shot_class="closeup")
    candidate["scope"] = "LOCAL_ONLY"
    decision = evaluate_c1({
        "capability_id": CAPABILITY_ID,
        "change_digest": CHANGE_DIGEST,
        "candidates": [candidate, _candidate(2, shot_class="action", held_out=True), _candidate(3, shot_class="wide"), _failure_baseline()]
    })
    assert decision.decision == "blocked"
    assert decision.verdict == "NOT_EVALUATED"


def test_c1_rejects_failure_baseline_reusing_pass_artifact():
    baseline = _failure_baseline()
    baseline["artifact_sha256"] = _candidate(1, shot_class="closeup")["artifact_sha256"]
    decision = evaluate_c1({
        "capability_id": CAPABILITY_ID,
        "change_digest": CHANGE_DIGEST,
        "candidates": [
            _candidate(1, shot_class="closeup"),
            _candidate(2, shot_class="action", held_out=True),
            _candidate(3, shot_class="wide"),
            baseline,
        ],
    })
    assert decision.decision == "blocked"
    assert "failure_baseline_artifact_reused" in decision.blockers


def test_c1_invalid_input_fails_closed():
    decision = evaluate_c1({
        "capability_id": CAPABILITY_ID,
        "change_digest": CHANGE_DIGEST,
        "candidates": [{"artifact_sha256": "bad"}],
    })
    assert decision.decision == "blocked"
    assert decision.verdict == "NOT_EVALUATED"
    assert decision.blockers == ("c1_input_invalid",)
    assert decision.next_route == "evidence_repair"


def test_c2_requires_all_adoption_confirmations():
    decision = evaluate_c2(
        _admitted_c1(),
        _c2_evidence(_admitted_c1(), user_confirmed=False),
    )
    assert decision.decision == "blocked"
    assert decision.verdict == "NOT_EVALUATED"
    assert decision.can_adopt is False
    assert decision.blockers == ("c2:user_confirmed_missing",)


def test_c2_admits_only_after_all_confirmations():
    decision = evaluate_c2(
        _admitted_c1(),
        C2AdoptionEvidence.model_validate(_c2_evidence(_admitted_c1())),
    )
    assert decision.decision == "admitted"
    assert decision.verdict == "PASS"
    assert decision.scope == "GLOBAL"
    assert decision.can_adopt is True
    assert decision.next_route == "adopt"


def test_c2_blocks_when_c1_is_not_admitted():
    decision = evaluate_c2(
        evaluate_c1({
            "capability_id": CAPABILITY_ID,
            "change_digest": CHANGE_DIGEST,
            "candidates": [],
        }),
        _c2_evidence(evaluate_c1({
            "capability_id": CAPABILITY_ID,
            "change_digest": CHANGE_DIGEST,
            "candidates": [],
        })),
    )
    assert decision.decision == "blocked"
    assert decision.blockers == ("c1_not_admitted",)
    assert decision.next_route == "c1_repair"


def test_c2_rejects_policy_or_cohort_digest_drift():
    c1 = _admitted_c1()
    for field, expected in (
        ("capability_id", "different-capability"),
        ("change_digest", "d" * 64),
        ("policy_digest", "0" * 64),
        ("cohort_digest", "1" * 64),
    ):
        decision = evaluate_c2(c1, _c2_evidence(c1, **{field: expected}))
        assert decision.decision == "blocked"
        assert decision.next_route == "c1_repair"
        assert any(
            any(token in blocker for token in ("mismatch", "drift"))
            for blocker in decision.blockers
        )


def test_c2_rejects_reused_receipt_hashes():
    c1 = _admitted_c1()
    evidence = _c2_evidence(c1)
    evidence["owner_receipt_sha256"] = evidence["regression_receipt_sha256"]
    decision = evaluate_c2(c1, evidence)
    assert decision.decision == "blocked"
    assert decision.blockers == ("c2_input_invalid",)


def test_single_candidate_gate_binds_exact_gmi_and_routes_fail_closed():
    evidence = OptimizationSingleCandidateEvidence(
        artifact_sha256="a" * 64,
        gmi_artifact_sha256="a" * 64,
        gmi_scope="assembled",
        gmi_context_provided=False,
        verdict="PASS",
    )
    accepted = evaluate_single_candidate(evidence)
    assert accepted.decision == "accepted"
    assert accepted.can_proceed is True
    assert accepted.scope == "LOCAL_ONLY"

    mismatch = evaluate_single_candidate(evidence.model_copy(update={"gmi_artifact_sha256": "b" * 64}))
    assert mismatch.decision == "blocked"
    assert mismatch.next_route == "evidence_repair"
    assert "gmi_artifact_identity_mismatch" in mismatch.blockers

    failed = evaluate_single_candidate(evidence.model_copy(update={"verdict": "FAIL"}))
    assert failed.decision == "blocked"
    assert failed.next_route == "agent_repair"
    assert "gmi_fail" in failed.blockers


def test_policy_identity_is_stable():
    assert POLICY_VERSION == "optimization-policy-v1"
    assert len(POLICY_DIGEST) == 64
    assert C1Evidence.model_validate({
        "capability_id": CAPABILITY_ID,
        "change_digest": CHANGE_DIGEST,
        "candidates": (),
    }).candidates == ()


def test_policy_decision_rejects_digest_drift():
    payload = _admitted_c1().model_dump(mode="json")
    payload["policy_digest"] = "0" * 64
    with pytest.raises(ValueError, match="digest mismatch"):
        OptimizationPolicyDecision.model_validate(payload)
