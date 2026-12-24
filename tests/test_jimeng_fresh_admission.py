"""New Jimeng work needs the author's final text; already admitted history keeps working."""

import re
from contextlib import contextmanager

import pytest

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production import jimeng, jimeng_authored_prompt
from ai_video.production._remote_video_native_prompt import is_automatic_prose
from ai_video.production._sequence_source import compile_with_sequence_expression
from ai_video.production._video_project_reader import (
    load_generation_execution_binding, load_video_request_receipt,
)
from ai_video.production.generation_execution import GenerationDecisionExecutionBinding
from ai_video.production.jimeng import JimengVideoProvider
from ai_video.production.project import load_production_project
from ai_video.production.video import VideoTaskState
from ai_video.production.video_generation import VideoGenerationService
from test_production_jimeng import durable_case


FINAL_TEXT_PATH = "generation_recipe.expressions.native_text_mapping"


@contextmanager
def _before_final_text_rule(monkeypatch):
    """Create history through its real owners, as they behaved before 2026-12-24."""
    with monkeypatch.context() as past:
        past.setattr(JimengVideoProvider, "compile_new_request", JimengVideoProvider.compile_request)
        past.setattr(jimeng_authored_prompt, "lacks_authored_text", lambda *_: False)
        past.setattr(jimeng, "is_automatic_prose", lambda _: False)
        yield


def _files(root):
    return {path.relative_to(root): path.read_bytes()
            for path in root.rglob("*") if path.is_file() and path.suffix != ".lock"}


def _assert_needs_final_text(error):
    assert error.code is ErrorCode.VIDEO_REQUEST_INVALID
    assert error.retryable is False
    assert "final text" in error.user_message and FINAL_TEXT_PATH in error.user_message


def test_project_preparation_without_final_text_seals_no_binding(tmp_path, monkeypatch):
    # The factory asserts a binding exists and reports the whole typed result when it does not.
    with pytest.raises(AssertionError, match=re.escape(f"unsupported_field_paths=('{FINAL_TEXT_PATH}',)")):
        durable_case(tmp_path, monkeypatch, authored=False)


def test_project_preparation_seals_the_authored_text(tmp_path, monkeypatch):
    provider, browser, prepared, *_ = durable_case(tmp_path, monkeypatch)
    project = load_production_project(tmp_path / "project.yaml")
    # The adapter only appends the marker of a material the text does not mention.
    assert prepared.resolved_request.prompt_text == project.shots[0].intent + "\n参考素材1 {{image:0}}"
    assert provider.preview(prepared.resolved_request) and browser.uploads == []


def test_sealing_or_starting_the_listing_is_refused_before_any_write(tmp_path, monkeypatch):
    with _before_final_text_rule(monkeypatch):
        provider, browser, prepared, paid, _, committer = durable_case(tmp_path, monkeypatch, authored=False)
    binding, request = prepared.execution_binding, prepared.resolved_request
    assert is_automatic_prose(request.prompt_text)
    before = _files(tmp_path)
    with pytest.raises(AiVideoError) as sealing:
        GenerationDecisionExecutionBinding.create(**{name: getattr(binding, name) for name in (
            "projection", "context", "policy", "lifecycle", "inputs", "decision", "compiled_request")})
    with pytest.raises(AiVideoError) as starting:
        VideoGenerationService(committer=committer, provider=provider).start(
            attempt_id=paid.attempt_id, request=request, execution_binding=binding)
    _assert_needs_final_text(sealing.value)
    # The state committer keeps its own code and carries the reason as detail.
    assert starting.value.code is ErrorCode.PRODUCTION_STATE_INVALID
    assert starting.value.retryable is False and FINAL_TEXT_PATH in starting.value.technical_detail
    assert _files(tmp_path) == before
    assert browser.uploads == [] and browser.calls == 0


