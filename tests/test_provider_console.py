from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_video.errors import AiVideoError
from ai_video.manifest import RunManifest, ShotRecord
from ai_video import (
    provider_console,
    provider_console_continuity,
    provider_console_video_evidence,
)
from ai_video.production._video_continuity import (
    ContinuityArtifactIdentity,
    ContinuityConstraintSet,
    ContinuityReferenceBinding,
)
from ai_video.production.models import (
    StateCommitStatus,
    ToolIdentity,
    VideoAttemptPhase,
)
from test_production_video import _terminal_frame


ZERO = "0" * 64
ONE = "1" * 64
AUTOMATIC = ToolIdentity(name="continuity-cuda", version="1")
HUMAN = ToolIdentity(name="continuity-human", version="1")


def test_strict_active_render_is_browsable_without_video_generation(tmp_path: Path):
    from test_production_hyperframes import make_manifest_25_render_fixture
    from ai_video.production.project import load_production_project

    runs = tmp_path / "runs"
    root = runs / "render-only" / "final-production"
    fixture = make_manifest_25_render_fixture(root)
    workspace = "render-only/final-production/project.yaml"
    assert provider_console.project_workspace_detail(runs, workspace).get("active_render_media") is None
    fixture.render()
    loaded = load_production_project(root / "project.yaml")
    output = loaded.render_state.output
    before = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    detail = provider_console.project_workspace_detail(runs, workspace)

    assert detail["status"] == "valid"
    assert detail["attempts"] == []
    media = detail["active_render_media"]
    assert media["sha256"] == output.file_sha256
    assert media["bytes"] == output.size_bytes
    assert media["relative_path"] == output.path.as_posix()
    assert media["source_kind"] == "active_render"
    assert media["mime_type"] == "video/mp4"
    assert media["started_at"] == next(
        a.started_at for a in loaded.manifest.attempts if a.attempt_id == loaded.render_state.attempt_id
    )
    assert detail["_media"][media["token"]]["source_path"] == str(root / output.path)
    assert str(tmp_path) not in json.dumps({k: v for k, v in detail.items() if k != "_media"})
    assert before == {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    # Same-size corruption must fail strict reopen, never recover a render token.
    (root / output.path).write_bytes(b"x" * output.size_bytes)
    invalid = provider_console.project_workspace_detail(runs, workspace)
    assert invalid["status"] == "invalid"
    assert invalid.get("active_render_media") is None
    recovered = provider_console_video_evidence.project_workspace_video_evidence(runs, workspace)
    assert recovered.get("active_render_media") is None


def _write(path: Path, data: bytes = b"{}") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _production_workspace(root: Path, relative: str) -> Path:
    project = _write(root / relative / "project.yaml", b"project_id: demo\n")
    _write(project.parent / "state" / "manifest.json")
    return project


def test_catalog_exposes_preparation_images_without_a_production_workspace(tmp_path):
    runs = tmp_path / "runs"
    image = _write(runs / "demo/S05/references/terminal.png", b"prepared-reference")
    _write(image.parent.parent / "private-profile.json", b'{"secret":"DO_NOT_PROJECT"}')
    result = provider_console.catalog_runs(runs)
    assert result["workspaces"] == []
    preparation, = result["preparations"]
    assert preparation["directory_name"] == "S05"
    assert preparation["binding_status"] == "unbound_local_files"
    assert "shot_id" not in preparation
    reference, = preparation["references"]
    assert reference["relative_path"] == "demo/S05/references/terminal.png"
    assert reference["media"]["sha256"] == hashlib.sha256(image.read_bytes()).hexdigest()
    assert "DO_NOT_PROJECT" not in json.dumps(result)
    assert not (image.parent.parent / "project.yaml").exists()
    old_token = reference["media"]["token"]
    image.write_bytes(b"changed-reference")
    refreshed = provider_console.catalog_runs(runs)["preparations"][0]
    assert refreshed["references"][0]["media"]["token"] != old_token


def test_preparation_projection_rejects_links_oversize_and_non_reference_files(tmp_path, monkeypatch):
    from ai_video import provider_console_preparation as preparation

    runs = tmp_path / "runs"
    outside = _write(tmp_path / "outside.png", b"outside")
    reference_dir = runs / "demo/S05/references"
    reference_dir.mkdir(parents=True)
    (reference_dir / "link.png").symlink_to(outside)
    os.link(outside, reference_dir / "hardlink.png")
    _write(reference_dir / "large.png", b"x" * 10)
    _write(runs / "demo/S05/not-a-reference.png", b"ignored")
    monkeypatch.setattr(preparation, "_MAX_IMAGE_BYTES", 8)
    result = provider_console.catalog_runs(runs)
    assert result["preparations"] == []
    assert result["_media"] == {}
    assert result["preparations_truncated"] is True
    with pytest.raises(ValueError):
        preparation._read_image(reference_dir / "link.png", runs.resolve(), [100])


def test_preparation_projection_bounds_groups_images_and_bytes(tmp_path, monkeypatch):
    from ai_video import provider_console_preparation as preparation

    runs = tmp_path / "runs"
    for group in range(3):
        for index in range(3):
            image = _write(runs / f"demo/S0{group}/references/{index}.png", b"abcd")
            os.utime(image, (100 + group + index / 10, 100 + group + index / 10))
    monkeypatch.setattr(preparation, "_MAX_GROUPS", 2)
    monkeypatch.setattr(preparation, "_MAX_IMAGES", 2)
    monkeypatch.setattr(preparation, "_MAX_TOTAL_BYTES", 12)
    result = provider_console.catalog_runs(runs)
    assert [row["directory_name"] for row in result["preparations"]] == ["S02", "S01"]
    assert [len(row["references"]) for row in result["preparations"]] == [2, 1]
    assert result["preparations_truncated"] is True
    assert sum(row["bytes"] for row in result["_media"].values()) == 12


def test_preparation_changed_during_read_is_rejected_and_charges_read_budget(tmp_path, monkeypatch):
    from ai_video import provider_console_preparation as preparation

    image = _write(tmp_path / "demo/S05/references/frame.png", b"abcd")
    original_read = os.read

    def change_after_read(fd, count):
        chunk = original_read(fd, count)
        image.write_bytes(b"changed")
        return chunk

    monkeypatch.setattr(preparation.os, "read", change_after_read)
    budget = [4]
    with pytest.raises(ValueError, match="changed"):
        preparation._read_image(image, tmp_path, budget)
    assert budget == [0]


def test_reference_library_lists_all_folders_with_search_and_pagination(tmp_path):
    from ai_video.provider_console_preparation import catalog_reference_library

    root = tmp_path / "referces"
    for index in range(15):
        image = _write(root / f"characters/lin-xu/{index:02}.png", bytes([index + 1]))
        os.utime(image, (100 + index, 100 + index))
    _write(root / "profile.json", b'{"secret":"NEVER_READ"}')
    first = catalog_reference_library(root)
    second = catalog_reference_library(root, offset=12)
    assert first["total"] == 15
    assert len(first["items"]) == 12
    assert len(second["items"]) == 3
    assert {item["relative_path"] for item in first["items"]}.isdisjoint(item["relative_path"] for item in second["items"])
    assert catalog_reference_library(root, query="LIN-XU/14")["total"] == 1
    assert catalog_reference_library(root, query="no-match")["total"] == 0
    assert catalog_reference_library(root, offset=999)["offset"] == 12
    assert "NEVER_READ" not in json.dumps(first)
    for offset in (-1, 100001):
        with pytest.raises(ValueError):
            catalog_reference_library(root, offset=offset)


def test_reference_library_rejects_missing_linked_and_changed_media(tmp_path):
    from ai_video.provider_console_preparation import catalog_reference_library

    root = tmp_path / "referces"
    assert catalog_reference_library(root)["status"] == "unavailable"
    outside = _write(tmp_path / "outside/frame.png", b"outside")
    root.symlink_to(outside.parent, target_is_directory=True)
    assert catalog_reference_library(root)["status"] == "unavailable"
    root.unlink()
    root.mkdir()
    (root / "link.png").symlink_to(outside)
    (root / "linked-directory").symlink_to(outside.parent, target_is_directory=True)
    image = _write(root / "real.png", b"first")
    first = catalog_reference_library(root)
    assert first["total"] == 1
    image.write_bytes(b"changed")
    second = catalog_reference_library(root)
    assert first["items"][0]["media"]["token"] != second["items"][0]["media"]["token"]


def test_reference_library_keeps_unpreviewable_rows_visible(tmp_path, monkeypatch):
    from ai_video import provider_console_preparation as preparation

    root = tmp_path / "referces"
    _write(root / "large.png", b"abcdef")
    monkeypatch.setattr(preparation, "_MAX_IMAGE_BYTES", 3)
    result = preparation.catalog_reference_library(root)
    assert result["total"] == 1
    assert result["items"][0]["availability"] == "unavailable"
    assert result["items"][0]["media"] is None
    assert result["_media"] == {}


def _ns(**values):
    return SimpleNamespace(**values)


def _video_request(
    *,
    target_shot_id: str = "shot-1",
    target_shot_revision: int = 1,
    target_shot_content_hash: str = ZERO,
    base_project=None,
    base_registry=None,
):
    return _ns(
        provider_name="provider-test",
        provider_kind="provider-test",
        model_id="model-test",
        provider_profile=_ns(
            profile_id="profile-test",
            profile_version="v1",
            profile_sha256=ZERO,
        ),
        capability_id="capability-test",
        execution_kind=_ns(value="local"),
        billing_kind=_ns(value="local_unmetered"),
        mode=_ns(value="text_to_video"),
        prompt_text="Sealed generation prompt.",
        image_bindings=(),
        media_bindings=(),
        effective_output=_ns(
            model_dump=lambda **_: {
                "duration_seconds": 5,
                "width": 1280,
                "height": 720,
                "container": "mp4",
                "mime_type": "video/mp4",
                "native_audio": False,
            }
        ),
        continuity_binding=None,
        activation_scope=_ns(
            request=_ns(
                target_shot_id=target_shot_id,
                target_shot_revision=target_shot_revision,
                target_shot_content_hash=target_shot_content_hash,
                target_asset_role="generated_video",
                base_project=base_project,
                base_registry=base_registry,
            )
        ),
        output_asset_id="generated-output",
    )


def test_catalog_is_bounded_deterministic_and_does_not_follow_symlinks(tmp_path: Path):
    runs = tmp_path / "runs"
    older = _production_workspace(runs, "run-b/project")
    newer = _production_workspace(runs, "run-a/project")
    legacy_path = runs / "legacy" / "manifest.json"
    _write(
        legacy_path,
        RunManifest(run_id="legacy", updated_at="2026-08-21T01:02:03+00:00").model_dump_json().encode(),
    )
    os.utime(older, ns=(1_000_000_000, 1_000_000_000))
    os.utime(older.parent / "state" / "manifest.json", ns=(1_000_000_000, 1_000_000_000))
    os.utime(newer, ns=(2_000_000_000, 2_000_000_000))
    os.utime(newer.parent / "state" / "manifest.json", ns=(2_000_000_000, 2_000_000_000))
    os.utime(legacy_path, ns=(3_000_000_000, 3_000_000_000))
    outside = _production_workspace(tmp_path, "outside")
    (runs / "linked").symlink_to(outside.parent, target_is_directory=True)
    _production_workspace(runs, "too/deep/for/the/catalog/limit")

    result = provider_console.catalog_runs(runs, max_workspaces=2, max_depth=4)

    assert result["boundary"] == {
        "read_only": True,
        "local_only": True,
        "network": False,
    }
    assert [item["workspace"] for item in result["workspaces"]] == [
        "legacy/manifest.json",
        "run-a/project/project.yaml",
    ]
    assert all("linked" not in item["workspace"] for item in result["workspaces"])


def test_catalog_exposes_typed_latest_video_attempt_without_reordering_by_generic_mtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runs = tmp_path / "runs"
    video_project = _production_workspace(runs, "run-video/project")
    edited_project = _production_workspace(runs, "run-edited/project")
    os.utime(video_project, ns=(1_000_000_000, 1_000_000_000))
    os.utime(video_project.parent / "state" / "manifest.json", ns=(1_000_000_000, 1_000_000_000))
    os.utime(edited_project, ns=(2_000_000_000, 2_000_000_000))
    os.utime(edited_project.parent / "state" / "manifest.json", ns=(2_000_000_000, 2_000_000_000))

    video_attempt = _ns(
        operation="video_generation",
        video_generation_state=_ns(),
        started_at="2026-08-30T04:05:06+00:00",
    )
    manifests = {
        "run-video": _ns(attempts=(video_attempt,)),
        "run-edited": _ns(attempts=()),
    }
    monkeypatch.setattr(
        provider_console,
        "_read_production_manifest_nofollow",
        lambda root: manifests[root.parent.name],
    )

    result = provider_console.catalog_runs(runs)

    assert [item["workspace"] for item in result["workspaces"]] == [
        "run-edited/project/project.yaml",
        "run-video/project/project.yaml",
    ]
    by_workspace = {item["workspace"]: item for item in result["workspaces"]}
    assert by_workspace["run-video/project/project.yaml"]["latest_video_attempt_at"] == (
        "2026-08-30T04:05:06+00:00"
    )
    assert "latest_video_attempt_at" not in by_workspace["run-edited/project/project.yaml"]


def test_catalog_classifies_p0_history_from_manifest_without_removing_it_from_the_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runs = tmp_path / "runs"
    _production_workspace(runs, "ordinary/production")
    _production_workspace(runs, "p0-history/production")
    reads = []

    def read_manifest(root):
        reads.append(root.parent.name)
        pointer = _ns(path="private", content_hash="a" * 64) if root.parent.name == "ordinary" else None
        return _ns(attempts=(), active_p0_qualification_prepared=pointer)

    monkeypatch.setattr(provider_console, "_read_production_manifest_nofollow", read_manifest)
    result = provider_console.catalog_runs(runs, max_depth=3)
    by_run = {row["run_id"]: row for row in result["workspaces"]}
    assert by_run["ordinary"]["history_kind"] == "p0_qualification"
    assert "history_kind" not in by_run["p0-history"]
    assert "private" not in json.dumps(result)
    assert sorted(reads) == ["ordinary", "p0-history"]
    limited = provider_console.catalog_runs(runs, max_workspaces=1)
    assert limited["truncated"] and len(limited["workspaces"]) == 1


def test_catalog_does_not_claim_latest_video_from_invalid_manifest(tmp_path: Path):
    runs = tmp_path / "runs"
    _production_workspace(runs, "invalid/project")

    result = provider_console.catalog_runs(runs)

    assert len(result["workspaces"]) == 1
    assert "latest_video_attempt_at" not in result["workspaces"][0]


def test_catalog_and_detail_support_nested_legacy_output_manifests(tmp_path: Path):
    runs = tmp_path / "runs"
    manifest_path = runs / "legacy-capture" / "output" / "take-r2" / "manifest.json"
    production_state = runs / "legacy-capture" / "output" / "state" / "manifest.json"
    _write(
        manifest_path,
        RunManifest(
            run_id="legacy-run",
            status="failed",
            shots=[ShotRecord(shot_id="shot-1", status="failed")],
        ).model_dump_json().encode(),
    )
    _write(
        production_state,
        RunManifest(run_id="not-a-legacy-workspace").model_dump_json().encode(),
    )

    catalog = provider_console.catalog_runs(runs)

    assert [item["workspace"] for item in catalog["workspaces"]] == [
        "legacy-capture/output/take-r2/manifest.json"
    ]
    detail = provider_console.project_workspace_detail(
        runs, "legacy-capture/output/take-r2/manifest.json"
    )
    assert detail["kind"] == "legacy"
    assert detail["run_id"] == "legacy-run"
    assert detail["shots"] == [
        {"shot_id": "shot-1", "status": "failed", "active_attempt": 0}
    ]
    assert "legacy-capture/output/state/manifest.json" not in {
        item["workspace"] for item in catalog["workspaces"]
    }
    with pytest.raises(ValueError, match="workspace"):
        provider_console.project_workspace_detail(
            runs, "legacy-capture/output/state/manifest.json"
        )


def test_catalog_rejects_missing_or_symlink_runs_root(tmp_path: Path):
    with pytest.raises(ValueError, match="runs root"):
        provider_console.catalog_runs(tmp_path / "missing")
    real = tmp_path / "real"
    real.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)
    with pytest.raises(ValueError, match="runs root"):
        provider_console.catalog_runs(alias)


