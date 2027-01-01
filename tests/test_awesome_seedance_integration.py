from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_video.production.awesome_seedance_adapter import (
    AwesomeSeedanceAdapterError,
    attach_provider_bound_request,
    compile_awesome_seedance_package,
    resolve_with_shot_router,
)
from ai_video.production._shot_router_contracts import ProviderBoundVideoRequest, RouterAssetIdentity
from test_awesome_seedance_adapter import _write_package


def _router_reference(plan):
    return RouterAssetIdentity.model_construct(
        role="character_reference", asset_id="Image1",
        asset_sha256=plan.mapping_receipt.registry_asset_hashes["Image1"],
        source_registry_revision_id="0" * 64, mime_type="image/png",
    )


def test_adapter_does_not_write_package_state_or_create_a_second_manifest(tmp_path: Path) -> None:
    package = _write_package(tmp_path)
    sentinel = package / "manifest.json.disabled"
    sentinel.write_bytes(b"canonical-state-sentinel")
    before = sentinel.read_bytes()
    compile_awesome_seedance_package(package)
    assert sentinel.read_bytes() == before
    assert not (package / "run-manifest.json").exists()


def test_provider_binding_requires_existing_shot_identity(tmp_path: Path) -> None:
    plan = compile_awesome_seedance_package(_write_package(tmp_path))
    fake = SimpleNamespace(
        target_shot_id="missing-shot", target_shot_content_hash="0" * 64,
        provider_bound_request_hash="1" * 64, provider_name="jimeng",
        target_shot_revision=1,
        input_assets=(_router_reference(plan),),
    )
    with pytest.raises(AwesomeSeedanceAdapterError, match="absent"):
        attach_provider_bound_request(plan, ProviderBoundVideoRequest.model_construct(**vars(fake)))


def test_provider_binding_rejects_hash_drift(tmp_path: Path) -> None:
    plan = compile_awesome_seedance_package(_write_package(tmp_path))
    fake = ProviderBoundVideoRequest.model_construct(
        target_shot_id="shot-1",
        target_shot_content_hash="0" * 64,
        provider_bound_request_hash="1" * 64,
        provider_name="jimeng",
        target_shot_revision=1,
        input_assets=(_router_reference(plan),),
    )
    with pytest.raises(AwesomeSeedanceAdapterError, match="content hash"):
        attach_provider_bound_request(plan, fake)


def test_adapter_has_no_upstream_runtime_or_direct_canvas_execution() -> None:
    source = Path(__file__).resolve().parents[1] / "src/ai_video/production/awesome_seedance_adapter.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert "subprocess" not in imported
    forbidden_calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert "subprocess" not in forbidden_calls


def test_package_paths_are_relative_and_symlink_free(tmp_path: Path) -> None:
    package = _write_package(tmp_path)
    package.joinpath("outside-link").symlink_to(package / "reference.txt")
    with pytest.raises(AwesomeSeedanceAdapterError, match="symlink"):
        compile_awesome_seedance_package(package)


def test_shot_router_is_the_only_provider_request_constructor(tmp_path: Path) -> None:
    plan = compile_awesome_seedance_package(_write_package(tmp_path))

    class FakeRouter:
        def resolve_requirement(self, **kwargs):
            assert kwargs["marker"] == "canonical"
            return SimpleNamespace(
                provider_bound_request=ProviderBoundVideoRequest.model_construct(
                    target_shot_id="shot-1",
                    target_shot_content_hash=plan.shots[0].content_hash,
                    provider_bound_request_hash="1" * 64,
                    provider_name="jimeng",
                    target_shot_revision=1,
                    input_assets=(_router_reference(plan),),
                )
            )

    bound = resolve_with_shot_router(
        plan, shot_id="shot-1", shot_router=FakeRouter(), marker="canonical"
    )
    assert bound.mapping_receipt.provider_bound_request_hash == "1" * 64

    class BlockedRouter:
        def resolve_requirement(self, **kwargs):
            return SimpleNamespace(provider_bound_request=None)

    with pytest.raises(AwesomeSeedanceAdapterError, match="did not return"):
        resolve_with_shot_router(plan, shot_id="shot-1", shot_router=BlockedRouter())


def test_multiple_provider_bindings_preserve_typed_canonical_models(tmp_path: Path) -> None:
    shots = [
        {
            "shot_id": "shot-1", "scene_id": "scene-1", "storyboard_beat_id": "beat-1",
            "start_seconds": 0, "end_seconds": 5, "action": "walk", "camera": "wide",
            "audio": "silent", "entry_state": "outside", "exit_state": "door",
            "references": ["Image1"], "prompt": "[Image1] walk",
        },
        {
            "shot_id": "shot-2", "scene_id": "scene-1", "storyboard_beat_id": "beat-2",
            "start_seconds": 5, "end_seconds": 10, "action": "open door", "camera": "medium",
            "audio": "silent", "entry_state": "door", "exit_state": "inside",
            "references": ["Image1"], "prompt": "[Image1] open door",
        },
    ]
    plan = compile_awesome_seedance_package(_write_package(tmp_path, brief={"concept": "x", "subject": "p", "objective": "x", "audience": "v", "duration_seconds": 10, "ratio": "16:9", "look": "plain"}, shot_plan=shots))
    for shot in plan.shots:
        request = ProviderBoundVideoRequest.model_construct(
            target_shot_id=shot.shot_id, target_shot_revision=1,
            target_shot_content_hash=shot.content_hash,
            provider_bound_request_hash=("a" if shot.shot_id == "shot-1" else "b") * 64,
            provider_name="jimeng",
            input_assets=(_router_reference(plan),),
        )
        plan = attach_provider_bound_request(plan, request)
    assert tuple(plan.provider_bound_video_requests) == ("shot-1", "shot-2")
    assert all(hasattr(shot, "shot_id") for shot in plan.shots)
    assert set(plan.mapping_receipt.provider_bound_request_hashes) == {"shot-1", "shot-2"}
