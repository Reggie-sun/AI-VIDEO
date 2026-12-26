"""Offline unit and canonical E2E tests for JimengCliTransport."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.jimeng import JimengVideoProvider
from ai_video.production.jimeng_cli import (
    JimengCliTransport, cli_video_params, sanitize_cli_node_show, translate_prompt_to_cli,
)
from ai_video.production.jimeng_contracts import (
    JIMENG_CLI_SECRET_ID, JimengMaterial, JimengProfile, JimengSubmitNotDispatched,
)
from ai_video.production.models import ActorIdentity
from ai_video.production.paid_provider import (
    PaidProviderAuthorizationDecision, PaidProviderCallPreview,
    PaidProviderSubmitOutcome, SecretReference,
)
from ai_video.production.project import load_production_project
from ai_video.production.state_commit import ProductionStateCommitter
from ai_video.production.video import (
    VideoGenerationMode, VideoImageReferenceBinding, VideoProviderCapabilities,
    VideoTaskState,
)
from ai_video.production.video_generation import VideoGenerationService
from production_remote_generation_factory import prepare_remote_generation
from test_production_minimax_h3 import _request


NOW = datetime(2026, 12, 24, 16, 0, tzinfo=UTC)
USER_ID = "user-secret-12345"
ACCOUNT_HASH = hashlib.sha256(USER_ID.encode("utf-8")).hexdigest()
PROJECT_ID = "3980b3ae-8fe6-4926-a6d8-53330e300896"
NODE_ID = "node_clitest01"
UPLOAD_RES_ID = "11111111-2222-3333-4444-555555555555"
OUT_RES_ID = "a6f82f10-bbe0-4a61-b54e-5e8e1acb6edf"
VIDEO_BYTES = b"\x00\x00\x00\x18ftypmp42" + b"cli-test-video-bytes"
VIDEO_SHA = hashlib.sha256(VIDEO_BYTES).hexdigest()


def _profile(*, model_id="seedance_2.6_flash", input_mode="multimodal",
             resolution="480p", credit_upper_bound=50, duration_seconds=5):
    return JimengProfile(
        model_id=model_id,
        input_mode=input_mode,
        account_sha256=ACCOUNT_HASH,
        project_id=PROJECT_ID,
        node_id=NODE_ID,
        duration_seconds=duration_seconds,
        resolution=resolution,
        aspect_ratio="16:9",
        benefit_amount=duration_seconds,
        benefit_type="selected_output",
        credit_upper_bound=credit_upper_bound,
    )


def _material(index=0, kind="image", storage_id=UPLOAD_RES_ID, image_role=None):
    return JimengMaterial(
        index=index, kind=kind, asset_id=f"{kind}-{index}",
        asset_sha256="a" * 64, size_bytes=12,
        duration_millis=None if kind == "image" else 3000,
        storage_id=storage_id, image_role=image_role,
    )


def _envelope(data: dict, *, ok: bool = True) -> tuple[int, str, str]:
    return (0 if ok else 1), json.dumps({"ok": ok, "data": data}, ensure_ascii=False), ""


def _node_show_data(*, resource_id: str | None = OUT_RES_ID):
    node = {
        "projectId": PROJECT_ID,
        "nodeId": NODE_ID,
        "type": "video",
        "status": "succeeded" if resource_id else "idle",
        "currentResourceId": resource_id,
        "resources": [{"resourceId": resource_id, "type": "video", "status": "succeeded"}] if resource_id else [],
    }
    return {
        "projectId": PROJECT_ID,
        "requestId": "req-leak-me",
        "consumptionSubject": {"userId": USER_ID, "displayName": "Alice"},
        "nodes": [{"result": "FOUND", "node": node}],
    }


def _fake_cli_runner(*, user_id=USER_ID, create_ok=True, quote_credits=20,
                     confirm_required=True, run_mode="ok", op_state="succeeded",
                     node_resource_id=OUT_RES_ID, download_bytes=VIDEO_BYTES,
                     reported_sha=None):
    calls: list[tuple[str, ...]] = []

    def runner(argv: tuple[str, ...], timeout: float) -> tuple[int, str, str]:
        del timeout
        calls.append(argv)
        cmd = argv[1:4]
        if cmd[:2] == ("auth", "account"):
            return _envelope({"userId": user_id, "displayName": "ShouldNotLeak"})
        if cmd[:2] == ("resource", "upload"):
            return _envelope({"resourceId": UPLOAD_RES_ID, "mediaType": "image"})
        if cmd[:3] == ("node", "create", "video"):
            return _envelope({"nodeId": NODE_ID} if create_ok else {"error": "bad"}, ok=create_ok)
        if cmd[:2] == ("node", "quote"):
            return _envelope({
                "totalMaxCredits": quote_credits,
                "confirmationRequired": confirm_required,
                "draftVersion": 1,
            })
        if cmd[:2] == ("node", "confirm"):
            return _envelope({
                "creditConfirmationToken": "secret-credit-token-xyz",
                "creditCeiling": int(argv[argv.index("--credit-ceiling") + 1]),
            })
        if cmd[:2] == ("node", "run"):
            if run_mode == "timeout":
                raise subprocess.TimeoutExpired(cmd=list(argv), timeout=1)
            if run_mode == "error":
                return _envelope({"error": "upstream"}, ok=False)
            if confirm_required:
                assert "secret-credit-token-xyz" in argv
            submit_id = argv[argv.index("--submit-id") + 1]
            return _envelope({"items": [{
                "nodeId": NODE_ID, "submitId": submit_id, "state": "pending",
                "resources": [{"resourceId": node_resource_id}] if node_resource_id else [],
            }]})
        if cmd[:2] == ("operation", "status"):
            submit_id = argv[3]
            resources = (
                [{"resourceId": node_resource_id, "sourceProjectId": PROJECT_ID, "state": op_state}]
                if op_state in {"succeeded", "running", "pending", "failed"} and node_resource_id
                else []
            )
            return _envelope({
                "operationRef": submit_id,
                "state": op_state,
                "resources": resources,
                "submissionOutcome": "accepted",
                "submission": {"state": "completed", "resubmittable": False},
            })
        if cmd[:2] == ("node", "show"):
            return _envelope(_node_show_data(resource_id=node_resource_id))
        if cmd[:2] == ("resource", "download"):
            out_path = argv[argv.index("--output") + 1]
            with open(out_path, "wb") as handle:
                handle.write(download_bytes)
            sha = reported_sha if reported_sha is not None else hashlib.sha256(download_bytes).hexdigest()
            return _envelope({"resourceId": argv[3], "size": len(download_bytes), "sha256": sha})
        if cmd[:3] == ("node", "promote", "video-sample"):
            return _envelope({
                "sourceNodeId": NODE_ID, "sourceResourceId": OUT_RES_ID,
                "submitId": "22222222-3333-4444-5555-666666666666",
                "nodeId": "node_promoted01", "resourceIds": [],
                "state": "pending", "errorCode": 0, "totalMaxCredits": 40,
            })
        raise AssertionError(f"unexpected CLI call: {argv}")

    return runner, calls


def test_translate_prompt_to_cli_modes_and_validation():
    m_img = _material(0, "image", UPLOAD_RES_ID)
    m_vid = _material(1, "video", "bbbbbbbb-2222-3333-4444-555555555555")
    text, refs = translate_prompt_to_cli("Move {{image:0}} with {{video:1}}.", (m_img, m_vid), input_mode="multimodal")
    assert text == f"Move {{{{res:{UPLOAD_RES_ID}}}}} with {{{{res:{m_vid.storage_id}}}}}."
    assert refs == [f"res:{UPLOAD_RES_ID}", f"res:{m_vid.storage_id}"]

    assert translate_prompt_to_cli("Plain prompt.", (), input_mode="text_to_video") == ("Plain prompt.", [])

    first = _material(0, "image", UPLOAD_RES_ID, image_role="first_frame")
    last = _material(1, "image", m_vid.storage_id, image_role="last_frame")
    assert translate_prompt_to_cli("Open to close.", (first, last), input_mode="first_last_frame") == (
        "Open to close.", [f"res:{UPLOAD_RES_ID}", f"res:{m_vid.storage_id}"],
    )

    with pytest.raises(AiVideoError) as bad_kind:
        translate_prompt_to_cli("Bad {{audio:0}}.", (m_img,), input_mode="multimodal")
    assert bad_kind.value.code is ErrorCode.VIDEO_REQUEST_INVALID

    with pytest.raises(AiVideoError) as bad_marker:
        translate_prompt_to_cli("Bad {{unknown}}.", (m_img,), input_mode="multimodal")
    assert bad_marker.value.code is ErrorCode.VIDEO_REQUEST_INVALID


def test_sanitize_cli_node_show_strips_pii_tokens_and_urls():
    dirty = {
        "projectId": PROJECT_ID,
        "userId": USER_ID,
        "displayName": "Bob",
        "requestId": "req-1",
        "creditConfirmationToken": "tok-1",
        "consumptionSubject": {"kind": "user"},
        "nodes": [{
            "result": "FOUND",
            "node": {
                "projectId": PROJECT_ID,
                "nodeId": NODE_ID,
                "downloadUrl": "https://signed.example/a.mp4?sig=1",
                "preview": "https://signed.example/p.png",
                "title": "Shot 1",
            },
        }],
    }
    cleaned = sanitize_cli_node_show(dirty)
    blob = json.dumps(cleaned)
    for forbidden in (USER_ID, "Bob", "req-1", "tok-1", "consumptionSubject", "downloadUrl", "https://"):
        assert forbidden not in blob
    assert cleaned["nodes"][0]["node"]["title"] == "Shot 1"


def test_cli_transport_pre_admit_guards_and_zero_retry_on_timeout():
    profile = _profile(credit_upper_bound=50)

    # 1. Account mismatch fails closed before upload or create.
    runner, calls = _fake_cli_runner(user_id="wrong-user")
    t = JimengCliTransport(runner=runner)
    with pytest.raises(AiVideoError):
        t.verify_account(profile=profile)
    with pytest.raises(JimengSubmitNotDispatched):
        t.submit_cli(profile=profile, cli_params=cli_video_params(profile=profile, prompt="p", materials=()),
                     materials=(), admit=lambda _: pytest.fail("must not admit"))
    assert not any(c[1:3] == ("node", "create") for c in calls)

    # 2. Quote above ceiling stops with JimengSubmitNotDispatched (no confirm, no run).
    runner, calls = _fake_cli_runner(quote_credits=51)
    t = JimengCliTransport(runner=runner)
    with pytest.raises(JimengSubmitNotDispatched):
        t.submit_cli(profile=profile, cli_params=cli_video_params(profile=profile, prompt="p", materials=()),
                     materials=(), admit=lambda _: pytest.fail("must not admit"))
    assert not any(c[1:3] in {("node", "confirm"), ("node", "run")} for c in calls)

    # 3. Create failure stops with JimengSubmitNotDispatched.
    runner, calls = _fake_cli_runner(create_ok=False)
    t = JimengCliTransport(runner=runner)
    with pytest.raises(JimengSubmitNotDispatched):
        t.submit_cli(profile=profile, cli_params=cli_video_params(profile=profile, prompt="p", materials=()),
                     materials=(), admit=lambda _: pytest.fail("must not admit"))
    assert not any(c[1:3] == ("node", "run") for c in calls)

    # 4. Post-admit run timeout raises UNKNOWN with exactly one node run (zero retry).
    runner, calls = _fake_cli_runner(run_mode="timeout", confirm_required=True)
    t = JimengCliTransport(runner=runner)
    admitted: list[str] = []
    with pytest.raises(AiVideoError) as exc:
        t.submit_cli(profile=profile, cli_params=cli_video_params(profile=profile, prompt="p", materials=()),
                     materials=(), admit=admitted.append)
    assert exc.value.code is ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN
    assert "secret-credit-token-xyz" not in exc.value.user_message
    assert len(admitted) == 1
    assert sum(1 for c in calls if c[1:3] == ("node", "run")) == 1


def test_cli_transport_download_checksum_and_promote_sample():
    profile = _profile(model_id="seedance_2.5_draft", resolution="480p")
    runner, _ = _fake_cli_runner(reported_sha="0" * 64)
    t = JimengCliTransport(runner=runner)
    with pytest.raises(AiVideoError) as bad_sha:
        t.download_resource(profile=profile, resource_id=OUT_RES_ID, sink=BytesIO())
    assert bad_sha.value.code is ErrorCode.VIDEO_ARTIFACT_INVALID

    runner, _ = _fake_cli_runner()
    t = JimengCliTransport(runner=runner)
    promoted = t.promote_sample(profile=profile, resolution="1080p", credit_ceiling=60, title="Final")
    assert promoted["nodeId"] == "node_promoted01"
    with pytest.raises(AiVideoError) as unsupported:
        t.promote_sample(profile=profile, resolution="720p", credit_ceiling=60)
    assert unsupported.value.code is ErrorCode.VIDEO_REQUEST_INVALID

    flash_profile = _profile(model_id="seedance_2.6_flash", resolution="480p")
    with pytest.raises(AiVideoError):
        t.promote_sample(profile=flash_profile, resolution="1080p", credit_ceiling=60)

    bad_runner, bad_calls = _fake_cli_runner(user_id="wrong-user")
    bad_t = JimengCliTransport(runner=bad_runner)
    with pytest.raises(AiVideoError):
        bad_t.promote_sample(profile=profile, resolution="1080p", credit_ceiling=60)
    assert not any(c[1:3] == ("node", "promote") for c in bad_calls)


def test_submit_cli_item_error_and_driver_factory_and_transport_mismatch(tmp_path, monkeypatch):
    from scripts.jimeng_feedback_driver import create_cli_transport

    profile = _profile(credit_upper_bound=50)
    calls: list[tuple[str, ...]] = []
    base_runner, _ = _fake_cli_runner(confirm_required=False)

    def error_runner(argv: tuple[str, ...], timeout: float) -> tuple[int, str, str]:
        calls.append(argv)
        if argv[1:3] == ("node", "run"):
            submit_id = argv[argv.index("--submit-id") + 1]
            return _envelope({"items": [{
                "nodeId": NODE_ID, "submitId": submit_id, "state": "pending",
                "error": {"code": 500, "message": "server ambiguity"},
            }]})
        return base_runner(argv, timeout)

    t = JimengCliTransport(runner=error_runner)
    admitted: list[str] = []
    with pytest.raises(AiVideoError) as exc:
        t.submit_cli(
            profile=profile, cli_params=cli_video_params(profile=profile, prompt="p", materials=()),
            materials=(), admit=admitted.append,
        )
    assert exc.value.code is ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN
    assert len(admitted) == 1
    assert sum(1 for c in calls if c[1:3] == ("node", "run")) == 1

    factory_transport = create_cli_transport(runner=base_runner)
    assert isinstance(factory_transport, JimengCliTransport)
    assert factory_transport.transport_kind == "cli"

    # Browser transport attempting to recover a CLI dispatch fails closed.
    timeout_runner, _ = _fake_cli_runner(run_mode="timeout", op_state="succeeded")
    provider, service, committer, paid = _durable_cli_case(tmp_path, monkeypatch, timeout_runner)
    with pytest.raises(AiVideoError):
        service.submit_once(
            attempt_id=paid.attempt_id, paid_preview=paid, reservation_id="cli-res-1",
        )
    provider._transport = object()
    with pytest.raises(AiVideoError) as mismatch:
        service.recover_jimeng_unknown_once(attempt_id=paid.attempt_id)
    assert mismatch.value.code is ErrorCode.VIDEO_REQUEST_INVALID


def _durable_cli_case(root, monkeypatch, runner):
    raw_img = b"cli-image-bytes"
    profile = _profile(model_id="seedance_2.6_flash", input_mode="multimodal", resolution="480p")
    transport = JimengCliTransport(runner=runner)
    provider = JimengVideoProvider(
        profile=profile, transport=transport,
        reference_resolver=lambda _: raw_img, committer=None, now=lambda: NOW,
    )
    declared = provider.capabilities()
    synthetic = VideoProviderCapabilities.create(provider_name="jimeng", variants=tuple(
        cap.model_copy(update={"production_qualification": "QUALIFIED"}) for cap in declared.variants
    ))
    monkeypatch.setattr(provider, "capabilities", lambda: synthetic)
    image = VideoImageReferenceBinding(
        role="reference", asset_id="image-a",
        asset_sha256=hashlib.sha256(raw_img).hexdigest(),
        size_bytes=len(raw_img), mime_type="image/png", width=1280, height=720,
    )
    req = _request(
        provider_name="jimeng", provider_kind="jimeng", model_id=profile.model_id,
        provider_profile=profile.pointer(), mode=VideoGenerationMode.REFERENCE_TO_VIDEO,
        prompt_text="The room reference {{image:0}}",
        image_bindings=(image,), media_bindings=(),
        output_requirement=profile.output(),
    )
    prepared = prepare_remote_generation(
        root=root, provider=provider, request=req,
        compiler_id=profile.compiler_id, compiler_version="1",
        input_bytes={"image-a": raw_img}, requirement_timing_mode="content_driven",
        authored=True,
    )
    resolved = prepared.resolved_request
    paid = PaidProviderCallPreview.create(
        attempt_id="attempt-cli-1", operation="video_generation",
        provider_kind="jimeng", model_id=profile.model_id,
        request_fingerprint=resolved.resolved_generation_hash,
        billing_mode="remote_metered", currency="CRD",
        estimated_cost_upper_bound_microunits=profile.credit_upper_bound * 1_000_000,
        destination="https://jimeng.jianying.com", method="POST",
        egress_items=provider.egress_items(resolved),
        retention_mode="provider_standard", provider_policy_snapshot_id="jimeng-cli-test",
        secret_reference=SecretReference(kind="secret_store", reference_id=JIMENG_CLI_SECRET_ID),
    )
    auth = PaidProviderAuthorizationDecision.create(
        attempt_id=paid.attempt_id, preview_fingerprint=paid.preview_fingerprint,
        explicit_opt_in=True, actor=ActorIdentity(actor_id="test-owner", actor_kind="human"),
        opt_in_policy_receipt_id="opt-in-cli", budget_policy_id="budget-cli",
        budget_currency="CRD",
        project_budget_ceiling_microunits=profile.credit_upper_bound * 1_000_000,
        per_call_ceiling_microunits=profile.credit_upper_bound * 1_000_000,
        egress_authorized=True, egress_policy_receipt_id="egress-cli",
        live_test_authorized=True, live_authorization_receipt_id="live-cli",
        issued_at=NOW - timedelta(minutes=1), expires_at=NOW + timedelta(minutes=10),
        max_submit_count=1,
    )
    committer = ProductionStateCommitter(
        root, paid_provider_authorizer=lambda _: auth, paid_provider_clock=lambda: NOW,
    )
    provider._committer = committer
    service = VideoGenerationService(committer=committer, provider=provider)
    service.start(attempt_id=paid.attempt_id, request=resolved, execution_binding=prepared.execution_binding)
    return provider, service, committer, paid


def test_cli_material_failure_precedes_account_lookup_and_closes_paid_intent(tmp_path, monkeypatch):
    runner, calls = _fake_cli_runner()
    provider, service, committer, paid = _durable_cli_case(tmp_path, monkeypatch, runner)
    provider._reference_resolver = lambda _: b"bad-image-bytes"
    with pytest.raises(AiVideoError) as exc:
        service.submit_once(attempt_id=paid.attempt_id, paid_preview=paid, reservation_id="cli-res-1")
    assert calls == []
    assert exc.value.code is ErrorCode.VIDEO_PROVIDER_FAILED
    current = load_production_project(tmp_path / "project.yaml").manifest.attempts[-1]
    receipt = committer._reopen_paid_submit(current.paid_provider_state.submit_receipt)
    assert receipt.outcome is PaidProviderSubmitOutcome.KNOWN_NO_EFFECT
    assert committer.read_jimeng_dispatch(paid.attempt_id, required=False) is None
    with pytest.raises(AiVideoError):
        service.submit_once(attempt_id=paid.attempt_id, paid_preview=paid, reservation_id="cli-res-2")
    assert calls == []


def test_canonical_e2e_cli_happy_path_and_strict_reopen(tmp_path, monkeypatch):
    runner, calls = _fake_cli_runner(confirm_required=True, op_state="succeeded")
    provider, service, committer, paid = _durable_cli_case(tmp_path, monkeypatch, runner)

    submission = service.submit_once(
        attempt_id=paid.attempt_id, paid_preview=paid, reservation_id="cli-res-1",
    )
    loaded = load_production_project(tmp_path / "project.yaml")
    current = loaded.manifest.attempts[-1]
    assert current.status.value == "running"
    receipt = committer._reopen_paid_submit(current.paid_provider_state.submit_receipt)
    dispatch = committer.read_jimeng_dispatch(paid.attempt_id)
    canvas = committer.read_jimeng_canvas_snapshot(paid.attempt_id)
    assert dispatch.transport_kind == "cli"
    assert dispatch.resource_id is None
    assert canvas.transport_kind == "cli"
    assert receipt.external_effect_id == f"{dispatch.submit_id}:cli"
    assert submission.submission_fingerprint
    for blob in (dispatch.model_dump_json(), canvas.model_dump_json()):
        for secret in ("secret-credit-token-xyz", USER_ID, "ShouldNotLeak", "req-leak-me", "consumptionSubject"):
            assert secret not in blob

    obs = service.refresh_once(attempt_id=paid.attempt_id)
    assert obs.state is VideoTaskState.SUCCEEDED
    assert obs.provider_file_id == OUT_RES_ID

    fetched = service.fetch_once(attempt_id=paid.attempt_id)
    assert fetched.receipt.artifact_sha256 == VIDEO_SHA
    assert sum(1 for c in calls if c[1:3] == ("node", "run")) == 1


def test_canonical_e2e_cli_unknown_recovery_and_strict_reopen(tmp_path, monkeypatch):
    runner, calls = _fake_cli_runner(run_mode="timeout", op_state="succeeded")
    _, service, committer, paid = _durable_cli_case(tmp_path, monkeypatch, runner)

    with pytest.raises(AiVideoError) as exc:
        service.submit_once(
            attempt_id=paid.attempt_id, paid_preview=paid, reservation_id="cli-res-1",
        )
    assert exc.value.code is ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN
    assert committer._read_manifest().attempts[-1].status.value == "outcome_unknown"

    recovered = service.recover_jimeng_unknown_once(attempt_id=paid.attempt_id)
    assert recovered.submission_fingerprint
    loaded = load_production_project(tmp_path / "project.yaml")
    current = loaded.manifest.attempts[-1]
    assert current.status.value == "running"
    receipt = committer._reopen_paid_submit(current.paid_provider_state.submit_receipt)
    assert receipt.outcome is PaidProviderSubmitOutcome.ACCEPTED
    assert receipt.external_effect_id.endswith(":cli")
    assert receipt.jimeng_accepted_effect.task_id == "cli"
    assert receipt.jimeng_accepted_effect.observed_status == "succeeded"
    assert sum(1 for c in calls if c[1:3] == ("node", "run")) == 1


@pytest.mark.parametrize("op_state", ["absent", "awaiting_confirmation"])
def test_canonical_e2e_cli_recovery_fails_closed_on_unproven_state(tmp_path, monkeypatch, op_state):
    runner, calls = _fake_cli_runner(run_mode="timeout", op_state=op_state, node_resource_id=None)
    _, service, committer, paid = _durable_cli_case(tmp_path, monkeypatch, runner)

    with pytest.raises(AiVideoError) as exc:
        service.submit_once(
            attempt_id=paid.attempt_id, paid_preview=paid, reservation_id="cli-res-1",
        )
    assert exc.value.code is ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN

    with pytest.raises(AiVideoError) as rec:
        service.recover_jimeng_unknown_once(attempt_id=paid.attempt_id)
    assert rec.value.code is ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN
    assert committer._read_manifest().attempts[-1].status.value == "outcome_unknown"
    assert sum(1 for c in calls if c[1:3] == ("node", "run")) == 1