def test_admitted_listing_replays_byte_for_byte_but_cannot_be_submitted(tmp_path, monkeypatch):
    with _before_final_text_rule(monkeypatch):
        provider, browser, prepared, paid, _, committer = durable_case(tmp_path, monkeypatch, authored=False)
        service = VideoGenerationService(committer=committer, provider=provider)
        service.start(attempt_id=paid.attempt_id, request=prepared.resolved_request,
                      execution_binding=prepared.execution_binding)
    project = load_production_project(tmp_path / "project.yaml")
    state = project.manifest.attempts[-1].video_generation_state
    reopened = load_generation_execution_binding(tmp_path, state.execution_binding)
    reopened.validate_current_project(project)
    assert reopened == prepared.execution_binding
    assert load_video_request_receipt(tmp_path, state.request) == prepared.resolved_request
    sealed = prepared.resolved_request.activation_scope.request
    replayed = compile_with_sequence_expression(provider, prepared.decision.routing.provider_bound_request,
        reopened.projection.requirement, expected_request=sealed)
    assert replayed.outcome == "compiled" and replayed.request == sealed

    before = _files(tmp_path)
    with pytest.raises(AiVideoError) as submitting:
        service.submit_once(attempt_id=paid.attempt_id, paid_preview=paid,
                            reservation_id="jimeng-reservation-1")
    _assert_needs_final_text(submitting.value)
    assert _files(tmp_path) == before
    assert browser.uploads == [] and browser.calls == 0


@pytest.mark.parametrize("response_lost", [False, True])
def test_paid_listing_is_still_recovered_queried_fetched_and_settled(tmp_path, monkeypatch, response_lost):
    with _before_final_text_rule(monkeypatch):
        provider, browser, prepared, paid, _, committer = durable_case(tmp_path, monkeypatch, authored=False)
        service = VideoGenerationService(committer=committer, provider=provider)
        service.start(attempt_id=paid.attempt_id, request=prepared.resolved_request,
                      execution_binding=prepared.execution_binding)
        browser.fail_after_admit = response_lost
        if response_lost:
            with pytest.raises(AiVideoError) as unknown:
                service.submit_once(attempt_id=paid.attempt_id, paid_preview=paid,
                                    reservation_id="jimeng-reservation-1")
            assert unknown.value.code is ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN
        else:
            service.submit_once(attempt_id=paid.attempt_id, paid_preview=paid,
                                reservation_id="jimeng-reservation-1")
    assert is_automatic_prose(prepared.resolved_request.prompt_text)
    monkeypatch.setattr(provider, "preview", lambda _: pytest.fail("a paid task is never previewed again"))
    if response_lost:
        service.recover_jimeng_unknown_once(attempt_id=paid.attempt_id)
    browser.status = 1000
    assert service.refresh_once(attempt_id=paid.attempt_id).state is VideoTaskState.SUCCEEDED
    service.fetch_once(attempt_id=paid.attempt_id)
    assert any(path.read_bytes() == browser.video_bytes
               for path in (tmp_path / "state").rglob("*") if path.is_file())
    committer.settle_paid_provider_reservation(attempt_id=paid.attempt_id, actual_cost_microunits=17_000_000)
    settled = load_production_project(tmp_path / "project.yaml").manifest.attempts[-1]
    assert settled.paid_provider_state.phase.value == "settled"
    assert browser.calls == 1