def test_catalog_enforces_workspace_and_entry_scan_budgets(tmp_path: Path):
    runs = tmp_path / "runs"
    for index in range(6):
        _production_workspace(runs, f"run-{index}/project")

    workspace_limited = provider_console.catalog_runs(
        runs, max_workspaces=10, max_scanned_workspaces=2, max_entries=100,
    )
    assert workspace_limited["scan"]["workspaces"] <= 2
    assert workspace_limited["truncated"] is True

    entry_limited = provider_console.catalog_runs(
        runs, max_workspaces=10, max_scanned_workspaces=10, max_entries=2,
    )
    assert entry_limited["scan"]["entries"] <= 2
    assert entry_limited["truncated"] is True


def test_catalog_discovers_nested_workspaces_before_deep_evidence_exhausts_budget(tmp_path: Path):
    runs = tmp_path / "runs"
    old = _production_workspace(runs, "aaa-old/production")
    evidence = old.parent / "state" / "evidence"
    evidence.mkdir()
    for index in range(100):
        (evidence / f"proof-{index}.json").write_text("{}")
    target = _production_workspace(runs, "zzz-new/repair-v2/production")

    catalog = provider_console.catalog_runs(runs, max_entries=60)

    assert target.relative_to(runs).as_posix() in {
        entry["workspace"] for entry in catalog["workspaces"]
    }
    assert catalog["scan"]["entries"] <= 60


def test_catalog_primary_workspace_is_discovered_before_unregistered_frame_dump(tmp_path: Path):
    runs = tmp_path / "runs"
    frames = runs / "aaa-diagnostic" / "frames"
    frames.mkdir(parents=True)
    for index in range(100):
        (frames / f"frame-{index}.png").write_bytes(b"not-media")
    target = _production_workspace(runs, "zzz-new/production")

    result = provider_console.catalog_runs(runs, max_entries=50)

    assert target.relative_to(runs).as_posix() in {item["workspace"] for item in result["workspaces"]}
    assert result["truncated"] is True
    assert result["scan"]["entries"] <= 50


def test_catalog_entry_budget_limits_scandir_consumption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runs = tmp_path / "runs"
    for index in range(20):
        (runs / f"directory-{index}").mkdir(parents=True)
    real_scandir = os.scandir
    consumed = 0

    class CountingScandir:
        def __init__(self, path):
            self._iterator = real_scandir(path)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self._iterator.close()

        def __iter__(self):
            return self

        def __next__(self):
            nonlocal consumed
            consumed += 1
            return next(self._iterator)

    monkeypatch.setattr(provider_console.os, "scandir", CountingScandir)

    result = provider_console.catalog_runs(runs, max_entries=2)

    assert result["truncated"] is True
    assert result["scan"]["entries"] == 2
    assert consumed <= 3


def test_catalog_keeps_discovering_nested_projects_after_large_frame_directory(tmp_path: Path):
    runs = tmp_path / "runs"
    frames = runs / "aaa-diagnostic" / "frames"
    frames.mkdir(parents=True)
    for index in range(600):
        (frames / f"frame-{index}.png").write_bytes(b"not-media")
    target = _production_workspace(runs, "zzz-current/repair/runtime/A/trial-S02")
    # A recently modified diagnostics directory must not starve sibling projects.
    os.utime(frames, (2_000_000_000, 2_000_000_000))

    result = provider_console.catalog_runs(runs, max_entries=400)

    assert target.relative_to(runs).as_posix() in {item["workspace"] for item in result["workspaces"]}
    assert result["truncated"] is True
    assert result["scan"]["entries"] <= 400


def test_catalog_default_depth_includes_nested_repair_workspace(tmp_path: Path):
    runs = tmp_path / "runs"
    target = _production_workspace(runs, "film/concept/continuation/runtime/A/trial-S02")
    result = provider_console.catalog_runs(runs)
    assert target.relative_to(runs).as_posix() in {item["workspace"] for item in result["workspaces"]}


