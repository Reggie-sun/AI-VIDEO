"""The read-only console must distinguish sealed acting evidence from missing history."""
import json
from types import SimpleNamespace

import pytest

from ai_video import provider_console_references as references
from ai_video.provider_console import project_workspace_detail
from test_canvas_source_expression import subject_service


@pytest.mark.parametrize("provider_family", ["seedance", "h3-max"])
def test_console_reopens_actor_directions_and_camera_purpose_without_prompt(tmp_path, provider_family):
    service, limits = subject_service(tmp_path, provider_family=provider_family,
                                      generation_output_duration_seconds=5)
    plan = service.direction["shots"][0]["generation"]["generation_intent"]["reference_planning"]
    plan["events"] = [dict(event_id="reveal", kind="composition", visual_state="Robot",
                           purpose="lifts its hands", phase="interior")]
    service.revise_authoring(attempt_id="camera-purpose")
    # This offline fixture forbids credentials and transport. Persist just the request.
    service.start(limits=limits)
    manifest = tmp_path / "project/state/manifest.json"
    before = manifest.read_bytes()
    attempt, = project_workspace_detail(tmp_path, "project/project.yaml")["attempts"]
    assert manifest.read_bytes() == before
    assert attempt["phase"] == "request"
    info = attempt["reference_controls"]
    assert "scope" not in info and "approval_evidence" not in info
    assert all("native_index" not in item for item in attempt["input_bindings"])
    event, = info["events"]
    assert (event["kind"], event["purpose"]) == ("composition", "lifts its hands")
    report = info["performance_control"]
    assert report["authoring_status"] == "AUTHORED"
    assert report["input_expression"] == "LEXICALLY_EXPRESSED"
    assert report["acceptance_mapping"] == "DECLARED"
    assert report["actual_quality"] == "NOT_EVALUATED"
    assert report["issues"] == report["missing_final_text_paths"] == []
    actor, = report["characters"]
    assert actor["direction"]["character_id"] == "robot"
    assert actor["direction"]["beats"][0]["emotion"] == "quiet attention"
    assert actor["acceptance_requirement_ids"] == ["performance"]
    public = json.dumps(info, ensure_ascii=False)
    assert attempt["prompt_text"] not in public
    assert all(key not in public for key in (
        "final_native_prompt", "native_text_required", "prompt_text", "acceptance_policy",
        "provider_profile", "preview_approval", "user_quote",
    ))


def test_console_jimeng_missing_or_different_binding_never_uses_another_recipe(tmp_path, monkeypatch):
    from test_jimeng_preview_content import _approve, _revise, _snapshot

    canvas, runtime, preview = _snapshot(tmp_path)
    _revise(canvas, _approve(canvas, preview))
    prepared = canvas.prepare(limits=runtime.configuration.execution_limits)
    request = prepared.resolved_request

    def controls(state):
        return references.request_references(request=request, state=state, root=tmp_path,
            selected=None, media_for=None)["reference_controls"]

    pointer = SimpleNamespace(execution_binding=object())
    monkeypatch.setattr(references, "load_generation_execution_binding",
                        lambda *_: prepared.execution_binding)
    verified = controls(pointer)
    assert verified["scope"] == "jimeng_multimodal"
    assert verified["performance_control"]["authoring_status"] == "NO_CAST"
    assert request.prompt_text not in json.dumps(verified, ensure_ascii=False)
    other = request.model_copy(update={"prompt_text": "different request"})
    monkeypatch.setattr(references, "load_generation_execution_binding",
                        lambda *_: SimpleNamespace(compiled_request=other))
    for state in (SimpleNamespace(), pointer):
        unknown = controls(state)
        assert unknown["scope"] == "jimeng_multimodal"
        assert unknown["performance_control"] == "NOT_EVALUATED"
        assert not {"unit_id", "events", "approval_evidence"} & unknown.keys()


@pytest.mark.parametrize("missing_recipe", [True, False])
def test_console_distinguishes_unavailable_recipe_from_uncovered_acting(tmp_path, monkeypatch, missing_recipe):
    service, limits = subject_service(tmp_path)
    prepared = service.prepare(limits=limits)
    binding = prepared.execution_binding
    selected = binding.decision.routing.provider_bound_request.generation_recipe
    duration = next(rule for rule in selected.expressions if rule.requirement_id == "duration")
    recipe = None if missing_recipe else SimpleNamespace(expressions=(duration,))
    bound = SimpleNamespace(generation_recipe=recipe)
    decision = SimpleNamespace(routing=SimpleNamespace(provider_bound_request=bound))
    historical = SimpleNamespace(compiled_request=prepared.resolved_request,
        projection=binding.projection, decision=decision)
    monkeypatch.setattr(references, "load_generation_execution_binding", lambda *_: historical)
    result = references.request_references(request=prepared.resolved_request,
        state=SimpleNamespace(execution_binding=object()), root=tmp_path, selected=None, media_for=None)
    report = result["reference_controls"]["performance_control"]
    assert report["characters"][0]["acceptance_requirement_ids"] == []
    if missing_recipe:
        assert report["acceptance_mapping"] == "NOT_EVALUATED"
        assert report["issues"] == []
    else:
        assert report["acceptance_mapping"] == "MISSING"
        assert any(issue.endswith(".robot.acceptance") for issue in report["issues"])
