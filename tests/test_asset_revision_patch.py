from __future__ import annotations
import pytest
from pydantic import ValidationError
from ai_video.production.asset_revision_patch import AssetRevisionPatch, apply_patch
def _parent() -> dict:
    return {"identity": {"character_id": "developer_cn", "wardrobe": "dark shirt"}, "performance": {"emotion": "focused", "gaze": "code"}, "camera": {"axis": "front", "position_lock": True}}
def test_patch_preserves_unchanged_fields_and_replays_exactly():
    parent=_parent(); child=_parent(); child["performance"]["emotion"]="restrained frustration"
    patch=AssetRevisionPatch.create(target_id="shot:act2-split", parent_revision=3, parent_snapshot=parent, child_snapshot=child, changed_paths=["performance.emotion"], preserve_paths=["identity.character_id","identity.wardrobe","camera.axis","camera.position_lock"])
    assert patch.revision == 4; assert patch.changed_paths == ("performance.emotion",); assert apply_patch(parent, patch) == child
def test_undeclared_drift_is_rejected():
    parent=_parent(); child=_parent(); child["performance"]["emotion"]="restrained frustration"; child["camera"]["axis"]="left"
    with pytest.raises(ValueError, match="undeclared asset field drift"):
        AssetRevisionPatch.create(target_id="shot:act2-split", parent_revision=1, parent_snapshot=parent, child_snapshot=child, changed_paths=["performance.emotion"], preserve_paths=[])
def test_preserve_path_change_is_rejected():
    parent=_parent(); child=_parent(); child["identity"]["wardrobe"]="light shirt"
    with pytest.raises(ValueError, match="preserved asset field changed"):
        AssetRevisionPatch.create(target_id="shot:act2-split", parent_revision=1, parent_snapshot=parent, child_snapshot=child, changed_paths=["performance.emotion"], preserve_paths=["identity.wardrobe"])
def test_parent_hash_and_revision_are_bound():
    parent=_parent(); child=_parent(); child["performance"]["gaze"]="failure panel"
    patch=AssetRevisionPatch.create(target_id="shot:act2-split", parent_revision=2, parent_snapshot=parent, child_snapshot=child, changed_paths=["performance.gaze"])
    wrong=_parent(); wrong["identity"]["wardrobe"]="other"
    with pytest.raises(ValueError, match="parent hash"): apply_patch(wrong, patch)
    with pytest.raises(ValidationError): AssetRevisionPatch.model_validate({**patch.model_dump(mode="json"), "revision":8})


def test_ancestor_path_overlap_is_rejected():
    parent = _parent(); child = _parent(); child["performance"]["emotion"] = "frustrated"
    with pytest.raises(ValueError, match="ancestor path"):
        AssetRevisionPatch.create(
            target_id="shot:act2-split", parent_revision=1, parent_snapshot=parent, child_snapshot=child,
            changed_paths=["performance"], preserve_paths=["performance.emotion"],
        )