@pytest.mark.parametrize("review_eligible", [False, True])
def test_production_detail_uses_strict_readers_and_returns_only_whitelisted_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, review_eligible: bool
):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, "demo/project")
    first_frame = _write(project_path.parent / "assets" / "first.png", b"image")
    candidate = _write(project_path.parent / "assets" / "candidate.mp4", b"video-bytes")
    next_candidate = _write(project_path.parent / "assets" / "candidate-next.mp4", b"next-video")
    first_record = _ns(
        asset_id="first-frame", asset_type=_ns(value="image"), mime_type="image/png",
        size_bytes=5, width=1280, height=720, duration_seconds=None, video_metadata=None,
        sha256=hashlib.sha256(b"image").hexdigest(), egress=_ns(remote=False), artifact_path=Path("assets/first.png"),
    )
    video_metadata = _ns(
        frame_count=124, fps_numerator=24, fps_denominator=1,
        duration_milliseconds=5167, codec_name="h264", container_name="mp4",
    )
    video_record = _ns(
        asset_id="video-output", asset_type=_ns(value="video"), mime_type="video/mp4",
        size_bytes=11, width=1344, height=672, duration_seconds=5.167,
        video_metadata=video_metadata, sha256=ONE, egress=_ns(remote=False),
        artifact_path=Path("assets/candidate.mp4"),
    )
    next_video_record = _ns(
        asset_id="video-output-2", asset_type=_ns(value="video"), mime_type="video/mp4",
        size_bytes=10, width=1344, height=672, duration_seconds=5.167,
        video_metadata=video_metadata, sha256="2" * 64, egress=_ns(remote=False),
        artifact_path=Path("assets/candidate-next.mp4"),
    )
    request_pointer = _ns(
        path=Path("state/video-generation/requests/request.json"), file_sha256=ZERO,
        request_receipt_fingerprint=ONE, generation_id="generation-1",
        request_input_hash=ZERO, resolved_generation_hash=ONE, output_asset_id="video-output",
    )
    state = _ns(
        request=request_pointer, phase=_ns(value="activate"), generation_id="generation-1",
        candidate_video_asset_ids=("video-output", "video-output-2"), terminal_frame_evidence=None,
        paid_submit_receipt=None, local_submit_receipt=_ns(path=Path("state/local.json")),
    )
    attempt = _ns(
        attempt_id="attempt-1", operation="video_generation", status=_ns(value="succeeded"),
        started_at="2026-08-21T01:00:00+00:00", finished_at="2026-08-21T01:01:00+00:00",
        video_generation_state=state, error_code=None, error_message="raw secret error",
    )
    shot = _ns(
        shot_id="shot-12", scene_id="cafe", intent="Alice enters", visual_strategy=_ns(value="generated_video"),
        duration_policy=_ns(model_dump=lambda **_: {"mode": "fixed", "seconds": 5.0}), revision=3,
        content_hash=ZERO,
    )
    loaded = _ns(
        root=project_path.parent,
        project=_ns(project_id="demo", title="Demo", revision=7, content_hash=ZERO),
        manifest=_ns(schema_version="2.8", manifest_revision=34, attempts=(attempt,)),
        shots=(shot,), scenes=(_ns(scene_id="cafe", title="Cafe", visual_reference_asset_ids=()),),
        registry=_ns(assets=(first_record, video_record, next_video_record)),
        asset_paths={
            "first-frame": first_frame,
            "video-output": candidate,
            "video-output-2": next_candidate,
        },
    )
    binding = _ns(
        role="first_frame", asset_id="first-frame", mime_type="image/png", width=1280,
        height=720, size_bytes=5, asset_sha256=first_record.sha256,
    )
    original_request = _ns(target_shot_id="shot-12", target_asset_role="generated_video")
    request = _ns(
        provider_name="comfy-local-h3", provider_kind="minimax_h3_fl2va", model_id="minimax-h3-fl2va",
        provider_profile=_ns(profile_id="quality", profile_version="v1", profile_sha256=ZERO),
        capability_id="minimax-h3-local-v1", execution_kind=_ns(value="local"),
        billing_kind=_ns(value="local_unmetered"), mode=_ns(value="image_to_video"),
        effective_output=_ns(model_dump=lambda **_: {
            "duration_seconds": 5, "width": 1344, "height": 672, "fps": 24,
            "container": "mp4", "mime_type": "video/mp4", "native_audio": True,
        }),
        image_bindings=(binding,), continuity_binding=None, activation_scope=_ns(request=original_request),
        generation_id="generation-1", request_input_hash=ZERO, resolved_generation_hash=ONE,
        desired_generation_fingerprint=ONE, output_asset_id="video-output",
        prompt_text="Alice walks into the cafe.",
        effective_negative_prompt_text="DO NOT LEAK NEGATIVE",
        provider_task_binding=_ns(provider_task_id="signed-url-secret"),
    )
    if review_eligible:
        attempt.status = StateCommitStatus.RUNNING
        state.phase = VideoAttemptPhase.VALIDATE
        state.continuity_evaluation = None
        state.local_fetch_receipt = _ns()
        loaded.manifest.active_qa_policy = _ns()
        original_request.target_shot_content_hash = ZERO
        request.continuity_binding = _ns(
            terminal_frame=_ns(source_shot_id="shot-source"),
            target_shot_id=original_request.target_shot_id,
            target_shot_content_hash=ZERO,
        )
    calls: list[object] = []
    monkeypatch.setattr(provider_console, "load_production_project", lambda path: calls.append(path) or loaded)
    monkeypatch.setattr(
        provider_console, "load_video_request_receipt",
        lambda root, pointer: calls.append((root, pointer)) or request,
    )

    before = {path: (path.stat().st_size, path.stat().st_mtime_ns) for path in runs.rglob("*") if path.is_file()}
    result = provider_console.project_workspace_detail(runs, "demo/project/project.yaml")
    after = {path: (path.stat().st_size, path.stat().st_mtime_ns) for path in runs.rglob("*") if path.is_file()}

    assert calls[0] == project_path
    assert calls[1] == (project_path.parent, request_pointer)
    assert before == after
    assert result["project"] == {
        "project_id": "demo", "title": "Demo", "revision": 7, "content_hash": ZERO,
    }
    assert result["attempts"][0]["provider"]["name"] == "comfy-local-h3"
    assert result["attempts"][0]["continuity_review_eligible"] is review_eligible
    assert result["attempts"][0]["target_shot_id"] == "shot-12"
    assert result["attempts"][0]["mode"] == "image_to_video"
    assert result["attempts"][0]["generation_type"] == "I2V"
    assert result["attempts"][0]["prompt_text"] == "Alice walks into the cafe."
    assert [item["role"] for item in result["attempts"][0]["input_bindings"]] == [
        "first_frame"
    ]
    assert result["attempts"][0]["input_bindings"][0]["media"]["token"]
    assert result["attempts"][0]["first_frame_media"]["token"]
    assert result["attempts"][0]["candidate_media"]["token"]
    assert result["attempts"][0]["candidate_media"]["asset_id"] == "video-output-2"
    assert result["attempts"][0]["candidate_media_items"] == [
        {
            "role": "candidate",
            "asset_id": "video-output",
            "media": result["attempts"][0]["candidate_media_items"][0]["media"],
        },
        {
            "role": "candidate",
            "asset_id": "video-output-2",
            "media": result["attempts"][0]["candidate_media"],
        },
    ]
    assert result["attempts"][0]["candidate_media_truncated"] is False
    assert [item["asset_id"] for item in result["workspace_media"]] == [
        "first-frame",
        "video-output",
        "video-output-2",
    ]
    assert result["workspace_media_truncated"] is False
    assert result["operation_summary"] == [
        {"operation": "video_generation", "count": 1}
    ]
    assert set(result["_media"]) == {
        result["attempts"][0]["first_frame_media"]["token"],
        result["attempts"][0]["candidate_media_items"][0]["media"]["token"],
        result["attempts"][0]["candidate_media"]["token"],
    }
    serialized_public = json.dumps({key: value for key, value in result.items() if key != "_media"})
    assert str(tmp_path) not in serialized_public
    assert "DO NOT LEAK NEGATIVE" not in serialized_public
    assert "signed-url-secret" not in serialized_public
    assert "raw secret error" not in serialized_public


