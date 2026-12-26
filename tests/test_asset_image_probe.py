"""Exercise the public probe with a fake local HTTP connection and no live model."""

import base64
import hashlib
import io
import json
from unittest.mock import MagicMock

import pytest

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.asset_observation import AssetObservation
from scripts import asset_image_probe as probe

_ENDPOINT = "http://127.0.0.1:8080/v1/chat/completions"
_ARGS = dict(
    asset_id="private-asset", endpoint=_ENDPOINT, model="local", subject="邮车"
)
_VIEW = dict(
    target_visible=True,
    subject="邮车",
    faces=["rear", "right"],
    confidence=0.93,
    details=["后门编号 007-A", "右侧蓝条纹"],
)


def _reply(content=None, *, finish="stop", **fields):
    message = {"role": "assistant", "content": content or json.dumps(_VIEW), **fields}
    choice = {"message": message, "finish_reason": finish}
    return json.dumps({"choices": [choice]}).encode()


@pytest.fixture
def http(monkeypatch):
    connection = MagicMock()
    monkeypatch.setattr(probe, "HTTPConnection", connection)
    response = connection.return_value.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.headers.get_content_type.return_value = "application/json"
    response.getheader.return_value = None
    response.read.return_value = _reply()
    return connection, response


@pytest.fixture
def image(tmp_path, monkeypatch):
    # Keep all protocol tests runnable under the minimal dev install without Pillow.
    path = tmp_path / "private-front.png"
    path.write_bytes(b"image")
    monkeypatch.setattr(probe, "_pixels", lambda data: "data:image/png;base64,aW1hZ2U=")
    return path


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_request_uses_only_pixels_and_target_and_binds_original_bytes(
    tmp_path, http, fmt
):
    Image = pytest.importorskip("PIL.Image")
    connection, response = http
    path = tmp_path / f"private-front.{fmt.lower()}"
    exif = Image.Exif()
    exif[270] = path.name
    exif[274] = 6
    Image.new("RGB", (7, 5), "red").save(path, format=fmt, exif=exif)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    response.getheader.return_value = str(len(response.read.return_value))
    result = probe.probe_image(path, **_ARGS)
    assert result == dict(
        asset_id="private-asset",
        asset_sha256=digest,
        source="vision",
        subject="邮车",
        faces=["rear", "right"],
        confidence=0.93,
        details=["后门编号 007-A", "右侧蓝条纹"],
    )
    assert AssetObservation.model_validate(result).usable
    connection.assert_called_once_with("127.0.0.1", 8080, timeout=120)
    request = connection.return_value.request
    request.assert_called_once()
    assert request.call_args.args == ("POST", "/v1/chat/completions")
    assert request.call_args.kwargs["headers"] == {"Content-Type": "application/json"}
    body = request.call_args.kwargs["body"]
    assert b"private" not in body and digest.encode() not in body
    payload = json.loads(body)
    assert payload["model"] == "local"
    assert payload["response_format"]["type"] == "json_schema"
    schema = payload["response_format"]["json_schema"]["schema"]
    assert schema["properties"]["details"]["maxItems"] == 3
    target, picture = payload["messages"][1]["content"]
    assert json.loads(target["text"]) == {"target": "邮车"}
    prefix, data = picture["image_url"]["url"].split(",", 1)
    assert prefix == "data:image/png;base64"
    with Image.open(io.BytesIO(base64.b64decode(data, validate=True))) as sent:
        assert sent.size == (5, 7)
        assert not sent.getexif() and not sent.info


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://localhost:8080/v1/chat/completions",
        "http://127.1:8080/v1/chat/completions",
        "http://127.0.0.1@remote:8080/v1/chat/completions",
        "http://[::2]:8080/v1/chat/completions",
        "http://example.org:8080/v1/chat/completions",
        "http://127.0.0.1:8080/v1/models",
        _ENDPOINT.replace("8080", "0"),
        _ENDPOINT.replace("8080", "65536"),
        _ENDPOINT + "?q",
        _ENDPOINT + "#",
        _ENDPOINT + "\n",
    ],
)
def test_no_other_destination_before_reading_image(tmp_path, http, endpoint):
    with pytest.raises(AiVideoError) as failure:
        probe.probe_image(tmp_path / "missing.png", **{**_ARGS, "endpoint": endpoint})
    assert failure.value.code == ErrorCode.IMAGE_REQUEST_INVALID
    http[0].assert_not_called()


