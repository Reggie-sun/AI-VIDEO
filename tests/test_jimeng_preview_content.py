"""Sealed offline fixtures, never real statements of approval or paid authority."""
from copy import deepcopy
from unittest.mock import Mock

import pytest

from ai_video.errors import AiVideoError
from ai_video.production.hashing import canonical_sha256
from ai_video.production.preview_approval import validate_preview_approval
from ai_video.production.video_requirement import GenerationIntent
from test_jimeng_unapproved_candidate import _draft, _draft_qa, _files


def _snapshot(tmp_path):
    canvas, runtime = _draft(tmp_path, strict=True)
    before = _files(tmp_path)
    preview = canvas.reference_preview(limits=runtime.configuration.execution_limits)
    assert runtime.reference_preview() == preview
    assert before == _files(tmp_path)
    return canvas, runtime, preview


def _display(canvas):
    loaded = canvas._load()
    return [(key, loaded.asset_paths[key].read_bytes()) for key in ("bridge", "lamp", "road", "sky")]


def _approve(canvas, preview):
    from ai_video.production.preview_approval import approval_from_preview
    return approval_from_preview(preview, displayed=_display(canvas), user_quote="TEST ONLY: fixture statement")


def _revise(canvas, approval):
    canvas.direction["preview_approvals"] = [approval]
    raw = canvas.direction["shots"][0]["generation"]["generation_intent"]
    raw["reference_planning"]["preview_approval"] = {"approval_hash": canonical_sha256(approval)}
    canvas.revise_authoring(attempt_id="test-only-review")
    manifest = canvas._load().manifest
    canvas.committer.activate_qa_policy(_draft_qa(GenerationIntent.model_validate(raw)),
        attempt_id="test-only-review-qa", expected_manifest_revision=manifest.manifest_revision)


def test_preapproval_shadow_recompile_persist_and_reopen(tmp_path, monkeypatch):
    canvas, runtime, preview = _snapshot(tmp_path)
    stop = Mock(side_effect=AssertionError("unexpected effect"))
    monkeypatch.setattr(runtime.committer, "record_paid_provider_submit_intent", stop)
    monkeypatch.setattr(runtime.provider, "submit", stop)
    approval = _approve(canvas, preview)
    validate_preview_approval(approval)
    _revise(canvas, approval)
    limits = runtime.configuration.execution_limits
    prepared = canvas.prepare(limits=limits)
    from ai_video.production.jimeng_preview_content import prepared_preview
    assert prepared_preview(prepared, canvas._load()) == preview
    assert canvas.reference_preview(limits=limits) == preview
    manifest = runtime.start(prepared=prepared, attempt_id="shadow")
    state = manifest.attempts[-1].video_generation_state
    assert state.phase.value == "request"
    assert runtime.committer._reopen_video_request(state.request) == prepared.resolved_request
    assert runtime.committer._reopen_generation_execution_binding(state.execution_binding) == prepared.execution_binding
    assert manifest.attempts[-1].paid_provider_state is None
    stop.assert_not_called()


@pytest.mark.parametrize("fault", ["truncated", "thumbnail", "swapped", "extra", "quote"])
def test_display_failure_cannot_be_confirmed(tmp_path, fault):
    canvas, runtime, preview = _snapshot(tmp_path)
    from ai_video.production.preview_approval import approval_from_preview
    display = _display(canvas)
    if fault == "truncated":
        display.pop()
    if fault == "thumbnail":
        display[-1] = ("sky", display[0][1])
    if fault == "swapped":
        display.reverse()
    if fault == "extra":
        display.append(display[-1])
    with pytest.raises(ValueError):
        approval_from_preview(preview, displayed=display, user_quote=" " if fault == "quote" else "TEST ONLY")