def test_production_detail_reopens_exact_historical_shot_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, "historical/project")
    target_hash = "2" * 64
    registry_hash = "3" * 64
    historical_project_path = Path(
        f"state/projects/project.2.{ONE}.yaml"
    )
    historical_registry_path = Path(f"assets/registry.{registry_hash}.json")
    project_bytes = b"historical-project-snapshot"
    registry_bytes = b"historical-registry-snapshot"
    _write(project_path.parent / historical_project_path, project_bytes)
    _write(project_path.parent / historical_registry_path, registry_bytes)
    base_project = _ns(
        path=historical_project_path,
        revision=2,
        content_hash=ONE,
        file_sha256=hashlib.sha256(project_bytes).hexdigest(),
    )
    base_registry = _ns(
        path=historical_registry_path,
        revision_id=registry_hash,
        content_hash=registry_hash,
        file_sha256=hashlib.sha256(registry_bytes).hexdigest(),
    )
    state = _ns(
        request=_ns(path=Path("state/video-generation/requests/request.json")),
        phase=_ns(value="validate"),
        generation_id="generation-history",
        candidate_video_asset_ids=(),
        local_fetch_receipt=None,
        fetch_receipt=None,
    )
    attempt = _ns(
        attempt_id="attempt-history",
        operation="video_generation",
        status=_ns(value="failed"),
        started_at="2026-08-28T01:00:00+00:00",
        finished_at="2026-08-28T01:01:00+00:00",
        video_generation_state=state,
        base_project=base_project,
        base_registry=base_registry,
        error_code="secret /private/provider failure",
        error_message="raw /private/provider failure",
    )
    active_shot = _ns(
        shot_id="shot-history",
        scene_id="active-scene",
        intent="Current active intent must not replace history.",
        visual_strategy=_ns(value="generated_video"),
        duration_policy=None,
        revision=3,
        content_hash="4" * 64,
    )
    loaded = _ns(
        root=project_path.parent,
        project=_ns(project_id="historical", title="Historical", revision=3, content_hash="4" * 64),
        manifest=_ns(schema_version="2.14", manifest_revision=8, attempts=(attempt,)),
        shots=(active_shot,),
        registry=_ns(assets=()),
        asset_paths={},
    )
    historical_shot = _ns(
        shot_id="shot-history",
        storyboard_beat_id="beat-arrival",
        scene_id="cafe-history",
        intent="Alice enters the cafe in the sealed storyboard.",
        dialogue="Alice: We made it.",
        narration="Rain fades behind the glass.",
        duration_policy=_ns(
            model_dump=lambda **_: {"mode": "fixed", "seconds": 5.0}
        ),
        character_ids=("alice", "bob"),
        continuity_constraints=("screen-left-to-right", "warm-key-light"),
        visual_strategy=_ns(value="generated_video"),
        motion_directives=(
            _ns(kind="pan", parameters={"direction": "left", "speed": 2}),
        ),
        generated_video_rationale="Character motion requires generated video.",
        revision=2,
        content_hash=target_hash,
    )
    historical = _ns(
        root=project_path.parent,
        project=_ns(project_id="historical", revision=2, content_hash=ONE),
        registry=_ns(revision_id=registry_hash, content_hash=registry_hash),
        shots=(historical_shot,),
    )
    request = _video_request(
        target_shot_id="shot-history",
        target_shot_revision=2,
        target_shot_content_hash=target_hash,
        base_project=base_project,
        base_registry=base_registry,
    )
    assert not hasattr(request, "base_project")
    assert request.activation_scope.request.base_project == base_project
    reopen_calls = []
    monkeypatch.setattr(provider_console, "load_production_project", lambda _path: loaded)
    monkeypatch.setattr(provider_console, "load_video_request_receipt", lambda *_: request)
    monkeypatch.setattr(
        provider_console,
        "load_production_project_candidate",
        lambda root, manifest, project_pointer, registry_pointer: reopen_calls.append(
            (root, manifest, project_pointer, registry_pointer)
        )
        or historical,
    )
    before = {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in runs.rglob("*")
        if path.is_file()
    }

    result = provider_console.project_workspace_detail(
        runs, "historical/project/project.yaml"
    )

    after = {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in runs.rglob("*")
        if path.is_file()
    }
    projected = result["attempts"][0]
    assert before == after
    assert reopen_calls == [
        (
            project_path.parent,
            loaded.manifest,
            historical_project_path,
            historical_registry_path,
        )
    ]
    assert projected["target_shot_revision"] == 2
    assert projected["target_shot_content_hash"] == target_hash
    assert projected["shot_snapshot_status"] == "verified"
    assert projected["shot_snapshot"] == {
        "shot_id": "shot-history",
        "storyboard_beat_id": "beat-arrival",
        "scene_id": "cafe-history",
        "intent": "Alice enters the cafe in the sealed storyboard.",
        "dialogue": "Alice: We made it.",
        "narration": "Rain fades behind the glass.",
        "duration_policy": {"mode": "fixed", "seconds": 5.0},
        "character_ids": ["alice", "bob"],
        "continuity_constraints": ["screen-left-to-right", "warm-key-light"],
        "visual_strategy": "generated_video",
        "motion_directives": [
            {"kind": "pan", "parameters": {"direction": "left", "speed": 2}}
        ],
        "generated_video_rationale": "Character motion requires generated video.",
        "revision": 2,
        "content_hash": target_hash,
    }
    assert projected["error_code"] == "unclassified_failure"
    public = json.dumps({key: value for key, value in result.items() if key != "_media"})
    assert "secret /private/provider failure" not in public
    assert "raw /private/provider failure" not in public
    assert result["shots"][0]["intent"] == "Current active intent must not replace history."


def test_production_detail_rejects_active_shot_when_sealed_base_mismatches_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, "active-base-mismatch/project")
    shot = _ns(
        shot_id="shot-active",
        revision=1,
        content_hash=ZERO,
        intent="Active Shot must not bypass sealed base validation.",
    )
    attempt_project = _ns(path=Path("state/projects/attempt.yaml"))
    attempt_registry = _ns(path=Path("assets/attempt.json"))
    attempt = _ns(
        attempt_id="attempt-active",
        operation="video_generation",
        status=_ns(value="failed"),
        started_at="2026-08-28T01:00:00+00:00",
        finished_at="2026-08-28T01:01:00+00:00",
        video_generation_state=_ns(
            request=object(),
            phase=_ns(value="validate"),
            generation_id="generation-active",
            candidate_video_asset_ids=(),
            local_fetch_receipt=None,
            fetch_receipt=None,
        ),
        base_project=attempt_project,
        base_registry=attempt_registry,
        error_code="video_provider_failed",
    )
    loaded = _ns(
        root=project_path.parent,
        project=_ns(project_id="active", title="Active", revision=1, content_hash=ZERO),
        manifest=_ns(schema_version="2.14", manifest_revision=1, attempts=(attempt,)),
        shots=(shot,),
        registry=_ns(assets=()),
        asset_paths={},
    )
    request = _video_request(
        target_shot_id="shot-active",
        target_shot_revision=1,
        target_shot_content_hash=ZERO,
        base_project=_ns(path=Path("state/projects/other.yaml")),
        base_registry=attempt_registry,
    )
    monkeypatch.setattr(provider_console, "load_production_project", lambda _path: loaded)
    monkeypatch.setattr(provider_console, "load_video_request_receipt", lambda *_: request)
    monkeypatch.setattr(
        provider_console,
        "load_production_project_candidate",
        lambda *_: pytest.fail("mismatched sealed base must fail before historical reopen"),
    )

    projected = provider_console.project_workspace_detail(
        runs, "active-base-mismatch/project/project.yaml"
    )["attempts"][0]

    assert projected["shot_snapshot_status"] == "unavailable"
    assert projected["shot_snapshot"] is None


@pytest.mark.parametrize(
    "mismatch",
    [
        "project_file",
        "registry_file",
        "project_identity",
        "registry_identity",
        "shot_identity",
    ],
)
def test_production_detail_marks_inexact_historical_shot_snapshot_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mismatch: str
):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, f"inexact-{mismatch}/project")
    target_hash = "2" * 64
    registry_hash = "3" * 64
    historical_project_path = Path(f"state/projects/project.2.{ONE}.yaml")
    historical_registry_path = Path(f"assets/registry.{registry_hash}.json")
    project_bytes = b"historical-project-snapshot"
    registry_bytes = b"historical-registry-snapshot"
    _write(project_path.parent / historical_project_path, project_bytes)
    _write(project_path.parent / historical_registry_path, registry_bytes)
    base_project = _ns(
        path=historical_project_path,
        revision=2,
        content_hash=ONE,
        file_sha256=(
            ZERO
            if mismatch == "project_file"
            else hashlib.sha256(project_bytes).hexdigest()
        ),
    )
    base_registry = _ns(
        path=historical_registry_path,
        revision_id=registry_hash,
        content_hash=registry_hash,
        file_sha256=(
            ZERO
            if mismatch == "registry_file"
            else hashlib.sha256(registry_bytes).hexdigest()
        ),
    )
    state = _ns(
        request=object(),
        phase=_ns(value="validate"),
        generation_id="generation-inexact",
        candidate_video_asset_ids=(),
        local_fetch_receipt=None,
        fetch_receipt=None,
    )
    attempt = _ns(
        attempt_id="attempt-inexact",
        operation="video_generation",
        status=_ns(value="failed"),
        started_at="2026-08-28T01:00:00+00:00",
        finished_at="2026-08-28T01:01:00+00:00",
        video_generation_state=state,
        base_project=base_project,
        base_registry=base_registry,
        error_code="video_provider_failed",
        error_message="must stay private",
    )
    loaded = _ns(
        root=project_path.parent,
        project=_ns(project_id="inexact", title="Inexact", revision=3, content_hash="4" * 64),
        manifest=_ns(schema_version="2.14", manifest_revision=8, attempts=(attempt,)),
        shots=(
            _ns(
                shot_id="shot-inexact",
                revision=3,
                content_hash="4" * 64,
            ),
        ),
        registry=_ns(assets=()),
        asset_paths={},
    )
    historical = _ns(
        root=project_path.parent,
        project=_ns(
            project_id="inexact",
            revision=9 if mismatch == "project_identity" else 2,
            content_hash=ONE,
        ),
        registry=_ns(
            revision_id=("9" * 64 if mismatch == "registry_identity" else registry_hash),
            content_hash=registry_hash,
        ),
        shots=(
            _ns(
                shot_id="shot-inexact",
                revision=9 if mismatch == "shot_identity" else 2,
                content_hash=target_hash,
            ),
        ),
    )
    request = _video_request(
        target_shot_id="shot-inexact",
        target_shot_revision=2,
        target_shot_content_hash=target_hash,
        base_project=base_project,
        base_registry=base_registry,
    )
    monkeypatch.setattr(provider_console, "load_production_project", lambda _path: loaded)
    monkeypatch.setattr(provider_console, "load_video_request_receipt", lambda *_: request)
    monkeypatch.setattr(
        provider_console,
        "load_production_project_candidate",
        lambda *_: historical,
    )

    result = provider_console.project_workspace_detail(
        runs, f"inexact-{mismatch}/project/project.yaml"
    )

    projected = result["attempts"][0]
    assert projected["shot_snapshot_status"] == "unavailable"
    assert projected["shot_snapshot"] is None
    assert "must stay private" not in json.dumps(result)