@pytest.mark.parametrize(
    "bad", [dict(asset_id="bad id"), dict(model=""), dict(subject=" ")]
)
def test_incomplete_input_does_not_post(image, http, bad):
    with pytest.raises(AiVideoError) as failure:
        probe.probe_image(image, **{**_ARGS, **bad})
    assert failure.value.code == ErrorCode.IMAGE_REQUEST_INVALID
    http[0].assert_not_called()


def test_low_confidence_retained_and_no_file_name_inference(image, http):
    connection, response = http
    endpoint = _ENDPOINT.replace("127.0.0.1", "[::1]")
    response.read.return_value = _reply(json.dumps({**_VIEW, "confidence": 0.11}))
    result = probe.probe_image(image, **{**_ARGS, "endpoint": endpoint})
    connection.assert_called_once_with("::1", 8080, timeout=120)
    assert result["faces"] == ["rear", "right"] and result["confidence"] == 0.11
    assert not AssetObservation.model_validate(result).usable


def test_unknown_faces_never_count_as_verified(image, http):
    http[1].read.return_value = _reply(json.dumps({**_VIEW, "faces": []}))
    result = probe.probe_image(image, **_ARGS)
    assert result["faces"] == []
    assert not AssetObservation.model_validate(result).usable


_TOP = dict(
    camera="above_top",
    coverage="broad_main_plane",
    surface="top",
    evidence="顶中央两道凸纹",
)


def _plane_result(image, http, view, check):
    connection, response = http
    first = _reply(json.dumps(view))
    response.read.side_effect = [first, _reply(json.dumps(check))]
    result = probe.probe_image(image, **_ARGS)
    assert connection.call_count == 2
    request, verification = connection.return_value.request.call_args_list
    messages = json.loads(verification.kwargs["body"])["messages"]
    assert len(messages) == 2
    assert messages[1] == json.loads(request.kwargs["body"])["messages"][1]
    assert messages[0] != json.loads(request.kwargs["body"])["messages"][0]
    return result


@pytest.mark.parametrize(
    "changes",
    [
        {"camera": "level_or_unclear"},
        {"camera": "below_base"},
        {"coverage": "accessory_only"},
        {"coverage": "edge_only"},
        {"coverage": "side_only"},
        {"coverage": "unclear"},
        {"surface": "none"},
        {"surface": "bottom"},
        {"evidence": ""},
        {"evidence": "未知"},
        {"evidence": "未知。"},
        {"evidence": " (Unknown) "},
        {"evidence": "…"},
    ],
)
def test_disputed_top_drops_only_that_face_and_its_evidence(image, http, changes):
    view = {
        **_VIEW,
        "faces": ["rear", "top", "right"],
        "confidence": 1.0,
        "details": ["后门编号 007-A", "行李侧边", "右侧蓝条纹"],
    }
    result = _plane_result(image, http, view, {**_TOP, **changes})
    assert result["faces"] == _VIEW["faces"]
    assert result["details"] == _VIEW["details"]
    assert AssetObservation.model_validate(result).usable


@pytest.mark.parametrize(
    "face, camera", [("top", "above_top"), ("bottom", "below_base")]
)
def test_confirmed_plane_records_direct_evidence(image, http, face, camera):
    view = {**_VIEW, "faces": [face], "details": ["首轮观察"]}
    check = {
        **_TOP,
        "surface": face,
        "camera": camera,
        "evidence": "主体平面近边两道凸纹",
    }
    result = _plane_result(image, http, view, check)
    assert result["faces"] == [face] and result["details"] == [check["evidence"]]
    assert AssetObservation.model_validate(result).usable


def test_wheels_do_not_support_a_bottom_view(image, http):
    view = {**_VIEW, "faces": ["bottom"], "details": ["轮胎和阴影"]}
    check = dict(
        camera="below_base", surface="bottom", coverage="side_only", evidence="轮胎"
    )
    result = _plane_result(image, http, view, check)
    assert result["faces"] == result["details"] == []
    assert (
        result["confidence"] == 0.0
        and not AssetObservation.model_validate(result).usable
    )


def test_disputed_plane_cannot_leak_unpaired_evidence(image, http):
    view = {**_VIEW, "faces": ["top", "rear"], "details": ["行李侧壁"]}
    result = _plane_result(image, http, view, {**_TOP, "coverage": "accessory_only"})
    assert result["faces"] == ["rear"] and result["details"] == []
    assert not AssetObservation.model_validate(result).usable


