"""Small, offline reconstructions. No saved project, platform ID or approved input."""
import hashlib
import json
from pathlib import Path

import pytest

from ai_video.production.jimeng import JimengVideoProvider
from ai_video.production.jimeng_contracts import JimengProfile
from ai_video.production.video import VideoGenerationMode, VideoImageReferenceBinding, VideoMediaReferenceBinding
from ai_video.production.video_reference_controls import video_reference_control_report
from production_project_factory import _p7_png
from test_production_minimax_h3 import _request

CASES = json.loads((Path(__file__).parent / "fixtures/jimeng_reference_preview.json").read_text())


def _resolve(prompt, images, media=()):
    profile = JimengProfile(model_id="seedance_2.0_vip", account_sha256="a" * 64,
        project_id="00000000-0000-0000-0000-000000000000", node_id="node_fixture",
        duration_seconds=7, resolution="1080p", aspect_ratio="9:16",
        benefit_amount=7 + (2 if media else 0), benefit_type="fixture", credit_upper_bound=1)
    provider = JimengVideoProvider(profile=profile, transport=None, committer=None, reference_resolver=None)
    request = _request(provider_name="jimeng", provider_kind="jimeng", target_shot_id="S13",
        provider_profile=profile.pointer(), model_id=profile.model_id, output_requirement=profile.output(),
        mode=VideoGenerationMode.REFERENCE_TO_VIDEO, prompt_text=prompt,
        image_bindings=images, media_bindings=media)
    return provider.resolve(request)


@pytest.fixture
def sample(tmp_path):
    case = CASES["F1"]
    paths = {}
    for i, name in enumerate(case["authored"]):
        path = tmp_path / (name + ".png")
        path.write_bytes(_p7_png(8, 8, rgba=bytes([i, 4, 8, 255])))
        paths[name] = path
    images, materials, expected = [], [], []
    for i, name in enumerate(case["slots"]):
        payload = paths[name].read_bytes()
        sha = hashlib.sha256(payload).hexdigest()
        images.append(VideoImageReferenceBinding(role="reference", asset_id=name,
            asset_sha256=sha, size_bytes=len(payload), mime_type="image/png", width=8, height=8))
        expected.append(dict(asset_id=name, sha256=sha))
        materials.append(dict(index=i, kind="image", asset_id=name, sha256=sha, size_bytes=len(payload)))
    return dict(request=_resolve(case["prompt"], tuple(images)), expected_prompt=case["prompt"],
                expected_inputs=expected, materials=materials), paths


def _compare(values, paths):
    from ai_video.production.jimeng_reference_preview import compare_jimeng_references

    return compare_jimeng_references(**values,
        payloads={name: p.read_bytes() for name, p in paths.items() if p.exists()})


def test_four_native_slots_and_one_failed_action_are_distinct(sample):
    values, paths = sample
    preview = video_reference_control_report(request=values["request"])
    assert [x["native_path"] for x in preview["references"]] == [f"materials[{i}]" for i in range(4)]
    report = _compare(values, paths)
    assert report["mapping"] == report["evidence"] == "PASS"
    assert report["differences"] == []
    assert [r["asset_id"] for r in report["references"]] == CASES["F1"]["slots"]
    for item in report["references"]:
        i = item["index"]
        literal = "{{image:" + str(i) + "}}"
        assert item["markers"] == [dict(literal=literal, offset=values["expected_prompt"].index(literal),
                                       source="NOT_EVALUATED")]
    assert report["approval"] == report["quality"] == "NOT_EVALUATED"
    assert (CASES["F1"]["action"], CASES["F1"]["exit"]) == ("FAIL", "PASS")


@pytest.mark.parametrize("fault", CASES["faults"], ids=lambda f: f["case"])
def test_injected_fault_has_an_exact_first_difference(sample, fault):
    values, paths = sample
    rows = values["materials"]
    match fault["case"]:
        case "swap":
            rows[1], rows[2] = dict(rows[2], index=1), dict(rows[1], index=2)
        case "replace_in_place":
            paths["right"].write_bytes(paths["left"].read_bytes())
        case "missing_image":
            paths["right"].unlink()
        case "missing_slot":
            rows.pop()
        case "extra_slot":
            rows.append(dict(rows[0], index=4))
        case "marker_swap":
            values["expected_prompt"] = values["expected_prompt"].replace("image:1", "image:x").replace(
                "image:2", "image:1").replace("image:x", "image:2")
    report = _compare(values, paths)
    assert report["mapping"] == "FAIL"
    first = report["differences"][0]
    assert (first["index"], first["field"]) == (fault["slot"], fault["field"])
    assert first["expected"] != first["actual"]