@pytest.mark.parametrize(
    ("fetch_kind", "attempt_status"),
    [("local", "failed"), ("remote", "running")],
)
def test_production_detail_projects_strict_fetched_media_without_candidate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fetch_kind: str,
    attempt_status: str,
):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, f"fetched-{fetch_kind}/project")
    payload = f"exact-{fetch_kind}-fetched-video".encode()
    artifact_sha256 = hashlib.sha256(payload).hexdigest()
    artifact_path = Path(
        f"state/video-generation/fetch/files/{artifact_sha256}.mp4"
    )
    _write(project_path.parent / artifact_path, payload)
    fetch_pointer = _ns(
        path=Path(f"state/video-generation/{fetch_kind}/fetch-receipt.json"),
        artifact_path=artifact_path,
        artifact_sha256=artifact_sha256,
        artifact_size_bytes=len(payload),
    )
    state = _ns(
        request=object(),
        phase=_ns(value="validate"),
        generation_id=f"generation-{fetch_kind}",
        candidate_video_asset_ids=(),
        local_fetch_receipt=fetch_pointer if fetch_kind == "local" else None,
        fetch_receipt=fetch_pointer if fetch_kind == "remote" else None,
    )
    attempt = _ns(
        attempt_id=f"attempt-{fetch_kind}",
        operation="video_generation",
        status=_ns(value=attempt_status),
        started_at="2026-08-28T01:00:00+00:00",
        finished_at=(
            "2026-08-28T01:01:00+00:00" if attempt_status == "failed" else None
        ),
        video_generation_state=state,
        error_code=("video_provider_failed" if attempt_status == "failed" else None),
        error_message="raw fetched failure",
    )
    shot = _ns(
        shot_id="shot-fetched",
        scene_id="scene-fetched",
        intent="Inspect the fetched output.",
        visual_strategy=_ns(value="generated_video"),
        duration_policy=None,
        revision=1,
        content_hash=ZERO,
    )
    loaded = _ns(
        root=project_path.parent,
        project=_ns(project_id="fetched", title="Fetched", revision=1, content_hash=ZERO),
        manifest=_ns(schema_version="2.14", manifest_revision=5, attempts=(attempt,)),
        shots=(shot,),
        registry=_ns(assets=()),
        asset_paths={},
    )
    request = _video_request(
        target_shot_id="shot-fetched",
        target_shot_revision=1,
        target_shot_content_hash=ZERO,
    )
    loader_calls = []

    def reopen_receipt(root, pointer):
        loader_calls.append((fetch_kind, root, pointer))
        return _ns(
            artifact_sha256=artifact_sha256,
            size_bytes=len(payload),
            content_type="video/mp4",
        )

    def wrong_loader(*_args):
        raise AssertionError("wrong fetch receipt loader")

    monkeypatch.setattr(provider_console, "load_production_project", lambda _path: loaded)
    monkeypatch.setattr(provider_console, "load_video_request_receipt", lambda *_: request)
    monkeypatch.setattr(
        provider_console,
        "load_local_video_fetch_receipt",
        reopen_receipt if fetch_kind == "local" else wrong_loader,
    )
    monkeypatch.setattr(
        provider_console,
        "load_video_fetch_receipt",
        reopen_receipt if fetch_kind == "remote" else wrong_loader,
    )
    before = {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in runs.rglob("*")
        if path.is_file()
    }

    result = provider_console.project_workspace_detail(
        runs, f"fetched-{fetch_kind}/project/project.yaml"
    )

    after = {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in runs.rglob("*")
        if path.is_file()
    }
    projected = result["attempts"][0]
    media = projected["fetched_media"]
    assert before == after
    assert loader_calls == [(fetch_kind, project_path.parent, fetch_pointer)]
    assert projected["candidate_media"] is None
    assert media == {
        "token": media["token"],
        "mime_type": "video/mp4",
        "bytes": len(payload),
        "sha256": artifact_sha256,
        "source_kind": "fetched_evidence",
    }
    assert result["_media"][media["token"]] == {
        "source_path": str(project_path.parent / artifact_path),
        "mime_type": "video/mp4",
        "bytes": len(payload),
        "sha256": artifact_sha256,
    }
    public = json.dumps({key: value for key, value in result.items() if key != "_media"})
    assert str(tmp_path) not in public
    assert "raw fetched failure" not in public


@pytest.mark.parametrize(
    ("mode", "roles", "media_roles", "expected_generation_type"),
    [
        ("text_to_video", (), (), "T2V"),
        ("image_to_video", ("first_frame",), (), "I2V"),
        ("image_to_video", ("first_frame", "last_frame"), (), "FL2V"),
        (
            "reference_to_video",
            ("reference",),
            (("video", "reference_video"),),
            "R2V",
        ),
    ],
)
def test_production_detail_projects_mode_specific_prompt_and_image_inputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    roles: tuple[str, ...],
    media_roles: tuple[tuple[str, str], ...],
    expected_generation_type: str,
):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, f"mode-{expected_generation_type.lower()}")
    assets = []
    asset_paths = {}
    bindings = []
    media_bindings = []
    for index, role in enumerate(roles):
        asset_id = f"{role}-{index}"
        payload = f"{role}-{index}".encode()
        asset_path = _write(project_path.parent / "assets" / f"{asset_id}.png", payload)
        assets.append(
            _ns(
                asset_id=asset_id,
                asset_type=_ns(value="image"),
                mime_type="image/png",
                size_bytes=len(payload),
                width=1280,
                height=720,
                duration_seconds=None,
                video_metadata=None,
                sha256=hashlib.sha256(payload).hexdigest(),
                egress=_ns(remote=False),
            )
        )
        asset_paths[asset_id] = asset_path
        bindings.append(_ns(role=role, asset_id=asset_id, mime_type="image/png",
                            asset_sha256=assets[-1].sha256, size_bytes=len(payload)))
    for index, (kind, role) in enumerate(media_roles, start=len(roles)):
        asset_id = f"{role}-{index}"
        payload = f"{role}-{index}".encode()
        asset_path = _write(project_path.parent / "assets" / f"{asset_id}.mp4", payload)
        assets.append(
            _ns(
                asset_id=asset_id,
                asset_type=_ns(value="video"),
                mime_type="video/mp4",
                size_bytes=len(payload),
                width=1280,
                height=720,
                duration_seconds=5,
                video_metadata=_ns(
                    frame_count=120,
                    fps_numerator=24,
                    fps_denominator=1,
                ),
                sha256=hashlib.sha256(payload).hexdigest(),
                egress=_ns(remote=False),
            )
        )
        asset_paths[asset_id] = asset_path
        media_bindings.append(
            _ns(kind=kind, role=role, asset_id=asset_id, mime_type="video/mp4",
                asset_sha256=assets[-1].sha256, size_bytes=len(payload))
        )
    state = _ns(
        request=_ns(path=Path("state/video-generation/requests/request.json")),
        phase=_ns(value="submit_intent"),
        generation_id=f"generation-{expected_generation_type.lower()}",
        candidate_video_asset_ids=(),
    )
    attempt = _ns(
        attempt_id=f"attempt-{expected_generation_type.lower()}",
        operation="video_generation",
        status=_ns(value="running"),
        started_at="2026-08-22T01:00:00+00:00",
        finished_at=None,
        video_generation_state=state,
    )
    loaded = _ns(
        root=project_path.parent,
        project=_ns(
            project_id=f"mode-{expected_generation_type.lower()}",
            title=f"Mode {expected_generation_type}",
            revision=1,
            content_hash=ZERO,
        ),
        manifest=_ns(schema_version="2.8", manifest_revision=1, attempts=(attempt,)),
        shots=(_ns(shot_id="shot-mode"),),
        registry=_ns(assets=tuple(assets)),
        asset_paths=asset_paths,
    )
    request = _ns(
        provider_name="provider-mode-test",
        provider_kind="provider-mode-test",
        model_id="model-mode-test",
        provider_profile=_ns(
            profile_id="profile-mode-test",
            profile_version="v1",
            profile_sha256=ZERO,
        ),
        capability_id="capability-mode-test",
        execution_kind=_ns(value="local"),
        billing_kind=_ns(value="local_unmetered"),
        mode=_ns(value=mode),
        prompt_text=f"Prompt for {expected_generation_type}",
        image_bindings=tuple(bindings),
        media_bindings=tuple(media_bindings),
        effective_output=_ns(
            model_dump=lambda **_: {
                "duration_seconds": 5,
                "width": 1280,
                "height": 720,
                "container": "mp4",
                "mime_type": "video/mp4",
                "native_audio": False,
            }
        ),
        continuity_binding=None,
        activation_scope=None,
        output_asset_id="generated-output",
    )
    monkeypatch.setattr(provider_console, "load_production_project", lambda _path: loaded)
    monkeypatch.setattr(
        provider_console,
        "load_video_request_receipt",
        lambda _root, _pointer: request,
    )

    result = provider_console.project_workspace_detail(
        runs, f"mode-{expected_generation_type.lower()}/project.yaml"
    )
    projected = result["attempts"][0]

    assert projected["mode"] == mode
    assert projected["generation_type"] == expected_generation_type
    assert projected["prompt_text"] == f"Prompt for {expected_generation_type}"
    assert [item["role"] for item in projected["input_bindings"]] == [
        *roles,
        *(role for _kind, role in media_roles),
    ]
    assert [item["kind"] for item in projected["input_bindings"]] == [
        *("image" for _role in roles),
        *(kind for kind, _role in media_roles),
    ]
    assert [item["mime_type"] for item in projected["input_bindings"]] == [
        *("image/png" for _role in roles),
        *("video/mp4" for _kind, _role in media_roles),
    ]
    assert all(item["media"]["token"] for item in projected["input_bindings"])
    assert [item["media"]["mime_type"] for item in projected["input_bindings"]] == [
        *("image/png" for _role in roles),
        *("video/mp4" for _kind, _role in media_roles),
    ]
    assert projected["fetched_media"] is None


def test_production_detail_keeps_valid_workspace_readable_without_video_attempts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, "still-images/project")
    image_path = _write(project_path.parent / "assets" / "scene.png", b"scene-image")
    image_record = _ns(
        asset_id="scene-image",
        asset_type=_ns(value="image"),
        mime_type="image/png",
        size_bytes=11,
        width=1280,
        height=720,
        duration_seconds=None,
        video_metadata=None,
        sha256=ZERO,
        egress=_ns(remote=False),
    )
    image_attempt = _ns(operation="image_generation")
    loaded = _ns(
        root=project_path.parent,
        project=_ns(
            project_id="still-images",
            title="Still Images",
            revision=2,
            content_hash=ZERO,
        ),
        manifest=_ns(
            schema_version="2.8",
            manifest_revision=4,
            attempts=(image_attempt,),
        ),
        shots=(_ns(shot_id="shot-1"),),
        registry=_ns(assets=(image_record,)),
        asset_paths={"scene-image": image_path},
    )
    monkeypatch.setattr(provider_console, "load_production_project", lambda _path: loaded)

    result = provider_console.project_workspace_detail(
        runs, "still-images/project/project.yaml"
    )

    assert result["status"] == "valid"
    assert result["attempts"] == []
    assert result["operation_summary"] == [
        {"operation": "image_generation", "count": 1}
    ]
    assert [item["asset_id"] for item in result["workspace_media"]] == [
        "scene-image"
    ]
    assert result["workspace_media_truncated"] is False
    serialized_public = json.dumps(
        {key: value for key, value in result.items() if key != "_media"}
    )
    assert str(tmp_path) not in serialized_public