def test_no_downgrade_to_a_sealed_v1_or_removed_contract(tmp_path):
    canvas, runtime, preview = _snapshot(tmp_path)
    approval = _approve(canvas, preview)
    del approval["unit_previews"]
    approval["kind"] = "user-preview-approval/1"
    validate_preview_approval(approval)
    _revise(canvas, approval)
    with pytest.raises(AiVideoError, match="preview_approval"):
        canvas.prepare(limits=runtime.configuration.execution_limits)
    del canvas.direction["shots"][0]["preview_contract"]
    with pytest.raises(AiVideoError, match="preview"):
        canvas.revise_authoring(attempt_id="remove-contract")


@pytest.mark.parametrize(("fault", "diagnostic"), [
    ("order", r"materials\[0\].asset_id"), ("role", r"materials\[1\].owners"),
    ("extra", r"materials.length"), ("missing", r"materials.length"),
    ("compiler", "provider.compiler"), ("version", "provider.version"), ("model", "provider.model"),
    ("profile_version", "provider.profile_version"), ("mode", "provider.mode"),
    ("template", "provider.template"), ("prompt", "prompt"), ("output", "provider.output"),
    ("context", "authored.context"), ("waiver", "authored.intent"),
])
def test_recompile_rejects_a_different_but_self_consistent_approved_snapshot(tmp_path, fault, diagnostic):
    from hashlib import sha256
    from ai_video.production.preview_approval import approval_from_preview

    canvas, runtime, preview = _snapshot(tmp_path)
    content = preview["content"]
    rows, display = content["materials"], _display(canvas)
    if fault == "order":
        for seq in (rows, content["display"], display):
            seq[0], seq[1] = seq[1], seq[0]
        for i, row in enumerate(rows):
            row["native_index"], row["native_path"] = i, f"materials[{i}]"
    elif fault == "role":
        rows[1]["owners"][0]["role"] = "identity"
    elif fault in ("extra", "missing"):
        for seq in (rows, content["display"], display):
            if fault == "extra":
                seq.append(deepcopy(seq[-1]))
            else:
                seq.pop()
        if fault == "extra":
            rows[-1].update(native_index=4, native_path="materials[4]")
    elif fault == "prompt":
        content["prompt"] += "。"
        content["prompt_sha256"] = sha256(content["prompt"].encode()).hexdigest()
    elif fault == "output":
        content["provider"]["output"]["native_audio"] = False
    elif fault == "context":
        content["authored"]["context"]["boundary"] = {"independent": True}
    elif fault == "waiver":
        content["authored"]["intent"]["reference_planning"]["identity_waivers"] = [
            {"character_id": "other", "reason": "test"}]
    else:
        content["provider"][fault] = "other"
    preview["content_sha256"] = canonical_sha256(content)
    approval = approval_from_preview(preview, displayed=display, user_quote="TEST ONLY")
    _revise(canvas, approval)
    with pytest.raises(AiVideoError, match=diagnostic):
        canvas.prepare(limits=runtime.configuration.execution_limits)
    assert not runtime.live_transport_supplied
    assert not any(a.video_generation_state for a in canvas._load().manifest.attempts)


def _paid_preview(runtime, prepared, *, changed=False):
    from ai_video.production.paid_provider import PaidProviderCallPreview, SecretReference
    request = prepared.resolved_request
    egress = runtime.provider.egress_items(request)
    return PaidProviderCallPreview.create(attempt_id="shadow", operation="video_generation",
        provider_kind=request.provider_kind, model_id=request.model_id,
        request_fingerprint=request.resolved_generation_hash, billing_mode="remote_metered", currency="CRD",
        estimated_cost_upper_bound_microunits=1_000_000, destination="https://jimeng.jianying.com",
        method="POST", egress_items=egress[::-1] if changed else egress,
        retention_mode="provider_standard", provider_policy_snapshot_id="test",
        secret_reference=SecretReference(kind="secret_store", reference_id="JIMENG_BROWSER_SESSION"))


