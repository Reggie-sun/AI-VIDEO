from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from html import escape
import re

import pytest

from scripts.asset_preparation_board import render_board


_PNG = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1"
    "HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


@pytest.fixture
def data():
    chosen = dict(
        label="车头", src=_PNG, source="vision", faces=["front", "left"],
        confidence=0.975, selected=True, details=["编号 001-A", "前灯"],
    )
    other = dict(
        label="侧后", src=_PNG, source="blender", faces=["rear"],
        confidence=1, selected=False, details=[],
    )
    return {
        "title": "资产准备",
        "cases": [
            dict(name="车辆", required_faces=["front", "rear"], gaps=["rear"],
                 summary="需补尾灯细节", images=[chosen, other]),
            dict(name="场景", required_faces=[], gaps=[], summary="", images=[]),
        ],
    }


def test_render_is_pure_and_preserves_upstream_gaps_even_when_candidate_shows_face(data):
    original = deepcopy(data)
    html = render_board(data)
    assert data == original
    assert render_board(data) == html
    assert html.count(_PNG) == 2
    assert '<a href="#case-2">' in html and '<section id="case-2"' in html
    assert "图像识别" in html and "Blender 几何投影" in html
    assert "正面、左侧面" in html and "置信度 0.975" in html
    assert "编号 001-A" in html and "需补尾灯细节" in html
    assert "已选用 <b>1</b> / 2 张" in html and "未选用" in html
    assert '<b>正面</b><span>已覆盖</span>' in html
    assert '<b>背面</b><span>需补图</span>' in html
    assert '<b>左侧面</b><span>未要求</span>' in html
    assert "暂无参考图" in html and "未指定所需视角" in html
    assert "不能证明" in html


def test_empty_and_single_case_are_readable_without_switching(data):
    assert "暂无案例" in render_board({"title": "空", "cases": []})
    data["cases"].pop()
    case = data["cases"][0]
    case["gaps"] = []
    case["required_faces"] = ["front"]
    case["images"][1].update(faces=[], confidence=0)
    html = render_board(data)
    assert "<nav" not in html
    assert "未识别到可见面" in html and "本次未列出缺口" in html


def test_text_is_inert_including_caption_and_inline_blocks_are_hash_pinned(data):
    payload = '"></title><script>alert(0)</script><img src=x onerror="alert(1)">'
    data["title"] = payload
    case = data["cases"][0]
    case.update(name=payload, summary=payload)
    case["images"][0].update(label=payload, details=[payload])
    html = render_board(data)
    assert payload not in html and html.count(escape(payload)) >= 7
    assert "innerHTML" not in html
    assert "default-src 'none'; img-src data:;" in html
    assert "base-uri 'none'; form-action 'none'" in html
    assert "unsafe-inline" not in html
    for tag in ("style", "script"):
        block, = re.findall(f"<{tag}>(.*?)</{tag}>", html, flags=re.S)
        assert payload not in block and escape(payload) not in block
        digest = b64encode(sha256(block.encode()).digest()).decode("ascii")
        assert f"{tag}-src 'sha256-{digest}'" in html


@pytest.mark.parametrize("src", [
    "file:///etc/hosts", "../picture.png", "https://example.org/x.png", "//example.org/a",
    "javascript:alert(1)", "data:image/svg+xml;base64,PHN2Zy8+", "data:image/png;base64,PHN2Zy8+",
    _PNG + '" onload="alert(1)', _PNG[:38], None,
])
def test_rejects_non_embedded_or_unreadable_sources(data, src):
    data["cases"][0]["images"][0]["src"] = src
    with pytest.raises(ValueError):
        render_board(data)


@pytest.mark.parametrize(("field", "value"), [
    ("selected", "false"), ("selected", 1), ("confidence", True),
    ("confidence", -0.1), ("confidence", float("nan")), ("confidence", 1.4),
    ("source", "unknown"), ("faces", ["diagonal"]), ("faces", "front"),
])
def test_invalid_image_metadata_cannot_turn_into_display_claims(data, field, value):
    data["cases"][0]["images"][0][field] = value
    with pytest.raises(ValueError):
        render_board(data)


def test_rejects_conflicting_coverage(data):
    data["cases"][0]["gaps"] = ["bottom"]
    with pytest.raises(ValueError):
        render_board(data)