def _authored_causal_bound(bound, requirement):
    from ai_video.production.generation_recipe import GenerationRecipe, RequirementExpression, SeedPolicy
    from ai_video.production.hashing import canonical_sha256
    from test_generation_input_control import _sealed_acceptance
    from test_jimeng_authored_prompt import _leaf_paths

    authored = requirement.generation_intent.model_dump(mode="json")
    paths = tuple(_leaf_paths(authored))
    rule = RequirementExpression(
        requirement_id="authored-expression",
        level="acceptance",
        stage="raw_generation",
        dimension="input_expression",
        observable="o",
        tolerance="t",
        measurement="m",
        proof="technical",
        production_owner="qa_acceptance",
        intent_paths=paths,
        native_text=(requirement.target_shot.intent,),
        native_text_mapping={
            "intent_sha256": canonical_sha256(authored),
            "bindings": [{"intent_path": path, "fragment_indices": [0]} for path in paths],
        },
    )
    acceptance = _sealed_acceptance((rule,))
    recipe = GenerationRecipe(
        seed=SeedPolicy(kind="uncontrolled"),
        profile_sha256=bound.provider_profile.profile_sha256,
        compiler_hash=bound.compiler_contract.compiler_hash,
        requirement_hash=requirement.requirement_hash,
        rubric_hash=acceptance.profile_content_hash,
        acceptance_policy=acceptance,
        expressions=(rule,),
    )
    return type(bound).create(
        **{name: getattr(bound, name) for name in type(bound).model_fields
           if name not in {"provider_bound_request_hash", "generation_recipe"}},
        generation_recipe=recipe,
    )


def _jimeng_causal_project(tmp_path, monkeypatch, *, text):
    from datetime import timedelta
    from pathlib import Path

    import production_project_factory as factory
    import test_production_video as pv
    import test_typed_causal_native_expression as tc
    from ai_video.production.jimeng_contracts import JimengProfile
    from ai_video.production.models import ActorIdentity, Shot
    from ai_video.production.paid_provider import (
        PaidProviderAuthorizationDecision, PaidProviderCallPreview, SecretReference,
    )
    from ai_video.production.state_commit import ProductionStateCommitter
    from ai_video.production.video import VideoProviderCapabilities
    from test_production_jimeng import FakeBrowser, FakeCommitter, NOW, setup

    base = setup()[0]._profile
    profile = JimengProfile.model_validate({
        **base.model_dump(),
        "input_mode": "first_frame",
        "aspect_ratio": "9:16",
        "duration_seconds": 6,
        "benefit_amount": 6,
    })
    provider = JimengVideoProvider(
        profile=profile,
        transport=FakeBrowser(),
        reference_resolver=lambda binding: load_production_project(
            tmp_path / "project.yaml"
        ).asset_paths[binding.asset_id].read_bytes(),
        committer=FakeCommitter(),
        now=lambda: NOW,
    )
    qualified = VideoProviderCapabilities.create(
        provider_name="jimeng",
        variants=tuple(
            v.model_copy(update={"production_qualification": "QUALIFIED"})
            for v in provider.capabilities().variants
        ),
    )
    provider.capabilities = lambda: qualified

    holder = {}
    original_paid, original_authorize = pv._paid_preview, pv._paid_authorization

    def paid_preview(resolved, *, attempt_id, video_preview):
        if resolved.provider_name != "jimeng" or "real" not in holder:
            return original_paid(resolved, attempt_id=attempt_id, video_preview=video_preview)
        real = holder["real"]
        upper = real._profile.credit_upper_bound * 1_000_000
        return PaidProviderCallPreview.create(
            attempt_id=attempt_id,
            operation="video_generation",
            provider_kind="jimeng",
            model_id=resolved.model_id,
            request_fingerprint=resolved.resolved_generation_hash,
            billing_mode="remote_metered",
            currency="CRD",
            estimated_cost_upper_bound_microunits=upper,
            destination="https://jimeng.jianying.com",
            method="POST",
            egress_items=real.egress_items(resolved),
            retention_mode="provider_standard",
            provider_policy_snapshot_id="jimeng-test",
            secret_reference=SecretReference(kind="secret_store", reference_id="JIMENG_BROWSER_SESSION"),
        )

    def authorize(preview, **kwargs):
        if preview.provider_kind != "jimeng":
            return original_authorize(preview, **kwargs)
        upper = preview.estimated_cost_upper_bound_microunits
        return PaidProviderAuthorizationDecision.create(
            attempt_id=preview.attempt_id,
            preview_fingerprint=preview.preview_fingerprint,
            explicit_opt_in=True,
            actor=ActorIdentity(actor_id="test-owner", actor_kind="human"),
            opt_in_policy_receipt_id="opt-in-jimeng",
            budget_policy_id="budget-jimeng",
            budget_currency="CRD",
            project_budget_ceiling_microunits=upper,
            per_call_ceiling_microunits=upper,
            egress_authorized=True,
            egress_policy_receipt_id="egress-jimeng",
            live_test_authorized=True,
            live_authorization_receipt_id="live-jimeng",
            issued_at=NOW,
            expires_at=NOW + timedelta(minutes=10),
            max_submit_count=1,
        )

    def adapt_source(scripted, root):
        holder["real"] = provider
        provider._committer = ProductionStateCommitter(root)
        scripted.preview = provider.preview
        scripted.submit = provider.submit
        scripted.get_status = provider.get_status
        scripted.fetch = provider.fetch
        provider._transport.status = 1000
        provider._transport.video_bytes = Path(
            "tests/fixtures/ecommerce_job/vertical-6s-audio.mp4"
        ).read_bytes()

    seal = factory.seal_artifact
    monkeypatch.setattr(
        factory,
        "seal_artifact",
        lambda value: seal(value.model_copy(update={"intent": text}) if isinstance(value, Shot) else value),
    )
    monkeypatch.setattr(pv, "_paid_preview", paid_preview)
    monkeypatch.setattr(pv, "_paid_authorization", authorize)
    with _before_final_text_rule(monkeypatch):
        return tc.metaso_canonical_fixture(
            tmp_path,
            monkeypatch,
            provider=provider,
            compiler_id=profile.compiler_id,
            fps=None,
            frame_size=(1024, 576),
            adapt_source=adapt_source,
        )


