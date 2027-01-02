"""Offline unit and canonical E2E tests for JimengCliTransport."""

from __future__ import annotations

import hashlib
import json
import struct
import zlib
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
NODE_ID = "node_c0d3test01"
UPLOAD_RES_ID = "11111111-2222-3333-4444-555555555555"
OUT_RES_ID = "a6f82f10-bbe0-4a61-b54e-5e8e1acb6edf"
VIDEO_BYTES = b"\x00\x00\x00\x18ftypmp42" + b"cli-test-video-bytes"


def _png_bytes(width: int = 1280, height: int = 720) -> bytes:
    """Return a valid opaque RGBA PNG for Registry reopen tests."""
    raw = b"".join(b"\x00" + (b"\x20\x20\x20\xff" * width) for _ in range(height))

    def chunk(kind: bytes, payload: bytes) -> bytes:
        body = kind + payload
        return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )
VIDEO_SHA = hashlib.sha256(VIDEO_BYTES).hexdigest()


def _profile(*, model_id="seedance_2.6_flash", input_mode="multimodal",
             resolution="480p", credit_upper_bound=50, duration_seconds=5, camera_motion=None):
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
        camera_motion=camera_motion,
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


def _quote(*, credits=12, required=False):
    return {
        "draftVersion": 21, "totalMaxCredits": credits, "confirmable": True,
        "confirmationRequired": required,
        "items": [{"nodeId": NODE_ID, "maxCredits": credits}],
    }


def _fake_cli_runner(*, user_id=USER_ID, create_ok=True, quote_credits=20,
                     confirm_required=True, run_mode="ok", op_state="succeeded",
                     node_resource_id=OUT_RES_ID, download_bytes=VIDEO_BYTES,
                     reported_sha=None, quote_data=None, draft=None, operation_data=None,
                     confirmation=None):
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
            if quote_data is not None:
                return _envelope(quote_data)
            return _envelope({
                "totalMaxCredits": quote_credits,
                "confirmationRequired": confirm_required,
                "draftVersion": 1,
            })
        if cmd[:2] == ("node", "confirm"):
            if confirmation is not None:
                return confirmation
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
            if operation_data is not None:
                return _envelope(operation_data(submit_id))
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
            if draft is not None:
                return _envelope(draft)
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


def _frame_case(mode, *, camera_motion=None):
    profile = _profile(input_mode=mode, duration_seconds=6, credit_upper_bound=12, camera_motion=camera_motion)
    materials = (_material(image_role="first_frame"),)
    if mode == "first_last_frame":
        materials += (_material(1, storage_id="bbbbbbbb-2222-3333-4444-555555555555",
                                image_role="last_frame"),)
    draft = _node_show_data(resource_id=None)
    draft["nodes"][0]["node"]["generation"] = {
        "mode": "first_last_frame", "model": "seedance_2.6_flash",
        "ratio": "16:9", "prompt": "Open to close.", "durationSeconds": 6,
        "resolution": "480p", "outputCount": 1,
        "references": [{"kind": "resource", "type": "image", "id": m.storage_id} for m in materials],
    }
    params = cli_video_params(profile=profile, prompt="Open to close.", materials=materials)
    return profile, materials, params, draft


@pytest.mark.parametrize("mode", ["first_frame", "first_last_frame"])
def test_cli_frame_mode_uses_saved_ratio_and_ordered_slots_before_admit(mode):
    profile, materials, params, draft = _frame_case(mode)
    runner, calls = _fake_cli_runner(quote_data={"quote": _quote()}, confirm_required=False, draft=draft)
    admitted = []

    def admit(submit_id):
        assert calls[-1][1:3] == ("node", "show")
        admitted.append(submit_id)

    result = JimengCliTransport(runner=runner).submit_cli(
        profile=profile, materials=materials, cli_params=params, admit=admit,
    )
    assert params["ratio"] == "16:9"
    assert "camera_motion" not in params
    assert admitted == [result["submit_id"]]
    assert [c[2] for c in calls] == ["account", "create", "quote", "show", "run"]
    create = calls[1]
    assert "--ratio" not in create and "--run" not in create and "--camera-motion" not in create
    assert create[create.index("--count") + 1] == "1"
    assert create[create.index("--mode") + 1] == "first_last_frame"
    assert [create[i + 1] for i, x in enumerate(create) if x == "--ref"] == [
        f"res:{m.storage_id}" for m in materials
    ]
    assert "--credit-token" not in calls[-1]