def _offline_authorization(paid):
    from datetime import timedelta
    from test_production_jimeng import NOW, PaidProviderAuthorizationDecision, ActorIdentity
    return PaidProviderAuthorizationDecision.create(
        attempt_id="shadow", preview_fingerprint=paid.preview_fingerprint, explicit_opt_in=True,
        actor=ActorIdentity(actor_id="fixture", actor_kind="human"), opt_in_policy_receipt_id="test",
        budget_policy_id="test", budget_currency="CRD", project_budget_ceiling_microunits=1_000_000,
        per_call_ceiling_microunits=1_000_000, egress_authorized=True, egress_policy_receipt_id="test",
        live_test_authorized=True, live_authorization_receipt_id="test", issued_at=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(minutes=1), max_submit_count=1)


@pytest.mark.parametrize("damage", ["source", "approval", "egress", "permit-time", "persisted", "attempt_id", "currency", "provider_kind", "model_id", "operation", "destination", "estimated_cost_upper_bound_microunits"])
def test_request_and_both_paid_checkpoints_stop_before_effect(tmp_path, monkeypatch, damage):
    from test_production_jimeng import NOW

    canvas, runtime, preview = _snapshot(tmp_path)
    approval = _approve(canvas, preview)
    _revise(canvas, approval)
    prepared = canvas.prepare(limits=runtime.configuration.execution_limits)
    committer = runtime.committer
    if damage == "persisted":
        original = committer._reopen_video_request
        def altered(pointer):
            return original(pointer).model_copy(update={"prompt_text": "changed"})
        monkeypatch.setattr(committer, "_reopen_video_request", altered)
        with pytest.raises(AiVideoError, match="Persisted"):
            runtime.start(prepared=prepared, attempt_id="shadow")
        return
    runtime.start(prepared=prepared, attempt_id="shadow")
    project = canvas._load()
    path = project.asset_paths["sky"]
    if damage == "source":
        path.write_bytes(b"changed")
    if damage == "approval":
        ref = next(r for r in project.project.source_provenance if r.content_hash == canonical_sha256(approval))
        (project.root / ref.reference).write_bytes(b"{}")
    def authorize(paid):
        if damage != "permit-time":
            pytest.fail("authorization before input verification")
        path.write_bytes(b"changed after authorization")
        return _offline_authorization(paid)
    check = Mock(side_effect=authorize)
    stop = Mock(side_effect=AssertionError("transport reached"))
    monkeypatch.setattr(committer, "_paid_provider_authorizer", check)
    monkeypatch.setattr(committer, "_paid_provider_clock", lambda: NOW)
    monkeypatch.setattr(runtime.provider, "submit", stop)
    paid = _paid_preview(runtime, prepared, changed=damage == "egress")
    if damage in type(paid).model_fields:
        paid = paid.model_copy(update={damage: 2 if damage.startswith("estimated_") else "changed"})
    with pytest.raises(AiVideoError):
        runtime.service.submit_once(attempt_id="shadow", paid_preview=paid, reservation_id="test")
    assert check.call_count == int(damage == "permit-time")
    stop.assert_not_called()
    assert committer._read_manifest().attempts[-1].paid_provider_state is None


def test_cannot_drop_contract_by_renaming_the_same_occurrence(tmp_path):
    canvas, _, _ = _snapshot(tmp_path)
    row = canvas.direction["shots"][0]
    del row["preview_contract"]
    row["shot"]["shot_id"] = "renamed"
    canvas.direction["storyboard"]["beats"][0]["shot_ids"] = ["renamed"]
    with pytest.raises(AiVideoError, match="preview contract"):
        canvas.revise_authoring(attempt_id="rename")


@pytest.mark.parametrize("stage", ["review_only", "not_selected", "preparation"])
def test_same_image_can_serve_as_preparation_but_never_as_excluded_input(tmp_path, stage):
    canvas, runtime, preview = _snapshot(tmp_path)
    original = preview["content"]["display"][0]
    canvas.direction["shots"][0]["preview_context"] = [dict(
        asset_id=original["asset_id"], sha256=original["source_sha256"], stage=stage,
        purpose="design reference", position="opening")]
    canvas.revise_authoring(attempt_id="context")
    if stage == "preparation":
        current = canvas.reference_preview(limits=runtime.configuration.execution_limits)
        assert len(current["content"]["display"]) == 5
        assert len(current["content"]["materials"]) == 4
        assert current["content_sha256"] != preview["content_sha256"]
    else:
        with pytest.raises(AiVideoError, match="review-only"):
            canvas.reference_preview(limits=runtime.configuration.execution_limits)