def test_authored_references_are_visible_before_generation_using_strict_project(tmp_path: Path):
    from production_project_factory import write_production_project

    runs = tmp_path / "runs"
    root = runs / "prepared"
    write_production_project(root)
    before = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    result = provider_console.project_workspace_detail(runs, "prepared/project.yaml")

    assert result["status"] == "valid"
    assert result["attempts"] == []
    references = result["shots"][0]["authored_references"]
    assert {r["source_kind"] for r in references} >= {"character", "scene", "shot"}
    assert all(r["asset_id"] == "image-hero-1" for r in references)
    assert all(r["media"]["token"] in result["_media"] for r in references)
    assert all(r["binding_status"] == "authored" for r in references)
    assert result["shots"][0]["authored_references_truncated"] is False
    assert before == {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    assert str(root) not in json.dumps({k: v for k, v in result.items() if k != "_media"})

    # Changed bytes must fail strict reopen, not expose stale authored references.
    loaded = provider_console.load_production_project(root / "project.yaml")
    image = loaded.asset_paths["image-hero-1"]
    image.write_bytes(b"x" * image.stat().st_size)
    invalid = provider_console.project_workspace_detail(runs, "prepared/project.yaml")
    assert invalid["status"] == "invalid"
    assert not invalid.get("shots")


def test_authored_references_keep_each_shot_asset_assignment(tmp_path: Path):
    from production_project_factory import write_and_load_two_shot_project

    runs = tmp_path / "runs"
    write_and_load_two_shot_project(runs / "two-shots")
    result = provider_console.project_workspace_detail(runs, "two-shots/project.yaml")
    assert result["status"] == "valid"
    for index, shot in enumerate(result["shots"], start=1):
        own = [r for r in shot["authored_references"] if r["source_kind"] == "shot"]
        assert {r["asset_id"] for r in own} == {f"image-shot-{index}"}
        assert all(r["source_id"] == shot["shot_id"] for r in own)


def test_production_workspace_media_projection_is_bounded_and_sanitized(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, "large-registry/project")
    assets = []
    asset_paths = {}
    for index in range(33):
        asset_id = f"image-{index:02d}"
        payload = f"asset-{index:02d}".encode()
        asset_path = _write(project_path.parent / "assets" / f"{asset_id}.png", payload)
        assets.append(
            _ns(
                asset_id=asset_id,
                asset_type=_ns(value="image"),
                mime_type="image/png",
                size_bytes=len(payload),
                width=640,
                height=360,
                duration_seconds=None,
                video_metadata=None,
                sha256=f"{index:064x}",
                egress=_ns(remote=False),
            )
        )
        asset_paths[asset_id] = asset_path
    loaded = _ns(
        root=project_path.parent,
        project=_ns(
            project_id="large-registry",
            title="Large Registry",
            revision=1,
            content_hash=ONE,
        ),
        manifest=_ns(
            schema_version="2.8",
            manifest_revision=9,
            attempts=(_ns(operation="asset_registration"),),
        ),
        shots=(_ns(shot_id="prepared", required_asset_roles=(
            _ns(role="reference", asset_ids=tuple(f"image-{i:02d}" for i in range(33))),
        )),),
        registry=_ns(assets=tuple(reversed(assets))),
        asset_paths=asset_paths,
    )
    monkeypatch.setattr(provider_console, "load_production_project", lambda _path: loaded)

    result = provider_console.project_workspace_detail(
        runs, "large-registry/project/project.yaml"
    )

    assert result["status"] == "valid"
    assert result["attempts"] == []
    assert result["operation_summary"] == [
        {"operation": "asset_registration", "count": 1}
    ]
    assert len(result["workspace_media"]) == 32
    assert len(result["shots"][0]["authored_references"]) == 33
    assert result["shots"][0]["authored_references"][-1]["asset_id"] == "image-32"
    assert result["shots"][0]["authored_references_truncated"] is False
    assert [item["asset_id"] for item in result["workspace_media"]] == [
        f"image-{index:02d}" for index in range(32)
    ]
    assert result["workspace_media"][0]["modified_at"] == (
        provider_console._iso_mtime(asset_paths["image-00"])
    )
    assert result["workspace_media_truncated"] is True
    serialized_public = json.dumps(
        {key: value for key, value in result.items() if key != "_media"}
    )
    assert str(tmp_path) not in serialized_public


def test_invalid_selected_production_fails_closed_with_sanitized_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runs = tmp_path / "runs"
    _production_workspace(runs, "broken")

    def fail(_path):
        raise AiVideoError(code="manifest_invalid", user_message="unsafe /private/path", technical_detail="secret", retryable=False)

    monkeypatch.setattr(provider_console, "load_production_project", fail)
    result = provider_console.project_workspace_detail(runs, "broken/project.yaml")
    assert result["status"] == "invalid"
    assert result["error"] == {
        "code": "PRODUCTION_PROJECT_INVALID",
        "message": "该 Production workspace 无法通过严格校验。",
    }
    assert "private" not in json.dumps(result)


def test_video_evidence_detail_recovers_active_candidate_without_validating_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, "historical")
    active_project = _ns(path=Path("state/projects/project.1.yaml"))
    active_registry = _ns(path=Path("assets/registry.1.json"))
    manifest = _ns(
        active_project=active_project,
        active_registry=active_registry,
        attempts=(),
        schema_version="2.8",
        manifest_revision=7,
    )
    loaded = _ns(
        root=project_path.parent,
        registry=_ns(assets=()),
        manifest=manifest,
        asset_paths={},
        shots=(),
        project=_ns(
            project_id="historical",
            title="Historical project",
            revision=1,
            content_hash=ZERO,
        ),
    )

    monkeypatch.setattr(
        provider_console,
        "load_production_project",
        lambda _path: (_ for _ in ()).throw(AiVideoError(
            code="manifest_invalid",
            user_message="invalid",
            technical_detail="active render audit failed",
            retryable=False,
        )),
    )
    monkeypatch.setattr(
        provider_console_video_evidence,
        "load_production_project",
        lambda _path: (_ for _ in ()).throw(AiVideoError(
            code="manifest_invalid",
            user_message="invalid",
            technical_detail="active render audit failed",
            retryable=False,
        )),
    )
    monkeypatch.setattr(
        provider_console_video_evidence,
        "_read_manifest_for_evidence",
        lambda _root: manifest,
    )
    monkeypatch.setattr(
        provider_console_video_evidence,
        "load_production_project_candidate",
        lambda root, selected_manifest, project, registry: loaded,
    )

    strict = provider_console.project_workspace_detail(runs, "historical/project.yaml")
    recovered = provider_console_video_evidence.project_workspace_video_evidence(
        runs, "historical/project.yaml"
    )

    assert strict["status"] == "invalid"
    assert recovered["status"] == "recovered_video_evidence"
    assert recovered["workspace_strict_status"] == "invalid"
    assert recovered["attempts"] == []
    assert str(tmp_path) not in json.dumps(recovered)


def test_video_evidence_recovery_rejects_symlinked_manifest(tmp_path: Path):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, "historical")
    manifest_path = project_path.parent / "state" / "manifest.json"
    outside = _write(tmp_path / "outside-manifest.json")
    manifest_path.unlink()
    manifest_path.symlink_to(outside)

    with pytest.raises(ValueError, match="contained regular file"):
        provider_console_video_evidence._read_manifest_for_evidence(
            project_path.parent
        )


def test_invalid_video_request_receipt_fails_closed_instead_of_hiding_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, "broken-request")
    request_pointer = _ns(path=Path("state/video-generation/requests/missing.json"))
    state = _ns(request=request_pointer)
    attempt = _ns(operation="video_generation", video_generation_state=state)
    loaded = _ns(
        root=project_path.parent,
        registry=_ns(assets=()),
        manifest=_ns(attempts=(attempt,)),
        asset_paths={},
    )
    monkeypatch.setattr(provider_console, "load_production_project", lambda _path: loaded)
    monkeypatch.setattr(
        provider_console,
        "load_video_request_receipt",
        lambda _root, _pointer: (_ for _ in ()).throw(ValueError("raw /private/request failure")),
    )

    result = provider_console.project_workspace_detail(runs, "broken-request/project.yaml")

    assert result["status"] == "invalid"
    assert result["error"] == {
        "code": "VIDEO_REQUEST_INVALID",
        "message": "该 workspace 的 video request evidence 无法通过严格校验。",
    }
    assert result["attempts"] == []
    assert "private" not in json.dumps(result)