@pytest.mark.parametrize("motion", ["truck_left", "truck_right"])
@pytest.mark.parametrize("fresh_status", ["idle", "empty"])
def test_cli_camera_motion_passes_only_sealed_selection(motion, fresh_status):
    profile, materials, params, draft = _frame_case("first_frame", camera_motion=motion)
    node = draft["nodes"][0]["node"]
    node["status"] = fresh_status
    if fresh_status == "empty":
        node.pop("currentResourceId")
    assert params["camera_motion"] == motion
    draft["nodes"][0]["node"]["generation"]["toolSelections"] = [
        {"kind": "camera_motion", "fields": [{"name": "key", "values": [motion]}]},
    ]
    runner, calls = _fake_cli_runner(quote_data={"quote": _quote()}, confirm_required=False, draft=draft)
    admitted = []
    result = JimengCliTransport(runner=runner).submit_cli(
        profile=profile, materials=materials, cli_params=params, admit=admitted.append,
    )
    assert admitted == [result["submit_id"]]
    assert calls[1][calls[1].index("--camera-motion") + 1] == motion
    assert sum(c.count("--camera-motion") for c in calls) == 1


@pytest.mark.parametrize("approved,sent,saved", [
    ("truck_left", "truck_right", None), (None, "truck_right", None), ("truck_left", None, None),
    ("truck_left", "truck_left", None), ("truck_left", "truck_left", "truck_right"),
    (None, None, "truck_left"),
])
def test_cli_camera_motion_drift_never_runs(approved, sent, saved):
    profile, materials, params, draft = _frame_case("first_frame", camera_motion=approved)
    if sent is None:
        params.pop("camera_motion", None)
    else:
        params["camera_motion"] = sent
    if saved:
        draft["nodes"][0]["node"]["generation"]["toolSelections"] = [
            {"kind": "camera_motion", "fields": [{"name": "key", "values": [saved]}]},
        ]
    runner, calls = _fake_cli_runner(quote_data={"quote": _quote()}, confirm_required=False, draft=draft)
    with pytest.raises(JimengSubmitNotDispatched):
        JimengCliTransport(runner=runner).submit_cli(
            profile=profile, materials=materials, cli_params=params, admit=lambda _: pytest.fail("must not admit"),
        )
    assert [c[2] for c in calls] == ([] if sent != approved else ["account", "create", "quote", "show"])


@pytest.mark.parametrize("field,value", [
    ("ratio", "9:16"), ("ratio", None), ("durationSeconds", 7), ("outputCount", True),
    ("prompt", "Changed"), ("model", "seedance_2.6"), ("resolution", "720p"),
    ("mode", "m2v"), ("references", []), ("order", None), ("role", "last_frame"),
])
def test_cli_frame_draft_drift_stops_before_admit(field, value):
    profile, materials, params, draft = _frame_case("first_last_frame")
    generation = draft["nodes"][0]["node"]["generation"]
    if field == "order":
        generation["references"].reverse()
    elif field == "role":
        generation["references"][0]["role"] = value
    else:
        generation[field] = value
    runner, calls = _fake_cli_runner(quote_data={"quote": _quote()}, confirm_required=False, draft=draft)
    with pytest.raises(JimengSubmitNotDispatched):
        JimengCliTransport(runner=runner).submit_cli(
            profile=profile, materials=materials, cli_params=params, admit=lambda _: pytest.fail("must not admit"),
        )
    assert [c[2] for c in calls] == ["account", "create", "quote", "show"]