def test_full_shadow_only_with_fake_transport_and_synthetic_authority(tmp_path, monkeypatch):
    from test_production_jimeng import FakeBrowser, NOW

    canvas, runtime, preview = _snapshot(tmp_path)
    _revise(canvas, _approve(canvas, preview))
    prepared = canvas.prepare(limits=runtime.configuration.execution_limits)
    browser = FakeBrowser()
    monkeypatch.setattr(runtime.provider, "_transport", browser)
    monkeypatch.setattr(runtime.provider, "_now", lambda: NOW)
    monkeypatch.setattr(runtime.committer, "_paid_provider_authorizer", _offline_authorization)
    monkeypatch.setattr(runtime.committer, "_paid_provider_clock", lambda: NOW)
    runtime.start(prepared=prepared, attempt_id="shadow")
    paid = _paid_preview(runtime, prepared)
    runtime.service.submit_once(attempt_id="shadow", paid_preview=paid, reservation_id="test")
    with pytest.raises(AiVideoError):
        runtime.service.submit_once(attempt_id="shadow", paid_preview=paid, reservation_id="test")
    assert len(browser.uploads) == 4 and browser.calls == 1
    assert [data for _, data, _ in browser.uploads] == [data for _, data in _display(canvas)]
    assert browser.params["prompt"] == preview["content"]["prompt"]
    report = runtime.compare_dispatch(attempt_id="shadow")
    assert report["mapping"] == "PASS" and report["quality"] == "NOT_EVALUATED"
    assert report["content_sha256"] == preview["content_sha256"]
    from ai_video.provider_console import project_workspace_detail
    from ai_video.production import _jimeng_project_reader

    def projected_mapping():
        detail = project_workspace_detail(tmp_path, "project/project.yaml")
        return detail["attempts"][0]["reference_controls"]["dispatch_mapping"]

    before = _files(tmp_path)
    assert projected_mapping() == "PASS"
    actual = runtime.committer.read_jimeng_dispatch("shadow")
    from ai_video.production._jimeng_submission_review import read_dispatch_mapping
    project = canvas._load()
    attempt = next(a for a in project.manifest.attempts if a.attempt_id == "shadow")
    request = prepared.resolved_request
    with monkeypatch.context() as patch:
        patch.setattr(_jimeng_project_reader, "_dispatch_for_attempt", lambda *_:
                      actual.model_copy(update={"materials": actual.materials[::-1]}))
        assert read_dispatch_mapping(project.root, attempt, request) == "FAIL"
        # A damaged project can be rejected even before the Console projects the attempt.
        assert not project_workspace_detail(tmp_path, "project/project.yaml")["attempts"]
        patch.setattr(_jimeng_project_reader, "_dispatch_for_attempt", Mock(side_effect=FileNotFoundError))
        assert read_dispatch_mapping(project.root, attempt, request) == "NOT_EVALUATED"
    assert before == _files(tmp_path)
    monkeypatch.setattr(runtime.committer, "read_jimeng_dispatch", lambda *a, **kw:
                        actual.model_copy(update={"materials": actual.materials[::-1]}))
    assert runtime.compare_dispatch(attempt_id="shadow")["mapping"] == "FAIL"
    monkeypatch.setattr(runtime.committer, "read_jimeng_dispatch", lambda *a, **kw: None)
    assert runtime.compare_dispatch(attempt_id="shadow")["mapping"] == "NOT_EVALUATED"
    assert browser.calls == 1