@pytest.mark.parametrize("unavailable", [
    None, "terminal", "polling", "evaluated", "missing_terminal", "no_binding",
    "no_policy", "no_fetch", "two_fetches", "wrong_target",
])
def test_continuity_review_projection_is_exact_sanitized_and_read_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unavailable: str | None
):
    runs = tmp_path / "runs"
    project_path = _production_workspace(runs, "continuity/project")
    artifact_bytes = b"exact-fetched-video"
    artifact_sha256 = hashlib.sha256(artifact_bytes).hexdigest()
    artifact_path = Path(
        f"state/video-generation/fetch/files/{artifact_sha256}.mp4"
    )
    _write(project_path.parent / artifact_path, artifact_bytes)
    constraints = ContinuityConstraintSet.create(
        scene_identity=ContinuityArtifactIdentity(
            artifact_id="scene-cafe", revision=1, content_hash="2" * 64
        ),
        character_identities=(
            ContinuityArtifactIdentity(
                artifact_id="character-alice", revision=1, content_hash="3" * 64
            ),
        ),
        camera_axis="screen left to right",
        framing="medium shot",
        lighting="warm practical light",
        color="amber and teal",
        motion_direction="Alice exits frame right",
        exit_state="Alice is outside the source frame",
        entrance_state="Alice enters target frame from left",
    )
    binding = ContinuityReferenceBinding.create(
        role="first_frame",
        terminal_frame=_terminal_frame(source_shot_id="shot-source"),
        target_shot_id="shot-target",
        target_shot_revision=1,
        target_shot_content_hash="4" * 64,
        constraints=constraints,
    )
    request = _ns(
        continuity_binding=binding,
        activation_scope=_ns(
            request=_ns(
                target_shot_id="shot-target",
                target_shot_content_hash="4" * 64,
            )
        ),
        resolved_generation_hash="5" * 64,
    )
    pointer = _ns(
        artifact_path=artifact_path,
        artifact_sha256=artifact_sha256,
        artifact_size_bytes=len(artifact_bytes),
    )
    state = _ns(
        phase=VideoAttemptPhase.VALIDATE,
        request=object(),
        local_fetch_receipt=pointer,
        fetch_receipt=None,
        continuity_evaluation=None,
    )
    attempt = _ns(
        attempt_id="attempt-1",
        operation="video_generation",
        status=StateCommitStatus.RUNNING,
        video_generation_state=state,
    )
    policy_pointer = _ns(
        policy_id="continuity-policy",
        policy_version="1",
        content_hash="6" * 64,
    )
    policy = _ns(
        policy_id=policy_pointer.policy_id,
        policy_version=policy_pointer.policy_version,
        content_hash=policy_pointer.content_hash,
        semantic_authorities=(AUTOMATIC, HUMAN),
    )
    shots = (
        _ns(
            shot_id="shot-source", scene_id="scene-cafe", intent="Alice exits",
            visual_strategy=_ns(value="generated_video"), duration_policy=None,
            revision=1, content_hash="7" * 64,
        ),
        _ns(
            shot_id="shot-target", scene_id="scene-cafe", intent="Alice enters",
            visual_strategy=_ns(value="generated_video"), duration_policy=None,
            revision=2, content_hash="4" * 64,
        ),
    )
    loaded = _ns(
        root=project_path.parent,
        manifest=_ns(attempts=(attempt,), active_qa_policy=policy_pointer),
        shots=shots,
    )
    monkeypatch.setattr(provider_console, "load_production_project", lambda _path: loaded)
    monkeypatch.setattr(
        provider_console_continuity,
        "load_video_request_receipt",
        lambda _root, _pointer: request,
    )
    monkeypatch.setattr(
        provider_console_continuity,
        "load_local_video_fetch_receipt",
        lambda _root, _pointer: _ns(
            artifact_sha256=artifact_sha256, size_bytes=len(artifact_bytes)
        ),
    )
    monkeypatch.setattr(
        provider_console_continuity, "load_qa_policy", lambda _root, _pointer: policy
    )
    before = {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in runs.rglob("*") if path.is_file()
    }

    if unavailable == "terminal":
        attempt.status = StateCommitStatus.FAILED
    elif unavailable == "polling":
        state.phase = VideoAttemptPhase.POLLING
    elif unavailable == "evaluated":
        state.continuity_evaluation = object()
    elif unavailable == "missing_terminal":
        request.continuity_binding = _ns(source_shot_id="shot-source")
    elif unavailable == "no_binding":
        request.continuity_binding = None
    elif unavailable == "no_policy":
        loaded.manifest.active_qa_policy = None
    elif unavailable == "no_fetch":
        state.local_fetch_receipt = None
    elif unavailable == "two_fetches":
        state.fetch_receipt = pointer
    elif unavailable == "wrong_target":
        request.continuity_binding = ContinuityReferenceBinding.create(
            **binding.model_dump(exclude={"binding_hash", "target_shot_id"}),
            target_shot_id="another-shot",
        )
    assert provider_console_continuity.continuity_review_eligible(
        attempt, request, loaded.manifest.active_qa_policy
    ) is (unavailable is None)
    if unavailable:
        with pytest.raises(ValueError, match="continuity review"):
            provider_console.project_continuity_review(
                runs, "continuity/project/project.yaml", "attempt-1",
                automatic_evaluator=AUTOMATIC, required_reviewer=HUMAN,
            )
        assert before == {
            path: (path.stat().st_size, path.stat().st_mtime_ns)
            for path in runs.rglob("*") if path.is_file()
        }
        return

    result = provider_console.project_continuity_review(
        runs,
        "continuity/project/project.yaml",
        "attempt-1",
        automatic_evaluator=AUTOMATIC,
        required_reviewer=HUMAN,
    )

    after = {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in runs.rglob("*") if path.is_file()
    }
    assert before == after
    assert result["review_request"]["attempt_id"] == "attempt-1"
    assert result["review_request"]["required_reviewer"] == HUMAN.model_dump(mode="json")
    assert result["review_request"]["continuity_constraints_hash"] == constraints.content_hash
    assert result["constraints"]["motion_direction"] == "Alice exits frame right"
    assert result["media"]["sha256"] == artifact_sha256
    assert result["media"]["token"] in result["_media"]
    public = json.dumps(
        {key: value for key, value in result.items() if key != "_media"},
        ensure_ascii=False,
    )
    assert str(tmp_path) not in public
    assert "source_path" not in public


def test_continuity_review_projection_rejects_symlinked_media(
    tmp_path: Path
):
    root = tmp_path / "workspace"
    root.mkdir()
    outside = _write(tmp_path / "outside.mp4", b"outside")
    linked = root / "candidate.mp4"
    linked.symlink_to(outside)

    with pytest.raises(ValueError, match="contained"):
        provider_console_continuity.measure_contained_file(linked, root=root)


@pytest.mark.parametrize("workspace", ["../project.yaml", "/tmp/project.yaml", "demo\\project.yaml", "demo/state/manifest.json"])
def test_detail_rejects_unsafe_or_non_workspace_keys(tmp_path: Path, workspace: str):
    runs = tmp_path / "runs"
    runs.mkdir()
    with pytest.raises(ValueError, match="workspace"):
        provider_console.project_workspace_detail(runs, workspace)


def test_legacy_detail_uses_canonical_manifest_and_never_exposes_paths_or_errors(tmp_path: Path):
    runs = tmp_path / "runs"
    manifest_path = runs / "legacy" / "manifest.json"
    manifest = RunManifest(
        run_id="legacy", status="failed", project_config_path="/private/project.yaml",
        final_output="/private/final.mp4",
        shots=[ShotRecord(shot_id="shot-1", status="failed", error={"secret": "raw"})],
    )
    _write(manifest_path, manifest.model_dump_json().encode())

    result = provider_console.project_workspace_detail(runs, "legacy/manifest.json")

    assert result["kind"] == "legacy"
    assert result["run_id"] == "legacy"
    assert result["shots"] == [{"shot_id": "shot-1", "status": "failed", "active_attempt": 0}]
    assert "private" not in json.dumps(result)
    assert "raw" not in json.dumps(result)


