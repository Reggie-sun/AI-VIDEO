"""Content-addressed, field-level asset revision patches."""
from __future__ import annotations
import copy
import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any
from pydantic import Field, model_validator
from ai_video.production.artifact_contracts import StrictModel
_SHA256 = r"^[0-9a-f]{64}$"
_PATH = r"^[A-Za-z0-9_][A-Za-z0-9_.\-/]*$"
def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
def snapshot_hash(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()
def _parts(path: str) -> tuple[str, ...]:
    if not isinstance(path, str) or not re.fullmatch(_PATH, path) or path.startswith(".") or path.endswith("."):
        raise ValueError(f"invalid asset patch path: {path!r}")
    parts = tuple(path.split("."))
    if any(not part or part == ".." for part in parts):
        raise ValueError(f"invalid asset patch path: {path!r}")
    return parts
def _get(document: Mapping[str, Any], path: str) -> Any:
    current: Any = document
    for part in _parts(path):
        if not isinstance(current, Mapping) or part not in current:
            raise KeyError(path)
        current = current[part]
    return current
def _set(document: dict[str, Any], path: str, value: Any) -> None:
    parts = _parts(path)
    current: dict[str, Any] = document
    for part in parts[:-1]:
        child = current.get(part)
        if not isinstance(child, dict):
            child = {}
            current[part] = child
        current = child
    current[parts[-1]] = copy.deepcopy(value)
def _leaves(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, child in value.items():
            if not isinstance(key, str) or not key:
                raise ValueError("asset snapshots require non-empty string object keys")
            path = f"{prefix}.{key}" if prefix else key
            result.update(_leaves(child, path))
        return result
    return {prefix: value}
def _covered(path: str, declared: tuple[str, ...]) -> bool:
    return any(path == item or path.startswith(item + ".") for item in declared)
class AssetRevisionPatch(StrictModel):
    schema_version: str = "asset-revision-patch/1"
    target_id: str = Field(min_length=1, max_length=256)
    parent_revision: int = Field(ge=1)
    revision: int = Field(ge=1)
    parent_hash: str = Field(pattern=_SHA256)
    child_hash: str = Field(pattern=_SHA256)
    changed_paths: tuple[str, ...] = Field(min_length=1)
    preserve_paths: tuple[str, ...] = ()
    patch: dict[str, Any] = Field(min_length=1)
    patch_hash: str = Field(pattern=_SHA256)
    @model_validator(mode="after")
    def validate_contract(self) -> "AssetRevisionPatch":
        if self.revision != self.parent_revision + 1:
            raise ValueError("asset patch revision must increment parent_revision by one")
        changed = tuple(sorted(set(self.changed_paths)))
        preserved = tuple(sorted(set(self.preserve_paths)))
        if changed != self.changed_paths or preserved != self.preserve_paths:
            raise ValueError("patch paths must be unique and ordered")
        if set(changed) & set(preserved):
            raise ValueError("changed_paths and preserve_paths must be disjoint")
        for left in changed:
            for right in preserved:
                if left == right or left.startswith(right + ".") or right.startswith(left + "."):
                    raise ValueError("changed_paths and preserve_paths cannot overlap by ancestor path")
        for path in (*changed, *preserved, *self.patch):
            _parts(path)
        if set(self.patch) != set(changed):
            raise ValueError("patch keys must exactly match changed_paths")
        expected = snapshot_hash(self.model_dump(mode="json", exclude={"patch_hash"}))
        if self.patch_hash != expected:
            raise ValueError("patch_hash does not match patch contents")
        return self
    @classmethod
    def create(cls, *, target_id: str, parent_revision: int, parent_snapshot: Mapping[str, Any], child_snapshot: Mapping[str, Any], changed_paths: tuple[str, ...] | list[str], preserve_paths: tuple[str, ...] | list[str] = ()) -> "AssetRevisionPatch":
        parent = copy.deepcopy(dict(parent_snapshot)); child = copy.deepcopy(dict(child_snapshot))
        changed = tuple(sorted(set(changed_paths))); preserved = tuple(sorted(set(preserve_paths)))
        if not changed: raise ValueError("at least one changed path is required")
        for path in (*changed, *preserved): _parts(path)
        if set(changed) & set(preserved): raise ValueError("changed_paths and preserve_paths must be disjoint")
        for left in changed:
            for right in preserved:
                if left == right or left.startswith(right + ".") or right.startswith(left + "."):
                    raise ValueError("changed_paths and preserve_paths cannot overlap by ancestor path")
        parent_leaves = _leaves(parent); child_leaves = _leaves(child)
        all_paths = set(parent_leaves) | set(child_leaves)
        actual_diffs = {path for path in all_paths if parent_leaves.get(path) != child_leaves.get(path)}
        missing_preserve = [path for path in preserved if path not in parent_leaves or path not in child_leaves]
        if missing_preserve: raise ValueError("preserve path missing from parent or child: " + ", ".join(missing_preserve))
        changed_preserve = [path for path in preserved if parent_leaves[path] != child_leaves[path]]
        if changed_preserve: raise ValueError("preserved asset field changed: " + ", ".join(changed_preserve))
        undeclared = sorted(path for path in actual_diffs if not _covered(path, changed))
        if undeclared: raise ValueError("undeclared asset field drift: " + ", ".join(undeclared))
        patch = {path: _get(child, path) for path in changed}
        provisional = cls.model_construct(target_id=target_id, parent_revision=parent_revision, revision=parent_revision + 1, parent_hash=snapshot_hash(parent), child_hash=snapshot_hash(child), changed_paths=changed, preserve_paths=preserved, patch=patch, patch_hash="0" * 64)
        data = provisional.model_dump(mode="json"); data["patch_hash"] = snapshot_hash({k: v for k, v in data.items() if k != "patch_hash"})
        return cls.model_validate(data)
def apply_patch(parent_snapshot: Mapping[str, Any], patch: AssetRevisionPatch) -> dict[str, Any]:
    parent = copy.deepcopy(dict(parent_snapshot))
    if snapshot_hash(parent) != patch.parent_hash: raise ValueError("asset patch parent hash does not match snapshot")
    for path in patch.changed_paths: _set(parent, path, patch.patch[path])
    if snapshot_hash(parent) != patch.child_hash: raise ValueError("asset patch result hash does not match child_hash")
    return parent
__all__ = ["AssetRevisionPatch", "apply_patch", "snapshot_hash"]
