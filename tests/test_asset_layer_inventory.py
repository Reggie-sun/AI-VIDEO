"""Read-only F5 inventory with local doubles and disposable synthetic projects."""
from hashlib import sha256
import json
from pathlib import Path
import shutil

import pytest

from ai_video.production.models import AssetRegistrySnapshot, AssetType
from ai_video.production.project import load_production_project
from ai_video.production.state_commit import ProductionStateCommitter
from ai_video.production.video_generation import VideoGenerationService
from scripts.asset_layer_inventory import inspect_media
from test_production_local_video_state import ATTEMPT_ID, _runtime
from test_production_registry import write_snapshot


@pytest.fixture(scope="module")
def local_project(tmp_path_factory):
    root = tmp_path_factory.mktemp("inventory-source")
    # The double returns a fixed, bundled fixture. No network or live generation.
    _, provider, request, binding, writer = _runtime(root)
    service = VideoGenerationService(committer=writer, provider=provider)
    service.start(attempt_id=ATTEMPT_ID, request=request, execution_binding=binding)
    service.submit_local_once(attempt_id=ATTEMPT_ID)
    service.refresh_local_once(attempt_id=ATTEMPT_ID)
    service.fetch_and_activate(attempt_id=ATTEMPT_ID)
    return root


@pytest.fixture
def sample(tmp_path, local_project):
    root = shutil.copytree(local_project, tmp_path / "project")
    loaded = load_production_project(root / "project.yaml")
    active = next(a for a in loaded.registry.assets if a.asset_type is AssetType.VIDEO)
    fetch = loaded.manifest.attempts[-1].video_generation_state.local_fetch_receipt
    assert active.sha256 == fetch.artifact_sha256 and active.artifact_path != fetch.artifact_path
    return root, loaded, active, fetch


def _tree(root):
    return {p.relative_to(root): sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and not p.is_symlink()}


def _expected(asset, path):
    return dict(path=path.as_posix(), sha256=asset.sha256, size_bytes=asset.size_bytes)


def test_clean_inventory_checks_both_locations_without_writes(sample):
    root, loaded, asset, _ = sample
    # An unrelated old path must never become a selected input.
    (root / asset.artifact_path.parent / "unselected.mp4").write_bytes(b"ignored")
    before = _tree(root)
    report = inspect_media(root, loaded.manifest)
    assert report == dict(status="PASS", expected=2, verified=2, missing=[], mismatched=[], errors=[])
    assert _tree(root) == before


@pytest.mark.parametrize("remove_registry_copy", [True, False])
def test_all_missing_paths_reported_even_when_canonical_project_read_would_stop(sample, remove_registry_copy):
    root, _, asset, fetch = sample
    paths = [fetch.artifact_path]
    if remove_registry_copy:
        paths.append(asset.artifact_path)
    for path in paths:
        (root / path).unlink()
    before = _tree(root)
    report = inspect_media(root, ProductionStateCommitter(root)._read_manifest())
    assert report["status"] == "NOT_EVALUATED"
    assert report["expected"] == 2 and report["verified"] == 2 - len(paths)
    assert report["missing"] == [_expected(asset, path) for path in sorted(paths)]
    assert not report["mismatched"] and not report["errors"]
    assert _tree(root) == before


@pytest.mark.parametrize("damage", ["same_size", "truncated", "symlink", "directory_link"])
def test_wrong_bytes_or_links_are_not_missing_and_failure_takes_precedence(sample, damage):
    root, loaded, asset, fetch = sample
    path = root / asset.artifact_path
    raw = path.read_bytes()
    if damage == "directory_link":
        other = root.parent / "alternate"
        path.parent.rename(other)
        path.parent.symlink_to(other, target_is_directory=True)
    elif damage == "symlink":
        other = root.parent / "alternate.mp4"
        other.write_bytes(raw)
        path.unlink()
        path.symlink_to(other)
    else:
        path.write_bytes(raw[:-1] + (bytes([raw[-1] ^ 1]) if damage == "same_size" else b""))
    (root / fetch.artifact_path).unlink()
    report = inspect_media(root, loaded.manifest)
    assert report["status"] == "FAIL" and not report["verified"]
    assert report["missing"] == [_expected(asset, fetch.artifact_path)]
    assert report["mismatched"] == [_expected(asset, asset.artifact_path)]
    assert str(root.parent) not in json.dumps(report)