def test_candidate_operator_renders_same_snapshot_without_approval(tmp_path, monkeypatch, capsys):
    from scripts import canvas_production
    from ai_video.production.jimeng_preview_content import display_snapshots
    canvas, runtime, preview = _snapshot(tmp_path)
    assert display_snapshots(canvas._load(), preview) == tuple(_display(canvas))
    before = _files(tmp_path)
    monkeypatch.setattr(canvas_production, "_json", lambda *a: {"source": "fixture", "selection": {}})
    monkeypatch.setattr(canvas_production, "inspect_canvas_source", lambda *a: {})
    monkeypatch.setattr(canvas_production, "open_canvas_project", lambda **kw: (canvas, None, ()))
    monkeypatch.setattr(canvas_production.importlib, "import_module", lambda *a:
        type("Fixture", (), {"runtime": lambda **kw: {"committer": runtime.committer,
            "action_arguments": lambda *args: {"limits": runtime.configuration.execution_limits}}}))
    assert canvas_production.main(["reference_board", "--data", str(tmp_path / "fixture.json"),
        "--project-root", str(tmp_path / "project"), "--runtime", "fixture:runtime"]) == 0
    page = capsys.readouterr().out
    assert preview["content_sha256"] in page and "未提交" in page and "原图 4/4" in page
    assert before == _files(tmp_path)


@pytest.mark.parametrize("fault", ["unreadable", "supplement", "wrong_width", "wrong_type"])
def test_preview_approval_requires_decoded_originals_even_with_matching_digests(tmp_path, fault):
    from hashlib import sha256
    from ai_video.production.preview_approval import approval_from_preview

    canvas, _, preview = _snapshot(tmp_path)
    display = _display(canvas)
    content = preview["content"]
    material = content["materials"][-1]
    if fault == "wrong_width":
        material["width"] += 1
    elif fault == "wrong_type":
        material["mime_type"] = "image/jpeg"
    else:
        raw = b"unreadable still image"
        digest = sha256(raw).hexdigest()
        if fault == "unreadable":
            display[-1] = ("sky", raw)
            material.update(asset_sha256=digest, size_bytes=len(raw))
            content["display"][-1].update(source_sha256=digest, display_sha256=digest)
        else:
            display.append(("extra", raw))
            content["authored"]["context"]["preview_context"] = [dict(
                asset_id="extra", sha256=digest, stage="review_only", position="start", purpose="test")]
            content["display"].append(dict(asset_id="extra", role="review_only",
                path="assets/files/extra.png", source_sha256=digest, display_sha256=digest))
    preview["content_sha256"] = canonical_sha256(content)
    before = _files(tmp_path)
    with pytest.raises(ValueError, match=r"display\[[34]\]"):
        approval_from_preview(preview, displayed=iter(display), user_quote="fixture only")
    assert _files(tmp_path) == before


def test_unreadable_final_original_stops_the_candidate_and_strict_recompile(tmp_path, monkeypatch):
    from io import BytesIO
    from PIL import Image
    canvas, runtime, preview = _snapshot(tmp_path)
    _revise(canvas, _approve(canvas, preview))
    last = _display(canvas)[-1][1]
    before = _files(tmp_path)
    original = Image.open
    calls = []

    def unavailable(stream, *args, **kwargs):
        if isinstance(stream, BytesIO) and stream.getvalue() == last:
            calls.append("last")
            raise OSError("fixture decoder cannot display the last still")
        return original(stream, *args, **kwargs)

    monkeypatch.setattr(Image, "open", unavailable)
    stop = Mock(side_effect=AssertionError("unexpected authorization or upload"))
    monkeypatch.setattr(runtime.committer, "record_paid_provider_submit_intent", stop)
    monkeypatch.setattr(runtime.provider, "submit", stop)
    limits = runtime.configuration.execution_limits
    with pytest.raises(AiVideoError, match=r"display\[3\]"):
        canvas.reference_preview(limits=limits)
    with pytest.raises(AiVideoError):
        canvas.prepare(limits=limits)
    assert calls == ["last", "last"]
    assert _files(tmp_path) == before
    stop.assert_not_called()