def test_only_independent_plane_evidence_survives_unpaired_details(image, http):
    view = {**_VIEW, "faces": ["top", "left"], "details": ["左侧贴花"]}
    http[1].read.side_effect = [_reply(json.dumps(view)), _reply(json.dumps(_TOP))]
    result = probe.probe_image(image, **_ARGS, verify_side=True)
    assert result["faces"] == ["top"]
    assert result["details"] == [_TOP["evidence"]]
    assert AssetObservation.model_validate(result).usable
    assert http[0].call_count == 2


@pytest.mark.parametrize(
    "heading, faces, details",
    [
        ("unclear", ["top", "rear"], [_TOP["evidence"], "后门编号 007-A"]),
        (
            "screen_left",
            ["top", "left", "rear"],
            [_TOP["evidence"], "左侧贴花", "后门编号 007-A"],
        ),
    ],
)
def test_paired_evidence_preserves_order_after_both_checks(
    image, http, heading, faces, details
):
    view = {
        **_VIEW,
        "faces": ["top", "left", "rear"],
        "details": ["未知", "左侧贴花", "后门编号 007-A"],
    }
    http[1].read.side_effect = [
        _reply(json.dumps(view)),
        _reply(json.dumps(_TOP)),
        _reply(json.dumps({"heading": heading})),
    ]
    result = probe.probe_image(image, **_ARGS, verify_side=True)
    assert result["faces"] == faces
    assert result["details"] == details
    assert AssetObservation.model_validate(result).usable
    assert http[0].call_count == 3


@pytest.mark.parametrize("details", [["后门编号 007-A"], ["后门", "侧门", "车牌"]])
def test_unpaired_details_do_not_establish_any_face(image, http, details):
    http[1].read.return_value = _reply(json.dumps({**_VIEW, "details": details}))
    result = probe.probe_image(image, **_ARGS)
    assert result["details"] == []
    assert not AssetObservation.model_validate(result).usable


@pytest.mark.parametrize("placeholder", ["未知。", "无", "N/A", "UNKNOWN", "---"])
def test_placeholder_does_not_discard_other_direct_evidence(image, http, placeholder):
    view = {**_VIEW, "details": ["后门编号 007-A", placeholder]}
    http[1].read.return_value = _reply(json.dumps(view))
    result = probe.probe_image(image, **_ARGS, verify_side=True)
    assert result["faces"] == ["rear"]
    assert result["details"] == ["后门编号 007-A"]
    assert AssetObservation.model_validate(result).usable
    assert http[0].call_count == 1


def test_no_placeholder_alone_can_establish_coverage(image, http):
    view = {**_VIEW, "faces": ["front"], "details": ["无法判断"]}
    http[1].read.return_value = _reply(json.dumps(view))
    result = probe.probe_image(image, **_ARGS)
    assert result["faces"] == result["details"] == []
    assert not AssetObservation.model_validate(result).usable


def test_low_confidence_top_never_triggers_another_call(image, http):
    view = {**_VIEW, "faces": ["top"], "details": ["首轮观察"], "confidence": 0.1}
    http[1].read.return_value = _reply(json.dumps(view))
    result = probe.probe_image(image, **_ARGS)
    assert not AssetObservation.model_validate(result).usable
    http[0].assert_called_once()


def test_check_timeout_is_unknown_and_never_retried(image, http):
    view = {**_VIEW, "faces": ["top"], "details": ["首轮观察"]}
    http[1].read.side_effect = [_reply(json.dumps(view)), TimeoutError()]
    with pytest.raises(AiVideoError) as failure:
        probe.probe_image(image, **_ARGS)
    assert failure.value.code == ErrorCode.IMAGE_PROVIDER_OUTCOME_UNKNOWN
    assert http[0].call_count == 2


def test_absent_target_retains_no_evidence(image, http):
    http[1].read.return_value = _reply(
        json.dumps({**_VIEW, "target_visible": False, "faces": []})
    )
    result = probe.probe_image(image, **_ARGS)
    assert result["subject"] == "unknown" and result["confidence"] == 0.0
    assert result["faces"] == result["details"] == []
    assert not AssetObservation.model_validate(result).usable