def test_cli_writes_one_json_document(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    runs = tmp_path / "runs"
    runs.mkdir()
    assert provider_console.main(["catalog", "--runs-root", str(runs)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["workspaces"] == []


def test_cli_returns_sanitized_json_for_unknown_workspace(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    runs = tmp_path / "runs"
    runs.mkdir()

    assert provider_console.main([
        "detail", "--runs-root", str(runs), "--workspace", "missing/project.yaml",
    ]) == 4
    assert json.loads(capsys.readouterr().out) == {
        "error": {"code": "WORKSPACE_NOT_FOUND", "message": "workspace 不存在。"}
    }


def test_reference_library_separates_characters_shots_and_projects(tmp_path):
    from ai_video.provider_console_preparation import catalog_reference_library

    root = tmp_path / "referces"
    projects = [{"id": project, "name": project, "path_prefixes": [project + "/"],
                 "characters": [{"id": "hero", "name": "主角", "directory_names": ["hero"]}]}
                for project in ("first", "second")]
    _write(root.parent / "provider-console/src/reference-library-groups.json", json.dumps({"schema": "reference-library-groups/1", "projects": projects}).encode())
    for index in range(13):
        _write(root / f"first/hero/identity/{index}.png", b"image")
    _write(root / "first/hero/source-frames/S01-frame.png", b"source")
    _write(root / "second/hero/identity/other.png", b"other")
    _write(root / "first/S06/references/01-S05-actual-terminal.png", b"terminal")
    _write(root / "first/trial-S06-v2/references/new.png", b"revision")
    _write(root / "first/macro/M01-r2.png", b"opening")
    _write(root / "second/trial-H01/references/frame.png", b"other-shot")
    _write(root / "first/scene/wide.png", b"scene")
    first = catalog_reference_library(root, category="character", group="character:first:hero")
    assert first["total"] == 14
    assert first["category_counts"] == {"character": 15, "shot": 4, "other": 1}
    assert all(row["group_id"] == "character:first:hero" for row in first["items"])
    second = catalog_reference_library(root, category="character", group="character:first:hero", offset=12)
    assert len(second["items"]) == 2
    assert {row["relative_path"] for row in first["items"]}.isdisjoint(row["relative_path"] for row in second["items"])
    assert {row["usage"] for row in first["items"] + second["items"]} == {"身份底图", "来源画面"}
    assert catalog_reference_library(root, query="主角")["total"] == 15
    shot = catalog_reference_library(root, category="shot", group="shot:first:S06")
    assert shot["total"] == 2
    assert {row["group_label"] for row in shot["items"]} == {"S06"}
    assert catalog_reference_library(root, category="shot", group="shot:first:M01")["total"] == 1
    assert catalog_reference_library(root, category="shot", group="shot:second:H01")["total"] == 1
    assert catalog_reference_library(root, category="other")["items"][0]["file_name"] == "wide.png"
    assert catalog_reference_library(root, category="shot", group="character:first:hero")["total"] == 0
    for kwargs in ({"category": "invalid"}, {"group": "x" * 257}):
        with pytest.raises(ValueError):
            catalog_reference_library(root, **kwargs)


def test_reference_library_invalid_or_linked_classification_keeps_files_visible(tmp_path):
    from ai_video.provider_console_preparation import catalog_reference_library

    root = tmp_path / "referces"
    _write(root / "hero/identity/base.png", b"image")
    config = _write(root.parent / "provider-console/src/reference-library-groups.json", b'{"schema":"bad"}')
    invalid = catalog_reference_library(root, category="other")
    assert invalid["classification_unavailable"] is True
    assert invalid["total"] == 1
    config.unlink()
    config.symlink_to(_write(tmp_path / "private.json", b'{"secret":"NEVER_READ"}'))
    linked = catalog_reference_library(root)
    assert linked["classification_unavailable"] is True
    assert linked["total"] == 1
    assert "NEVER_READ" not in json.dumps(linked)


@pytest.mark.parametrize("fault", ("none", "unavailable", "same_size_change", "wrong_digest"))
def test_same_shot_revision_does_not_substitute_a_new_registry(tmp_path, monkeypatch, fault):
    runs = tmp_path / "runs"
    root = _production_workspace(runs, "locked").parent
    project = _ns(path=Path("state/projects/project.yaml"), file_sha256=hashlib.sha256(b"p").hexdigest(),
                  revision=1, content_hash=ZERO)
    registry = _ns(path=Path("assets/old.json"), file_sha256=hashlib.sha256(b"r").hexdigest(),
                   revision_id=ONE, content_hash=ONE)
    _write(root / project.path, b"p")
    _write(root / registry.path, b"r")
    shot = _ns(shot_id="shot-1", revision=1, content_hash=ZERO, character_ids=("hero",))
    request = _video_request(base_project=project, base_registry=registry)
    request.mode = _ns(value="image_to_video")
    digest = hashlib.sha256(b"old").hexdigest()
    request.image_bindings = (_ns(role="first_frame", asset_id="same", mime_type="image/png",
                                  asset_sha256=ZERO if fault == "wrong_digest" else digest, size_bytes=3),)
    state = _ns(request=object(), phase=_ns(value="request"), generation_id="g")
    attempt = _ns(attempt_id="a1", operation="video_generation", status="running", started_at=None,
                  finished_at=None, video_generation_state=state, base_project=project, base_registry=registry)
    manifest = _ns(schema_version="2.14", manifest_revision=1, attempts=(attempt,),
                   active_project=project, active_registry=_ns(revision_id=ZERO))

    def snapshot(payload, revision):
        asset = _ns(asset_id="same", mime_type="image/png", size_bytes=3,
                    sha256=hashlib.sha256(payload).hexdigest())
        return _ns(root=root, manifest=manifest, shots=(shot,),
                   project=_ns(project_id="p", title="P", revision=1, content_hash=ZERO),
                   characters=(_ns(character_id="hero", name="角色", revision=revision, reference_asset_ids=("same",)),),
                   registry=_ns(revision_id=ONE, content_hash=ONE, assets=(asset,)),
                   asset_paths={"same": _write(root / "assets" / f"{revision}.png", payload)})
    active, historical = snapshot(b"new", 2), snapshot(b"old", 1)
    if fault == "same_size_change":
        historical.asset_paths["same"].write_bytes(b"bad")
    if fault == "unavailable":
        (root / registry.path).unlink()
    monkeypatch.setattr(provider_console, "load_production_project", lambda *_: active)
    monkeypatch.setattr(provider_console, "load_production_project_candidate", lambda *_: historical)
    monkeypatch.setattr(provider_console, "load_video_request_receipt", lambda *_: request)
    detail = provider_console.project_workspace_detail(runs, "locked/project.yaml")
    row = detail["attempts"][0]
    assert detail["shots"][0]["authored_references"][0]["media"]["sha256"] != digest
    if fault == "none":
        assert row["first_frame_media"] == row["input_bindings"][0]["media"]
        assert row["first_frame_media"]["sha256"] == digest
        assert row["reference_controls"]["characters"] == [{"id": "hero", "revision": 1}]
        assert row["authored_references"][0]["source_revision"] == 1
        assert row["authored_references"][0]["media"]["sha256"] == digest
    else:
        assert row["first_frame_media"] is None
        assert not row["input_bindings"][0].get("media")
        if fault == "unavailable":
            assert row["shot_snapshot_status"] == "unavailable"
            assert not row["authored_references"]
        if fault == "same_size_change":
            assert not row["authored_references"][0]["media"]


def test_console_reopens_only_sealed_v2_and_never_exposes_approval_input(tmp_path, monkeypatch):
    from ai_video.production import reference_authoring
    from ai_video.production.preview_approval import approval_from_preview
    from test_jimeng_preview_content import _snapshot, _display, _revise
    from test_jimeng_unapproved_candidate import _files
    from test_reference_editions import _edition, _json, _select

    canvas, runtime, preview = _snapshot(tmp_path)
    image = preview["content"]["display"][0]
    pinned = _edition(canvas._load().registry, "road", 3, [("rainy", "side", "bridge")], kind="scene")
    canvas.direction["reference_editions"] = _json([pinned])
    canvas.direction["shots"][0]["reference_choices"] = [_select(pinned, purpose="setting")]
    canvas.direction["shots"][0]["preview_context"] = [dict(
        asset_id=image["asset_id"], sha256=image["source_sha256"], stage="preparation",
        purpose="design reference", position="opening")]
    canvas.revise_authoring(attempt_id="context")
    preview = canvas.reference_preview(limits=runtime.configuration.execution_limits)
    display = _display(canvas)
    approval = approval_from_preview(preview, displayed=[*display, display[0]], user_quote="TEST ONLY")
    _revise(canvas, approval)
    prepared = canvas.prepare(limits=runtime.configuration.execution_limits)
    runtime.start(prepared=prepared, attempt_id="console")
    before = _files(tmp_path)
    detail = provider_console.project_workspace_detail(tmp_path, "project/project.yaml")
    assert detail["status"] == "valid"
    attempt = detail["attempts"][0]
    info = attempt["reference_controls"]
    assert attempt["phase"] == "request"
    assert info["approval_evidence"] == "sealed_v2"
    assert info["template"] == "NOT_APPLICABLE"
    assert info["project_id"] == preview["content"]["project_id"]
    chosen, = [r for r in attempt["authored_references"] if r["source_kind"] == "edition"]
    assert chosen["edition"]["edition_hash"] == pinned.content_hash
    assert chosen["role"] == "setting" and chosen["media"] == attempt["input_bindings"][0]["media"]
    supplemental, = info["supplemental_references"]
    assert supplemental["source_kind"] == "preparation"
    assert supplemental["position"] == "opening"
    assert supplemental["media"] == attempt["input_bindings"][0]["media"]
    assert info["prompt_sha256"] == preview["content"]["prompt_sha256"]
    assert info["unit_id"] == preview["content"]["coverage"]["unit_id"]
    assert [row["asset_id"] for row in attempt["input_bindings"]] == ["bridge", "lamp", "road", "sky"]
    for i, row in enumerate(attempt["input_bindings"]):
        assert row["markers"] == preview["content"]["materials"][i]["markers"]
        assert row["native_index"] == i
        assert row["semantic_evidence"][0]["canonical_owner_id"] == "road"
        assert row["asset_sha256"] == row["media"]["sha256"]
    public = json.dumps({k: v for k, v in detail.items() if k != "_media"})
    assert approval["user_quote"] not in public
    assert "preview_artifacts" not in public and "unit_previews" not in public
    assert str(tmp_path) not in public
    for artifact in approval["preview_artifacts"]:
        assert artifact["path"] not in public

    def reject(*args, **kwargs):
        raise ValueError("private statement")
    monkeypatch.setattr(reference_authoring, "require_reference_authoring", reject)
    denied = provider_console.project_workspace_detail(tmp_path, "project/project.yaml")["attempts"][0]
    assert denied["reference_controls"].get("approval_evidence") != "sealed_v2"
    assert "private statement" not in json.dumps(denied)
    assert _files(tmp_path) == before


def test_console_uses_adapter_media_order_without_claiming_approval():
    from ai_video.provider_console_references import request_references
    from test_jimeng_reference_preview import _resolve
    from ai_video.production.video import VideoImageReferenceBinding, VideoMediaReferenceBinding

    image = VideoImageReferenceBinding(role="reference", asset_id="image", asset_sha256="a" * 64,
        mime_type="image/png", size_bytes=12, width=720, height=1280)
    audio = VideoMediaReferenceBinding(kind="audio", role="reference_audio", asset_id="audio",
        asset_sha256="b" * 64, mime_type="audio/wav", size_bytes=16, duration_millis=2000)
    video = VideoMediaReferenceBinding(kind="video", role="reference_video", asset_id="motion",
        asset_sha256="c" * 64, mime_type="video/mp4", size_bytes=100, duration_millis=2000,
        width=720, height=1280, fps=24)
    request = _resolve("{{video:2}} {{image:0}} {{audio:1}}", (image,), (video, audio))
    projected = request_references(request=request, root=None, state=_ns(), selected=None,
                                   media_for=lambda *_: pytest.fail("no registry"))
    rows = projected["input_bindings"]
    assert [(r["native_index"], r["kind"]) for r in rows] == [(0, "image"), (1, "audio"), (2, "video")]
    assert all("media" not in row for row in rows)
    assert projected["reference_controls"]["mixed_media"] is True
    assert "approval_evidence" not in projected["reference_controls"]


def test_console_shows_per_shot_pins_including_style_without_claiming_inputs(tmp_path, monkeypatch):
    from ai_video.production import reference_editions
    from test_canvas_reference_editions import _project
    from test_reference_editions import _json

    service, locked, newer = _project(tmp_path)
    service.direction["reference_editions"].extend(_json([newer]))
    service.revise_authoring(attempt_id="publish-only")
    original = reference_editions.reference_index
    reads = []

    def read_index(project):
        reads.append(project.project.content_hash)
        return original(project)

    monkeypatch.setattr(reference_editions, "reference_index", read_index)
    detail = provider_console.project_workspace_detail(tmp_path, "project/project.yaml")
    assert detail["attempts"] == [] and len(reads) == 1
    for shot, view in zip(detail["shots"], ("front", "side"), strict=True):
        pins = [item for item in shot["authored_references"] if item.get("edition")]
        assert [p["source_id"] for p in pins] == ["lin", "su", "road", "style"]
        assert pins[0]["edition"] == {"series_id": "rail", "version": 3, "form": "jacket",
                                       "view": view, "edition_hash": locked.content_hash}
        assert pins[0]["role"] == "identity" and pins[0]["asset_id"] == view
        assert pins[0]["asset_sha256"] == pins[0]["media"]["sha256"]
        assert pins[-1]["media"]["asset_id"] == "look"
        assert all(p["binding_status"] == "authored" for p in pins)
        assert newer.content_hash not in json.dumps(shot)

    def reject(project):
        raise ValueError("private path")

    monkeypatch.setattr(reference_editions, "reference_index", reject)
    denied = provider_console.project_workspace_detail(tmp_path, "project/project.yaml")
    assert all(shot["reference_choices_unavailable"] for shot in denied["shots"])
    assert not any(r.get("edition") for shot in denied["shots"] for r in shot["authored_references"])
    assert "private path" not in json.dumps(denied)
