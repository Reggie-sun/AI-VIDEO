from __future__ import annotations
import pytest
from ai_video.production.asset_payload_fidelity import PayloadFidelityReceipt, create_payload_fidelity_receipt

def test_final_payload_passes_when_prompt_and_reference_order_match():
    prompt = "same task; show failure; keep both sides balanced"
    receipt = create_payload_fidelity_receipt(
        request_hash="a" * 64,
        expected_prompt=prompt,
        actual_payload={"native_prompt": prompt, "reference_order": [{"asset_id": "scene"}, {"asset_id": "workflow"}]},
        expected_reference_order=("scene", "workflow"),
        expected_constraints={"fairness": "keep both sides balanced"},
    )
    assert receipt.status == "DIAGNOSTIC_ONLY"
    assert receipt.receipt_hash != "0" * 64

def test_missing_constraint_fails():
    receipt = create_payload_fidelity_receipt(
        request_hash="a" * 64,
        expected_prompt="same task; show failure",
        actual_payload={"native_prompt": "same task", "reference_order": []},
        expected_constraints={"failure": "show failure"},
    )
    assert receipt.status == "FAIL"
    assert receipt.missing_constraint_ids == ("failure",)

def test_reference_reorder_fails():
    receipt = create_payload_fidelity_receipt(
        request_hash="a" * 64,
        expected_prompt="same task",
        actual_payload={"native_prompt": "same task", "reference_order": [{"asset_id": "workflow"}, {"asset_id": "scene"}]},
        expected_reference_order=("scene", "workflow"),
    )
    assert receipt.status == "FAIL"
    assert receipt.reordered_references is True

def test_truncation_fails():
    receipt = create_payload_fidelity_receipt(
        request_hash="a" * 64,
        expected_prompt="same task with a long authored constraint",
        actual_payload={"native_prompt": "same task"},
    )
    assert receipt.status == "FAIL"
    assert receipt.truncated_prompt is True

def test_invalid_pass_receipt_rejected():
    with pytest.raises(ValueError):
        PayloadFidelityReceipt.create(
            request_hash="a" * 64,
            expected_prompt_sha256="b" * 64,
            actual_prompt_sha256="c" * 64,
            payload_sha256="d" * 64,
            expected_prompt_utf16_units=1,
            actual_prompt_utf16_units=1,
            status="PASS",
        )


def test_transport_scope_is_explicit():
    receipt = create_payload_fidelity_receipt(
        request_hash="a" * 64,
        expected_prompt="same task",
        actual_payload={"native_prompt": "same task"},
        binding_scope="transport_wire",
        wire_body_sha256="e" * 64,
    )
    assert receipt.binding_scope == "transport_wire"


def test_wire_scope_requires_wire_body_hash():
    with pytest.raises(ValueError, match="wire_body_sha256"):
        create_payload_fidelity_receipt(
            request_hash="a" * 64, expected_prompt="same task", actual_payload={"native_prompt": "same task"},
            binding_scope="transport_wire",
        )