@pytest.mark.parametrize("case", ["missing_mapping", "omitted_hand_contact", "complete"])
def test_jimeng_causal_hard_cut_project_enforces_final_text_and_facts(tmp_path, monkeypatch, case):
    import test_planning_sequence_continuity as seq

    omitted = "hand_contact" if case == "omitted_hand_contact" else None
    facts = [change.target_open for change in seq.causal_changes() if change.dimension.value != omitted]
    text = (
        "Introduce the hero in the room. The hero walks to the marked endpoint. "
        "Opening: " + "; ".join(facts) + "."
    )
    provider, fixture = _jimeng_causal_project(tmp_path, monkeypatch, text=text)
    requirement = fixture["requirement"]
    bound = (
        fixture["provider_bound"]
        if case == "missing_mapping"
        else _authored_causal_bound(fixture["provider_bound"], requirement)
    )
    result = compile_with_sequence_expression(
        provider,
        bound,
        requirement,
        loaded=fixture["loaded"],
        routing=fixture["routing"],
    )
    if case == "missing_mapping":
        assert result.outcome == "unsupported"
        assert result.reason.value == "PROMPT_EXPRESSION_UNSUPPORTED"
        assert result.unsupported_field_paths == (FINAL_TEXT_PATH,)
    elif case == "omitted_hand_contact":
        assert result.outcome == "unsupported"
        assert result.reason.value == "PROMPT_EXPRESSION_UNSUPPORTED"
        assert result.unsupported_field_paths == (
            "continuity_transition_policy.causal_state_changes.hand_contact.target_open",
        )
    else:
        assert result.outcome == "compiled", result
        assert result.request.prompt_text == text
        resolved = provider.resolve(result.request)
        assert provider.preview(resolved).resolved_generation_hash == resolved.resolved_generation_hash
        replay = compile_with_sequence_expression(
            provider,
            bound,
            requirement,
            loaded=fixture["loaded"],
            routing=fixture["routing"],
            expected_request=result.request,
        )
        assert replay.outcome == "compiled" and replay.request == result.request
