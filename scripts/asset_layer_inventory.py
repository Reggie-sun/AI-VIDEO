"""Inventory selected local MP4 paths without replay, recovery, discovery or writes."""
from pathlib import Path

from ai_video.production._lifecycle_schema import LocalVideoFetchReceiptPointer
from ai_video.production.local_video import LocalVideoFetchReceipt
from ai_video.production.models import (
    AssetRegistrySnapshot, AssetType, ProductionManifest, RegistrySnapshotPointer,
)
from ai_video.production.paths import _read_regular_file_nofollow, canonical_video_asset_path
from ai_video.production.registry import registry_semantic_sha256


def _read(root, relative):
    # All callers first validate canonical paths. Traverse from the filesystem
    # anchor so an ancestor of the supplied isolation root cannot be a symlink.
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("non-relative media evidence")
    return _read_regular_file_nofollow(root / relative, contained_by=Path(root.anchor))


def _registry(root, pointer):
    # The full Registry reader stops at the first missing file. Validate the
    # same snapshot identity here so every selected path can be inventoried.
    pointer = RegistrySnapshotPointer.model_validate(pointer.model_dump(warnings=False))
    raw = _read(root, pointer.path)
    registry = AssetRegistrySnapshot.model_validate_json(raw.data)
    if (pointer.file_sha256 != raw.file_sha256 or pointer.revision_id != registry.revision_id
            or pointer.content_hash != registry.content_hash
            or registry_semantic_sha256(registry) != registry.content_hash
            or len({a.asset_id for a in registry.assets}) != len(registry.assets)):
        raise ValueError("Registry identity mismatch")
    return registry


def _check_receipt(root, pointer):
    raw = _read(root, pointer.path)
    receipt = LocalVideoFetchReceipt.model_validate_json(raw.data)
    if (raw.file_sha256 != pointer.file_sha256
            or receipt.fetch_fingerprint != pointer.fetch_fingerprint
            or receipt.artifact_sha256 != pointer.artifact_sha256
            or receipt.size_bytes != pointer.artifact_size_bytes):
        raise ValueError("Local fetch identity mismatch")


def inspect_media(root: Path, manifest: ProductionManifest) -> dict:
    """Check selected Registry MP4s and all local fetches, even if a sibling is absent.

    PASS covers only these paths. Missing or unreadable evidence is NOT_EVALUATED.
    A definite contradiction takes precedence, while retaining every missing path.
    """
    root = Path(root).absolute()
    expected = {}
    missing, mismatched, errors = [], [], []

    def expect(path, digest, size):
        item = {"path": path.as_posix(), "sha256": digest, "size_bytes": size}
        if expected.setdefault(path, item) != item:
            errors.append({"source": "media", "reason": "conflicting_identity"})

    def error(source, exc):
        reason = ("missing" if isinstance(exc, FileNotFoundError)
                  else "unreadable" if isinstance(exc, OSError) else "invalid")
        errors.append({"source": source, "reason": reason})

    try:
        registry = _registry(root, manifest.active_registry)
    except (ValueError, OSError) as exc:
        error("registry", exc)
    else:
        for asset in registry.assets:
            if asset.asset_type is not AssetType.VIDEO or asset.mime_type != "video/mp4":
                continue
            if asset.artifact_path != canonical_video_asset_path(asset.sha256) or not asset.size_bytes:
                errors.append({"source": "registry", "reason": "invalid"})
                continue
            expect(asset.artifact_path, asset.sha256, asset.size_bytes)

    for attempt in manifest.attempts:
        state = attempt.video_generation_state
        if state is None or state.local_fetch_receipt is None:
            continue
        try:
            # The manifest itself pins the artifact even when its receipt file is missing.
            pointer = LocalVideoFetchReceiptPointer.model_validate(state.local_fetch_receipt.model_dump(warnings=False))
            expect(pointer.artifact_path, pointer.artifact_sha256, pointer.artifact_size_bytes)
            _check_receipt(root, pointer)
        except (ValueError, OSError) as exc:
            error("local_fetch", exc)

    verified = 0
    for path, item in sorted(expected.items()):
        try:
            media = _read(root, path)
        except FileNotFoundError:
            missing.append(item)
        except ValueError:
            mismatched.append(item)
        except OSError as exc:
            error("media", exc)
        else:
            if media.size_bytes != item["size_bytes"] or media.file_sha256 != item["sha256"]:
                mismatched.append(item)
            else:
                verified += 1

    status = "NOT_EVALUATED" if missing or errors else "PASS"
    if mismatched or any(e["reason"] in {"invalid", "conflicting_identity"} for e in errors):
        status = "FAIL"
    return dict(status=status, expected=len(expected), verified=verified,
                missing=missing, mismatched=mismatched, errors=errors)