@pytest.mark.parametrize("command,layer,update", [
    ("account", "data", {"error": {"code": 5006}}),
    ("create", "data", {"error": {"code": 5006}}),
    ("create", "data", {"node": {"nodeId": "different"}}),
    ("show", "envelope", {"error": {"code": 5006}}),
    ("show", "data", {"error": {"code": 5006}}),
    ("show", "entry", {"error": {"code": 5006}}),
    ("show", "entry", {"nodeId": "different"}),
    ("show", "node", {"status": "running"}),
    ("show", "node", {"status": "empty", "resources": [{"resourceId": OUT_RES_ID}]}),
    ("show", "node", {"status": "empty", "error": {"code": 5006}}),
    ("show", "node", {"status": "empty", "currentResourceId": OUT_RES_ID}),
    ("show", "node", {"status": "empty", "resources": None}),
    ("show", "node", {"status": "succeeded"}),
    ("show", "node", {"status": None}),
    ("show", "node", {"error": {"code": 5006}}),
    ("show", "node", {"currentResourceId": OUT_RES_ID}),
    ("show", "node", {"resources": [{"resourceId": OUT_RES_ID}]}),
    ("show", "generation", {"error": "https://example.invalid/error"}),
    ("show", "reference", {"error": {"code": 5006}}),
    ("show", "extra", {"result": "NOT_FOUND"}),
])
def test_frame_admission_requires_one_clean_idle_draft(command, layer, update):
    profile, materials, params, draft = _frame_case("first_frame", camera_motion="truck_right")
    draft["nodes"][0]["node"]["generation"]["toolSelections"] = [
        {"kind": "camera_motion", "fields": [{"name": "key", "values": ["truck_right"]}]},
    ]
    base, calls = _fake_cli_runner(quote_data={"quote": _quote()}, confirm_required=False, draft=draft)

    def runner(argv, timeout):
        rc, out, err = base(argv, timeout)
        if argv[2] == command:
            env = json.loads(out)
            targets = {"envelope": env, "data": env["data"]}
            if command == "show":
                nodes = env["data"]["nodes"]
                node = nodes[0]["node"]
                generation = node["generation"]
                targets.update(entry=nodes[0], node=node, generation=generation, reference=generation["references"][0])
                if layer == "extra":
                    nodes.append(update)
            if layer != "extra":
                targets[layer].update(update)
            out = json.dumps(env)
        return rc, out, err

    with pytest.raises(JimengSubmitNotDispatched):
        JimengCliTransport(runner=runner).submit_cli(
            profile=profile, materials=materials, cli_params=params, admit=lambda _: pytest.fail("must not admit"),
        )
    assert calls[-1][2] == command and all(call[2] != "run" for call in calls)


@pytest.mark.parametrize("status", ["running", "failed", "succeeded"])
def test_post_submit_read_can_observe_non_idle_node(status):
    data = _node_show_data()
    data["nodes"][0]["node"]["status"] = status
    runner, _ = _fake_cli_runner(draft=data)
    saved = JimengCliTransport(runner=runner).read_node(profile=_profile())
    assert saved["node"]["status"] == status
    assert "req-leak-me" not in saved["draft_json"]


@pytest.mark.parametrize("mode", ["text_to_video", "multimodal"])
@pytest.mark.parametrize("nested", [False, True])
def test_cli_full_quote_with_confirmation_keeps_explicit_ratio(mode, nested):
    profile = _profile(input_mode=mode)
    materials = (_material(),) if mode == "multimodal" else ()
    prompt = "Pan {{image:0}}" if materials else "Pan"
    quote = _quote(required=True)
    runner, calls = _fake_cli_runner(quote_data={"quote": quote} if nested else quote)
    admitted = []
    result = JimengCliTransport(runner=runner).submit_cli(
        profile=profile, materials=materials, admit=admitted.append,
        cli_params=cli_video_params(profile=profile, prompt=prompt, materials=materials),
    )
    assert [c[2] for c in calls] == ["account", "create", "quote", "confirm", "run"]
    assert calls[1][calls[1].index("--ratio") + 1] == "16:9"
    assert calls[3][calls[3].index("--credit-ceiling") + 1] == str(profile.credit_upper_bound)
    assert admitted == [result["submit_id"]]
    assert "secret-credit-token-xyz" not in str(result)