@pytest.mark.parametrize(
    "changes",
    [
        {"confidence": each}
        for each in (True, "0.9", -1, 1.01, float("nan"), float("inf"))
    ]
    + [
        {"faces": ["rear", "rear"]},
        {"faces": ["front", "rear"]},
        {"faces": ["left", "right"]},
        {"faces": ["top", "bottom"]},
        {"faces": ["back"]},
        {"target_visible": False},
        {"target_visible": 1},
        {"subject": " "},
        {"subject": "unknown"},
        {"subject": "未知。"},
        {"details": []},
        {"details": ["a", "b", "c", "d"]},
        {"details": ["\n"]},
        {"details": [4]},
        {"asset_sha256": "0" * 64},
    ],
)
def test_untrusted_model_fields_rejected(image, http, changes):
    http[1].read.return_value = _reply(json.dumps({**_VIEW, **changes}))
    with pytest.raises(AiVideoError) as failure:
        probe.probe_image(image, **_ARGS)
    assert failure.value.code == ErrorCode.OUTPUT_INVALID


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b'{"choices":[]}',
        b'{"choices":[null]}',
        _reply("private answer"),
        _reply('{"faces":[],' + json.dumps(_VIEW)[1:]),
        _reply(finish="length"),
        _reply(refusal="refused"),
        _reply(tool_calls=[{}]),
        _reply(role="user"),
    ],
)
def test_malformed_truncated_or_refused_completion_rejected(image, http, body):
    http[1].read.return_value = body
    with pytest.raises(AiVideoError) as failure:
        probe.probe_image(image, **_ARGS)
    assert failure.value.code == ErrorCode.OUTPUT_INVALID
    assert "private" not in str(failure.value)


@pytest.mark.parametrize(
    "failure", ["timeout", "redirect", "oversize", "truncated", "http_error"]
)
def test_single_request_never_follows_redirects_or_retries(image, http, failure):
    connection, response = http
    if failure == "timeout":
        response.read.side_effect = TimeoutError("private")
    elif failure == "oversize":
        response.read.return_value = b" " * 65536 + _reply()
    elif failure == "truncated":
        response.getheader.return_value = str(len(response.read.return_value) + 1)
    else:
        response.status = 307 if failure == "redirect" else 500
    with pytest.raises(AiVideoError) as error:
        probe.probe_image(image, **_ARGS)
    expected = (
        ErrorCode.IMAGE_PROVIDER_OUTCOME_UNKNOWN
        if failure == "timeout"
        else ErrorCode.IMAGE_PROVIDER_FAILED
    )
    assert error.value.code == expected and not error.value.retryable
    assert "private" not in str(error.value)
    connection.assert_called_once()
    connection.return_value.request.assert_called_once()
    connection.return_value.close.assert_called_once()


def test_not_an_image_or_unsafe_path_rejected_before_post(tmp_path, http):
    Image = pytest.importorskip("PIL.Image")
    path = tmp_path / "bad.png"
    path.write_bytes(b"not image data")
    valid = tmp_path / "good.png"
    Image.new("RGB", (4, 4), "red").save(valid)
    link = tmp_path / "link.png"
    link.symlink_to(valid)
    truncated = tmp_path / "truncated.png"
    truncated.write_bytes(valid.read_bytes()[:-10])
    animation = tmp_path / "frames.png"
    Image.new("RGB", (4, 4), "red").save(
        animation, save_all=True, append_images=[Image.new("RGB", (4, 4), "blue")]
    )
    for source in (path, link, truncated, animation, tmp_path / "credentials.txt"):
        with pytest.raises(AiVideoError) as failure:
            probe.probe_image(source, **_ARGS)
        assert failure.value.code == ErrorCode.IMAGE_ASSET_INVALID
    http[0].assert_not_called()


@pytest.mark.parametrize(
    "heading,retained",
    [("screen_left", False), ("screen_right", True), ("unclear", False)],
)
def test_direction_cross_check(http, image, heading, retained):
    connection, response = http
    response.read.side_effect = [_reply(), _reply(json.dumps({"heading": heading}))]
    result = probe.probe_image(image, **_ARGS, verify_side=True)
    assert result["faces"] == (["rear", "right"] if retained else ["rear"])
    assert result["details"] == (_VIEW["details"] if retained else ["后门编号 007-A"])
    assert connection.return_value.request.call_count == 2
