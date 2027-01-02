"""Read-only full-repository compatibility inventory for awesome-seedance.

The pinned repository is a mixed corpus.  Code and workflow documents can be
adapted into AI-VIDEO, while curated cases and media retain separate rights
status and remain catalog-only until an explicit import decision.  This module
never writes Manifest, Registry, provider, or lifecycle state.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Literal


PINNED_REPOSITORY = "https://github.com/LearnPrompt/awesome-seedance"
PINNED_COMMIT = "67df3707a4f25f860088790fb0a74d8f99a50cbb"

ContentClass = Literal[
    "workflow_code", "workflow_document", "site_tooling", "case_catalog",
    "creator_content", "test", "metadata", "license", "unknown",
]
Disposition = Literal[
    "canonical_adapter", "compatibility_wrapper", "catalog_only",
    "test_only", "blocked_with_reason",
]
RightsStatus = Literal[
    "MIT_PROJECT_CODE", "CC_BY_4_0_ATTRIBUTION", "NOT_EVALUATED",
    "LICENSE_FILE", "METADATA_ONLY",
]


@dataclass(frozen=True)
class FullRepositoryFile:
    path: str
    sha256: str
    size_bytes: int
    content_class: ContentClass
    disposition: Disposition
    rights_status: RightsStatus
    reason: str

    def as_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "content_class": self.content_class,
            "disposition": self.disposition,
            "rights_status": self.rights_status,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class FullRepositoryInventory:
    repository: str
    commit: str
    files: tuple[FullRepositoryFile, ...]
    inventory_sha256: str

    def as_dict(self) -> dict[str, object]:
        return {
            "schema_version": "awesome-seedance-full-inventory/1",
            "repository": self.repository,
            "commit": self.commit,
            "files": [item.as_dict() for item in self.files],
            "inventory_sha256": self.inventory_sha256,
        }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _classify(relative: Path) -> tuple[ContentClass, Disposition, RightsStatus, str]:
    parts = relative.parts
    suffix = relative.suffix.lower()
    name = relative.name
    if name == "LICENSE":
        return "license", "catalog_only", "LICENSE_FILE", "pinned license bytes"
    if name in {"package.json", "package-lock.json", "README.md", "README_zh.md", "contributing.md", "code-of-conduct.md"}:
        return "metadata", "catalog_only", "METADATA_ONLY", "repository metadata retained for provenance"
    if "test" in name.lower() or "tests" in parts:
        return "test", "test_only", "MIT_PROJECT_CODE", "isolated compatibility test surface"
    if parts and parts[0] == "agents":
        if suffix in {".py", ".mjs", ".js", ".sh"}:
            return "workflow_code", "compatibility_wrapper", "MIT_PROJECT_CODE", "read-only wrapper over canonical owners"
        return "workflow_document", "canonical_adapter", "MIT_PROJECT_CODE", "creative workflow/template input"
    if parts and parts[0] == "scripts":
        return "site_tooling", "compatibility_wrapper", "MIT_PROJECT_CODE", "isolated diagnostic or repository tooling"
    if parts and parts[0] in {"data", "submissions"}:
        return "case_catalog", "catalog_only", "CC_BY_4_0_ATTRIBUTION", "curation metadata requires attribution"
    if parts and parts[0] in {"docs", "assets"}:
        return "creator_content", "catalog_only", "NOT_EVALUATED", "creator prompt/media rights require per-item evidence"
    if suffix in {".md", ".yaml", ".yml", ".json", ".txt"}:
        return "workflow_document", "canonical_adapter", "MIT_PROJECT_CODE", "read-only creative input"
    return "unknown", "blocked_with_reason", "NOT_EVALUATED", "unclassified upstream file"


def build_full_repository_inventory(root: str | Path) -> FullRepositoryInventory:
    base = Path(root).resolve(strict=True)
    records: list[FullRepositoryFile] = []
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        if path.is_symlink():
            raise ValueError(f"pinned repository contains a symlink: {path.relative_to(base)}")
        relative = path.relative_to(base).as_posix()
        if relative in {"FULL_INVENTORY.json", "FULL_VALIDATION_RECEIPT.json"}:
            continue
        if "__pycache__" in path.parts or path.suffix.lower() == ".pyc":
            continue
        content_class, disposition, rights_status, reason = _classify(Path(relative))
        records.append(FullRepositoryFile(
            path=relative,
            sha256=_sha256(path),
            size_bytes=path.stat().st_size,
            content_class=content_class,
            disposition=disposition,
            rights_status=rights_status,
            reason=reason,
        ))
    if not records:
        raise ValueError("pinned repository inventory is empty")
    body = {
        "schema_version": "awesome-seedance-full-inventory/1",
        "repository": PINNED_REPOSITORY,
        "commit": PINNED_COMMIT,
        "files": [item.as_dict() for item in records],
    }
    inventory_sha = hashlib.sha256(
        json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return FullRepositoryInventory(PINNED_REPOSITORY, PINNED_COMMIT, tuple(records), inventory_sha)


def write_full_repository_inventory(root: str | Path, output: str | Path) -> FullRepositoryInventory:
    inventory = build_full_repository_inventory(root)
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(inventory.as_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return inventory


def verify_full_repository_inventory(root: str | Path, inventory_path: str | Path) -> FullRepositoryInventory:
    """Reopen and verify every byte in the immutable full-repository mirror."""
    base = Path(root).resolve(strict=True)
    record_path = Path(inventory_path).resolve(strict=True)
    if record_path.parent not in {base, base.parent}:
        raise ValueError("full repository inventory must live beside its mirror or its parent metadata directory")
    raw = json.loads(record_path.read_text(encoding="utf-8"))
    if raw.get("schema_version") != "awesome-seedance-full-inventory/1":
        raise ValueError("unsupported full repository inventory schema")
    if raw.get("repository") != PINNED_REPOSITORY or raw.get("commit") != PINNED_COMMIT:
        raise ValueError("full repository inventory pin mismatch")
    expected = raw.get("files")
    if not isinstance(expected, list):
        raise ValueError("full repository inventory files must be a list")
    actual = build_full_repository_inventory(base)
    if len(expected) != len(actual.files):
        raise ValueError("full repository inventory file count changed")
    expected_by_path = {item["path"]: item for item in expected if isinstance(item, dict)}
    actual_by_path = {item.path: item for item in actual.files}
    if set(expected_by_path) != set(actual_by_path):
        raise ValueError("full repository inventory file set changed")
    for path, item in actual_by_path.items():
        stored = expected_by_path[path]
        if stored.get("sha256") != item.sha256 or stored.get("size_bytes") != item.size_bytes:
            raise ValueError(f"full repository file hash changed: {path}")
        if stored.get("content_class") != item.content_class or stored.get("disposition") != item.disposition:
            raise ValueError(f"full repository file classification changed: {path}")
    if raw.get("inventory_sha256") != actual.inventory_sha256:
        raise ValueError("full repository inventory hash changed")
    return actual


__all__ = [
    "FullRepositoryFile",
    "FullRepositoryInventory",
    "PINNED_COMMIT",
    "PINNED_REPOSITORY",
    "build_full_repository_inventory",
    "verify_full_repository_inventory",
    "write_full_repository_inventory",
]