@pytest.mark.parametrize("quote_data", [
    {"quote": None}, {"quote": {}}, {"quote": _quote(), **_quote()},
    {"quote": {"totalMaxCredits": 12, "confirmationRequired": False}},
    {"quote": _quote(credits=51)}, {"quote": _quote(credits=-1)},
    {"quote": _quote(credits=True)}, {"quote": _quote(credits=12.0)},
    {"quote": _quote(required=0)}, {"quote": _quote(required=None)},
    {"quote": dict(_quote(), confirmable=False)}, {"quote": dict(_quote(), confirmable=1)},
    {"quote": dict(_quote(), error={"code": 40018})},
    {"quote": dict(_quote(), items=[])}, {"quote": dict(_quote(), items=_quote()["items"] * 2)},
    {"quote": dict(_quote(), items=[{"nodeId": "node_other", "maxCredits": 12}])},
    {"quote": dict(_quote(), items=[{"nodeId": NODE_ID, "maxCredits": 11}])},
    {"quote": dict(_quote(credits=1), items=[{"nodeId": NODE_ID, "maxCredits": True}])},
    {"quote": dict(_quote(), items=[{"nodeId": NODE_ID, "maxCredits": 12, "error": {"code": 5006}}])},
    {"totalMaxCredits": 12}, dict(_quote(), confirmable=False),
    dict(_quote(), items=[{"nodeId": NODE_ID, "maxCredits": 13}]),
])
def test_cli_quote_must_be_unambiguous_and_within_bound(quote_data):
    profile = _profile(input_mode="text_to_video")
    runner, calls = _fake_cli_runner(quote_data=quote_data)
    with pytest.raises(JimengSubmitNotDispatched):
        JimengCliTransport(runner=runner).submit_cli(
            profile=profile, cli_params=cli_video_params(profile=profile, prompt="p", materials=()),
            materials=(), admit=lambda _: pytest.fail("must not admit"),
        )
    assert [c[2] for c in calls] == ["account", "create", "quote"]


@pytest.mark.parametrize("confirmation", [
    _envelope({"creditConfirmationToken": " "}), _envelope({}),
    _envelope({"creditConfirmationToken": "unused", "creditCeiling": 51}),
    _envelope({"creditConfirmationToken": "unused", "nodeId": "node_other"}),
    (10, json.dumps({"ok": False, "creditConfirmation": {"minimumCreditCeiling": 51}}), ""),
])
def test_cli_confirmation_rejected_before_admit(confirmation):
    profile = _profile(input_mode="text_to_video")
    runner, calls = _fake_cli_runner(quote_data={"quote": _quote(required=True)}, confirmation=confirmation)
    with pytest.raises(JimengSubmitNotDispatched):
        JimengCliTransport(runner=runner).submit_cli(
            profile=profile, cli_params=cli_video_params(profile=profile, prompt="p", materials=()),
            materials=(), admit=lambda _: pytest.fail("must not admit"),
        )
    assert [c[2] for c in calls] == ["account", "create", "quote", "confirm"]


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


@pytest.mark.parametrize("node_id", [
    "node_clitest01", "node_c0d3test0", "node_c0d3test011", "node_C0d3test01",
    "node_c0d3testi1", "node_c0d3testl1", "node_c0d3testo1", "node_c0d3testu1",
])
def test_cli_node_id_format_is_validated_before_account_or_upload(node_id):
    profile = _profile().model_copy(update={"node_id": node_id})
    runner, calls = _fake_cli_runner()
    with pytest.raises(AiVideoError) as exc:
        JimengCliTransport(runner=runner).submit_cli(
            profile=profile,
            cli_params=cli_video_params(profile=profile, prompt="p", materials=()),
            materials=(),
            admit=lambda _: pytest.fail("must not admit"),
        )
    assert exc.value.code is ErrorCode.VIDEO_REQUEST_INVALID
    assert calls == []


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