@pytest.mark.parametrize("field", ["expected_prompt", "expected_inputs", "materials"])
def test_absent_comparison_evidence_is_not_a_pass(sample, field):
    values, paths = sample
    values[field] = None
    result = _compare(values, paths)
    assert result["mapping"] == result["evidence"] == "NOT_EVALUATED"


def test_native_media_order_and_repeated_markers(sample):
    values, _ = sample
    video = VideoMediaReferenceBinding(kind="video", role="reference_video", asset_id="motion",
        asset_sha256="c" * 64, mime_type="video/mp4", duration_millis=2000, size_bytes=100,
        width=720, height=1280, fps=24)
    audio = VideoMediaReferenceBinding(kind="audio", role="reference_audio", asset_id="voice",
        asset_sha256="d" * 64, mime_type="audio/wav", duration_millis=2000, size_bytes=100)
    request = _resolve("{{video:2}} {{image:0}} {{audio:1}} {{image:0}}",
                       values["request"].image_bindings[:1], (video, audio))
    refs = video_reference_control_report(request=request)["references"]
    assert [(r["kind"], r["native_index"]) for r in refs] == [("image", 0), ("audio", 1), ("video", 2)]
    with pytest.raises(ValueError, match="Mixed-media"):
        _compare({**values, "request": request}, {})
    assert [m["offset"] for m in refs[0]["markers"]] == [request.prompt_text.index("{{image:0}}"),
                                         request.prompt_text.rindex("{{image:0}}")]


def test_f2_five_unowned_duties_are_not_repaired_by_three_available_images():
    from ai_video.planning import AssetRole
    from ai_video.production.reference_strategy import select_reference_inputs
    from tests.fixtures.planning_factory import make_available_asset
    from test_reference_planning import intent

    case = CASES["F2"]
    anchors = [dict(anchor_id=f"need-{i}", role="identity", owner_id=owner, purpose="人物归属")
               for i, owner in enumerate(case["missing_owners"])]
    available = tuple(make_available_asset(role=AssetRole.CHARACTER_REFERENCE, asset_id=name,
        canonical_owner_id=None) for name in case["assets"])
    selected, gaps, bindings = select_reference_inputs(intent(anchors=anchors), available)
    assert gaps == tuple(f"MISSING_REFERENCE:need-{i}" for i in range(5))
    assert not selected and not bindings


def test_f3_only_the_selected_endpoint_is_direct_input():
    from ai_video.planning import AssetRole
    from ai_video.production.reference_strategy import select_reference_inputs
    from tests.fixtures.planning_factory import make_available_asset
    from test_reference_planning import event, intent

    case = CASES["F3"]
    parents = {name for row in case["prepared_from"].values() for name in row}
    # An upstream face reference is available for review, never an implicit endpoint.
    assets = [make_available_asset(asset_id=name, role=AssetRole.SCENE_REFERENCE)
              for name in sorted(parents)]
    assets.append(make_available_asset(asset_id="first", role=AssetRole.APPROVED_KEYFRAME))
    opening = event("opening", "composition", phase="start", control="endpoint")
    directed = intent(events=(opening, event("study", "composition", control="review_only")),
                      selections=(dict(need_id="opening", asset_id="first"),))
    selected, gaps, bindings = select_reference_inputs(directed, assets)
    assert not gaps and bindings == (("opening", "first"),)
    assert [a.asset_id for a in selected] == case["direct"]
    assert select_reference_inputs(directed, assets[:-1])[1] == ("MISSING_REFERENCE:opening",)


