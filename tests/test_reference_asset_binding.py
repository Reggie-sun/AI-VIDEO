import json

import pytest
from pydantic import ValidationError

from ai_video.production.reference_planning_contracts import (
    ReferenceAssetBinding,
    ReferencePlanningIntent,
    ReferenceSelection,
)


H_ASSET = "1" * 64
H_SOURCE = "2" * 64
H_PARENT = "3" * 64


def binding(**updates):
    values = {
        "asset_id": "hero-reference",
        "asset_sha256": H_ASSET,
        "role": "identity",
        "source_path": "references/hero.png",
        "source_sha": H_SOURCE,
        "lineage_parent_sha": H_PARENT,
        "allowed_properties": ("identity", "wardrobe"),
        "forbidden_properties": ("camera",),
        "transfers": ("identity", "wardrobe"),
        "must_not_transfer": ("camera", "lighting"),
        "native_role": "reference",
    }
    values.update(updates)
    return ReferenceAssetBinding.create(**values)


def test_reference_asset_binding_is_content_addressed_and_reopenable():
    value = binding(source_sha256=H_SOURCE, lineage_parent_sha256=H_PARENT)

    assert value.source_sha == H_SOURCE
    assert value.source_sha256 == H_SOURCE
    assert value.lineage_parent_sha == H_PARENT
    assert value.lineage_parent_sha256 == H_PARENT
    assert ReferenceAssetBinding.reopen(value.model_dump_json()) == value
    assert binding(transfers="identity", must_not_transfer="camera").transfers == ("identity",)


def test_reference_asset_binding_rejects_conflicts_and_tampering():
    with pytest.raises(ValidationError, match="must be disjoint"):
        binding(allowed_properties=("identity",), forbidden_properties=("identity",))
    with pytest.raises(ValidationError, match="must be disjoint"):
        binding(transfers=("identity",), must_not_transfer=("identity",))

    payload = json.loads(binding().model_dump_json())
    payload["asset_id"] = "tampered"
    with pytest.raises(ValidationError, match="content_hash"):
        ReferenceAssetBinding.reopen(payload)


def test_reference_asset_binding_carries_explicit_rights_status_and_fails_closed():
    missing = binding(rights_record_id="rights-hero", rights_evidence_status="MISSING")
    payload = missing.model_dump(mode="json")
    assert payload["rights_record_id"] == "rights-hero"
    assert payload["rights_evidence_status"] == "MISSING"
    assert ReferenceAssetBinding.reopen(payload) == missing

    with pytest.raises(ValidationError, match="rights_record_id"):
        binding(rights_evidence_status="PASS")


def test_selection_binding_is_optional_and_legacy_intent_shape_is_unchanged():
    legacy = ReferencePlanningIntent(selections=(ReferenceSelection(need_id="hero", asset_id="hero"),))
    assert legacy.model_dump(mode="json")["selections"] == [{"need_id": "hero", "asset_id": "hero"}]

    selected = ReferenceSelection(need_id="hero", asset_id="hero-reference", binding=binding())
    payload = selected.model_dump(mode="json")
    assert payload["binding"]["asset_id"] == "hero-reference"
    with pytest.raises(ValidationError, match="must match selection"):
        ReferencePlanningIntent(
            selections=(ReferenceSelection(need_id="hero", asset_id="hero", binding=binding(asset_id="other")),)
        )