def test_download_rejects_resource_substitution_before_writing_sink():
    base, calls = _fake_cli_runner()

    def wrong_resource(argv, timeout):
        base(argv, timeout)
        return _envelope({"resourceId": UPLOAD_RES_ID, "size": len(VIDEO_BYTES), "sha256": VIDEO_SHA})

    sink = BytesIO()
    with pytest.raises(AiVideoError) as exc:
        JimengCliTransport(runner=wrong_resource).download_resource(
            profile=_profile(), resource_id=OUT_RES_ID, sink=sink,
        )
    assert sink.getvalue() == b""
    assert exc.value.code is ErrorCode.VIDEO_PROVIDER_FAILED
    assert len(calls) == 1


def _completed_operation(submit_id):
    return {
        "operationRef": submit_id, "state": "succeeded", "submissionOutcome": "accepted",
        "resources": [{"resourceId": OUT_RES_ID, "sourceProjectId": PROJECT_ID, "state": "succeeded"}],
    }


@pytest.mark.parametrize("overrides", [
    {"operationRef": "different"}, {"submissionOutcome": "unknown"}, {"nodeId": "node_other"},
    {"resources": []}, {"resources": [{"resourceId": OUT_RES_ID, "state": "failed"}]},
    {"resources": [{"resourceId": OUT_RES_ID, "sourceProjectId": "other"}]},
    {"resources": [{"resourceId": OUT_RES_ID}, None]}, {"operation": {}},
])
def test_cli_operation_requires_exact_identity_and_unique_result(overrides):
    runner, calls = _fake_cli_runner(operation_data=lambda sid: {**_completed_operation(sid), **overrides})
    with pytest.raises(AiVideoError) as exc:
        JimengCliTransport(runner=runner).read_operation(profile=_profile(), submit_id="test-submit")
    assert exc.value.code is ErrorCode.VIDEO_PROVIDER_FAILED
    assert [c[2] for c in calls] == ["status"]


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
    raw_img = _png_bytes()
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


def test_canonical_cli_authorization_expiring_during_confirmation_never_runs(tmp_path, monkeypatch):
    base, calls = _fake_cli_runner(quote_data={"quote": _quote(required=True)})

    def late_confirmation(argv, timeout):
        result = base(argv, timeout)
        if argv[1:3] == ("node", "confirm"):
            provider._now = lambda: NOW + timedelta(minutes=11)
        return result

    provider, service, committer, paid = _durable_cli_case(tmp_path, monkeypatch, late_confirmation)
    with pytest.raises(AiVideoError) as exc:
        service.submit_once(attempt_id=paid.attempt_id, paid_preview=paid, reservation_id="cli-res-1")
    assert exc.value.code is ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN
    assert committer.read_jimeng_dispatch(paid.attempt_id, required=False) is None
    assert "secret-credit-token-xyz" not in repr(vars(provider._transport))
    assert calls[-1][1:3] == ("node", "confirm")
    assert not any(call[1:3] == ("node", "run") for call in calls)


@pytest.mark.parametrize("wrapped", [False, True])
def test_canonical_e2e_cli_happy_path_and_strict_reopen(tmp_path, monkeypatch, wrapped):
    runner, calls = _fake_cli_runner(
        confirm_required=not wrapped, quote_data={"quote": _quote()} if wrapped else None,
        operation_data=(lambda sid: {"operation": _completed_operation(sid)}) if wrapped else None,
    )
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


def test_canonical_e2e_cli_other_operation_cannot_recover_unknown(tmp_path, monkeypatch):
    runner, calls = _fake_cli_runner(
        run_mode="timeout", operation_data=lambda _: {"operation": _completed_operation("wrong-submit")},
    )
    _, service, _, paid = _durable_cli_case(tmp_path, monkeypatch, runner)
    with pytest.raises(AiVideoError) as exc:
        service.submit_once(attempt_id=paid.attempt_id, paid_preview=paid, reservation_id="cli-res-1")
    assert exc.value.code is ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN
    with pytest.raises(AiVideoError) as exc:
        service.recover_jimeng_unknown_once(attempt_id=paid.attempt_id)
    assert exc.value.code is ErrorCode.VIDEO_PROVIDER_OUTCOME_UNKNOWN
    current = load_production_project(tmp_path / "project.yaml").manifest.attempts[-1]
    assert current.status.value == "outcome_unknown"
    assert sum(c[1:3] == ("node", "run") for c in calls) == 1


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