@pytest.mark.parametrize("damage", ["none", "replace", "missing", "prompt", "truncate", "swap"])
def test_offline_board_uses_only_verified_snapshots(sample, damage):
    from scripts.jimeng_replay_board import render_board

    values, paths = sample
    report = _compare(values, paths)
    report.update(shot_id="S13", source="sanitized_reconstruction", title="<b>no HTML</b>",
                  adapter={"prompt": values["expected_prompt"]})
    if damage == "prompt":
        report["adapter"]["prompt"] += "<b>modified</b>"
    if damage == "truncate":
        report["references"].pop()
    if damage == "swap":
        first, second = report["references"][:2]
        for key in ("asset_id", "sha256", "size_bytes"):
            first[key], second[key] = second[key], first[key]
    images = {name: path.read_bytes() for name, path in paths.items()}
    if damage == "replace":
        images["right"] = images["left"]
    if damage == "missing":
        del images["right"]
    page = render_board(report, images)
    assert "只读 · 不可提交" in page and "default-src 'none'" in page
    assert "&lt;b&gt;no HTML&lt;/b&gt;" in page
    assert page.count("data:image/png;base64,") == (4 if damage in {"none", "prompt", "swap"} else 3)
    assert ('class="ok">通过' in page) == (damage == "none")
    assert ("缺图或内容不符" in page) == (damage in {"missing", "replace"})
    assert ("正文或槽位与对照结果不一致" in page) == (damage in {"prompt", "truncate", "swap"})


@pytest.mark.parametrize("field", ["expected_inputs", "materials"])
def test_an_unidentified_extra_slot_never_disappears(sample, field):
    values, paths = sample
    values[field].append({"asset_id": None})
    result = _compare(values, paths)
    assert result["mapping"] == "FAIL" and result["differences"][0]["index"] == 4


def test_board_highlights_every_exact_spelling_at_its_compiled_offset(sample):
    from scripts.jimeng_replay_board import render_board

    values, paths = sample
    prompt = "🚇 {{image:00}} " + values["expected_prompt"]
    values.update(expected_prompt=prompt, request=_resolve(prompt, values["request"].image_bindings))
    report = _compare(values, paths)
    report.update(shot_id="S13", source="sanitized_reconstruction", adapter={"prompt": prompt})
    page = render_board(report, {k: p.read_bytes() for k, p in paths.items()})
    assert '<mark data-slot="0">{{image:00}}</mark>' in page
    assert '<mark data-slot="0">{{image:0}}</mark>' in page


def test_candidate_board_projects_the_runtime_without_creating_approval(tmp_path, monkeypatch):
    from ai_video.production import preview_approval
    from scripts.jimeng_replay_board import render_candidate_board
    from test_jimeng_preview_content import _display, _snapshot
    from test_jimeng_unapproved_candidate import _files

    canvas, runtime, preview = _snapshot(tmp_path)
    originals = _display(canvas)
    before = _files(tmp_path)

    def forbidden(*args, **kwargs):
        pytest.fail("read-only candidate attempted approval or submission")

    monkeypatch.setattr(preview_approval, "approval_from_preview", forbidden)
    monkeypatch.setattr(runtime.provider, "submit", forbidden)
    page = render_candidate_board(preview, originals)
    assert before == _files(tmp_path) and runtime.reference_preview() == preview
    assert "未提交" in page and "只读 · 不可提交" in page and "default-src 'none'" in page
    assert "class=\"ok\"" not in page and "<form" not in page and "fetch(" not in page
    content = preview["content"]
    for key in ("model", "profile_version", "compiler", "version", "mode"):
        assert content["provider"][key] in page
    assert all(s in page for s in (preview["content_sha256"], content["prompt_sha256"],
        "16:9", "720p", "4 秒", "原生声音", "路灯依次点亮", "作者", "适配器"))
    assert page.count('data:image/png;base64,') == len(originals)
    for i, row in enumerate(content["materials"]):
        assert row["asset_sha256"] in page and row["native_path"] in page
        for duty in row["duties"]:
            assert duty["purpose"] in page and duty["role"] in page
        for marker in row["markers"]:
            assert f'<mark data-slot="{i}">{marker["literal"]}</mark>' in page