@pytest.mark.parametrize("source", ["registry", "local_fetch"])
@pytest.mark.parametrize("damage", ["changed", "absent", "symlink"])
def test_missing_or_invalid_source_evidence_cannot_pass_or_leak_input(sample, source, damage):
    root, loaded, _, fetch = sample
    pointer = fetch if source == "local_fetch" else loaded.manifest.active_registry
    path = root / pointer.path
    if damage == "changed":
        path.write_bytes(b"private-prompt")
    elif damage == "symlink":
        other = root.parent / "renamed"
        path.rename(other)
        path.symlink_to(other)
    else:
        path.unlink()
    report = inspect_media(root, loaded.manifest)
    assert report["status"] == ("NOT_EVALUATED" if damage == "absent" else "FAIL")
    assert {error["source"] for error in report["errors"]} == {source}
    assert str(root.parent) not in json.dumps(report) and "private-prompt" not in json.dumps(report)


def _with_registry(loaded, records):
    path = write_snapshot(loaded.root, AssetRegistrySnapshot(
        schema_version="2.2", revision_id="0" * 64, content_hash="0" * 64, assets=records))
    digest = path.name.split(".")[1]
    pointer = loaded.manifest.active_registry.model_copy(update={
        "revision_id": digest, "content_hash": digest, "path": path.relative_to(loaded.root),
        "file_sha256": sha256(path.read_bytes()).hexdigest()})
    return loaded.manifest.model_copy(update={"active_registry": pointer})


@pytest.mark.parametrize("conflict", [False, True])
def test_duplicate_registry_paths_count_once_but_conflicting_sizes_fail(sample, conflict):
    root, loaded, asset, _ = sample
    alias = asset.model_copy(update={"asset_id": "same-video", "size_bytes": asset.size_bytes + int(conflict)})
    manifest = _with_registry(loaded, (asset, alias))
    (root / asset.artifact_path).unlink()
    report = inspect_media(root, manifest)
    assert report["expected"] == 2
    assert report["missing"] == [_expected(asset, asset.artifact_path)]
    assert report["status"] == ("FAIL" if conflict else "NOT_EVALUATED")


def test_noncanonical_registry_artifact_is_never_exposed(sample):
    root, loaded, asset, _ = sample
    altered = asset.model_copy(update={"artifact_path": Path("../private-prompt.mp4")})
    report = inspect_media(root, _with_registry(loaded, (altered,)))
    assert report["status"] == "FAIL"
    assert "private-prompt" not in json.dumps(report) and str(root) not in json.dumps(report)


def test_no_selected_mp4_is_an_empty_inventory_not_an_attempt_replay(tmp_path):
    from ai_video.canvas_authoring import author_canvas_project
    from test_canvas_authoring import direction, packet

    author_canvas_project(packet=packet(), direction=direction()).bootstrap(
        committer=ProductionStateCommitter(tmp_path), attempt_id="empty-inventory")
    manifest = load_production_project(tmp_path / "project.yaml").manifest
    report = inspect_media(tmp_path, manifest)
    assert report == dict(status="PASS", expected=0, verified=0, missing=[], mismatched=[], errors=[])


def test_inventory_rejects_symlinked_ancestor_of_the_isolated_root(sample):
    root, loaded, _, _ = sample
    alias = root.parent / "alias"
    alias.symlink_to(root.parent, target_is_directory=True)
    report = inspect_media(alias / root.name, loaded.manifest)
    assert report["status"] == "FAIL"
    assert report["verified"] == 0 and str(root.parent) not in json.dumps(report)
