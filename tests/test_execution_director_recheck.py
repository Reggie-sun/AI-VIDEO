"""Fresh starts must recheck previously sealed decisions before any write."""

import pytest

import production_generation_execution_factory as local_factory
import production_remote_generation_factory as remote_factory
import test_seedance_durable_fidelity as seedance_factory
from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production import performance_authoring, reference_authoring
from ai_video.production._video_project_reader import load_generation_execution_binding
from ai_video.production.project import load_production_project
from ai_video.production.video_generation import VideoGenerationService
from test_production_jimeng import durable_case
from test_production_local_video_state import _runtime


def _legacy_decision(root, patch, factory, gap):
    """Use the production pipeline with older authoring rules only during preparation."""
    original = factory.with_fixture_reference_planning

    def legacy_intent(*args, **kwargs):
        intent = original(*args, **kwargs)
        if gap == "character_directions":
            directions = intent.performance_intent.character_directions
            wrong_actor = directions[0].model_copy(update={"character_id": "another-character"})
            acting = intent.performance_intent.model_copy(update={"character_directions": (wrong_actor,)})
            return intent.model_copy(update={"performance_intent": acting})
        planning = intent.reference_planning
        if gap == "director_coverage.unit_id":
            coverage = planning.director_coverage.model_copy(update={"unit_id": "another-unit"})
            planning = planning.model_copy(update={"director_coverage": coverage})
        else:
            approval = planning.preview_approval.model_copy(update={"approval_hash": "0" * 64})
            planning = planning.model_copy(update={"preview_approval": approval})
        return intent.model_copy(update={"reference_planning": planning})

    patch.setattr(factory, "with_fixture_reference_planning", legacy_intent)
    if gap == "character_directions":
        patch.setattr(performance_authoring, "require_performance_authoring", lambda *_: None)
    patch.setattr(reference_authoring, "require_reference_authoring", lambda *a, **k: None)
    if factory is local_factory:
        _, provider, request, binding, committer = _runtime(root)
        return provider, request, binding, committer
    if factory is seedance_factory:
        provider, prepared, committer, _ = seedance_factory._project_execution(root)
    else:
        provider, _, prepared, _, _, committer = durable_case(root, patch)
    return provider, prepared.resolved_request, prepared.execution_binding, committer


@pytest.mark.parametrize("factory,gap", [
    (local_factory, "character_directions"),
    (local_factory, "preview_approval.approval_hash"),
    (remote_factory, "character_directions"),
    (remote_factory, "director_coverage.unit_id"),
    (seedance_factory, "director_coverage.unit_id"),
])
def test_presealed_binding_cannot_start_without_current_authoring(tmp_path, monkeypatch, factory, gap):
    with monkeypatch.context() as previous:
        provider, request, binding, committer = _legacy_decision(tmp_path, previous, factory, gap)
    binding.validate_request(request)
    manifest = committer._read_manifest()
    files = set((tmp_path / "state").rglob("*"))
    with pytest.raises(AiVideoError) as rejected:
        VideoGenerationService(committer=committer, provider=provider).start(
            attempt_id="legacy-decision", request=request, execution_binding=binding)
    assert rejected.value.code == ErrorCode.PRODUCTION_STATE_INVALID
    assert gap in rejected.value.technical_detail
    assert committer._read_manifest() == manifest
    assert set((tmp_path / "state").rglob("*")) == files


@pytest.mark.parametrize("gap", ["director_coverage.unit_id", "character_directions"])
def test_exact_manifest_owned_replay_keeps_legacy_authoring(tmp_path, monkeypatch, gap):
    with monkeypatch.context() as previous:
        provider, request, binding, committer = _legacy_decision(tmp_path, previous, local_factory, gap)
        VideoGenerationService(committer=committer, provider=provider).start(
            attempt_id="historical-decision", request=request, execution_binding=binding)
    project = load_production_project(tmp_path / "project.yaml")
    state = project.manifest.attempts[-1].video_generation_state
    reopened = load_generation_execution_binding(tmp_path, state.execution_binding)
    reopened.validate_current_project(project)
    assert reopened == binding
    mismatched = reopened.model_copy(update={"binding_hash": "0" * 64})
    with pytest.raises(ValueError, match="Manifest-owned request and binding"):
        mismatched.validate_current_project(project)
    assert committer._read_manifest() == project.manifest
    assert provider.submit_calls == 0