def test_candidate_board_keeps_all_context_images_outside_the_native_slots(tmp_path):
    from ai_video.production.hashing import canonical_sha256
    from scripts.jimeng_replay_board import render_candidate_board
    from test_jimeng_preview_content import _display, _snapshot

    canvas, _, preview = _snapshot(tmp_path)
    originals = _display(canvas)
    content = preview["content"]
    additional = []
    for n in range(35):
        key = f"review-{n}"
        stage = ("preparation", "review_only", "not_selected")[n % 3]
        raw = _p7_png(8, 8, rgba=bytes([n, 10, 20, 255]))
        digest = hashlib.sha256(raw).hexdigest()
        additional.append(dict(asset_id=key, sha256=digest, stage=stage,
                               purpose=f"参考<{n}>", position=f"阶段{n}"))
        content["display"].append(dict(asset_id=key, display_sha256=digest, source_sha256=digest,
                                        role=stage, path=f"assets/files/{digest}.png"))
        originals.append((key, raw))
    content["authored"]["context"]["preview_context"] = additional
    preview["content_sha256"] = canonical_sha256(content)
    page = render_candidate_board(preview, originals)
    assert page.count("data:image/png;base64,") == 39
    offsets = [page.index(f'id="img-{i}"') for i in range(len(originals))]
    assert offsets == sorted(offsets)
    assert "参考&lt;34&gt;" in page and "阶段34" in page and "参考<34>" not in page
    assert all(label in page for label in ("制图来源", "仅供审阅", "未选"))
    assert page.count('<mark data-slot=') == 5 and "materials[4]" not in page
    with pytest.raises(ValueError):
        render_candidate_board(preview, originals[:-1])
    additional[-1]["stage"] = "preparation"
    preview["content_sha256"] = canonical_sha256(content)
    with pytest.raises(ValueError):
        render_candidate_board(preview, originals)


@pytest.mark.parametrize("damage", ["missing", "wrong", "swap", "extra", "digest", "bad_marker", "corrupt"])
def test_candidate_board_rejects_unverified_materials(tmp_path, damage):
    from ai_video.production.hashing import canonical_sha256
    from scripts.jimeng_replay_board import render_candidate_board
    from test_jimeng_preview_content import _display, _snapshot

    canvas, _, preview = _snapshot(tmp_path)
    content = preview["content"]
    images = _display(canvas)
    if damage == "missing":
        images.pop()
    if damage == "wrong":
        images[-1] = (images[-1][0], images[0][1])
    if damage == "swap":
        images.reverse()
    if damage == "extra":
        images.append(images[0])
    if damage == "digest":
        content["provider"]["mode"] += "-tampered"
    if damage == "bad_marker":
        content["materials"][-1]["markers"][-1]["offset"] += 1
        preview["content_sha256"] = canonical_sha256(content)
    if damage == "corrupt":
        key, raw = images[-1]
        images[-1] = (key, raw[:8] + bytes(len(raw) - 8))
        digest = hashlib.sha256(images[-1][1]).hexdigest()
        content["materials"][-1]["asset_sha256"] = digest
        content["display"][-1].update(display_sha256=digest, source_sha256=digest)
        preview["content_sha256"] = canonical_sha256(content)
    with pytest.raises(ValueError):
        render_candidate_board(preview, images)


def test_candidate_board_shows_only_the_shot_pinned_edition(tmp_path):
    from scripts.jimeng_replay_board import render_candidate_board
    from test_jimeng_preview_content import _display, _snapshot
    from test_reference_editions import _edition, _json, _select

    canvas, runtime, _ = _snapshot(tmp_path)
    registry = canvas._load().registry
    chosen = _edition(registry, "road", 3, [("晴天", "正面", "bridge"), ("夜间", "侧面", "road")], kind="scene")
    newer = _edition(registry, "road", 4, [("新版", "正面", "sky")], kind="scene")
    canvas.direction["reference_editions"] = _json([chosen, newer])
    canvas.direction["shots"][0]["reference_choices"] = [_select(chosen, 1, "环境<定调>")]
    canvas.revise_authoring(attempt_id="pinned-road")
    preview = canvas.reference_preview(limits=runtime.configuration.execution_limits)
    page = render_candidate_board(preview, _display(canvas))
    assert all(text in page for text in (
        "本镜锁定版本", "rail / road", "版本 v3", "形态 夜间", "视角 侧面", "用途 环境&lt;定调&gt;",
        chosen.content_hash, preview["content_sha256"]))
    assert "环境<定调>" not in page and newer.content_hash not in page and "版本 v4" not in page
    assert page.count('data:image/png;base64,') == 4
