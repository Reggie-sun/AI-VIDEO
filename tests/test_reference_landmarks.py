"""Independent, in-memory source and target images exercise the public matcher."""

import hashlib
import io
import json
import sys

import numpy as np
import pytest

from ai_video.errors import AiVideoError, ErrorCode
from scripts.reference_landmarks import match_reference_landmarks

Image = pytest.importorskip("PIL.Image")


def _png(image, **kwargs):
    stream = io.BytesIO()
    image.save(stream, format="PNG", **kwargs)
    return stream.getvalue()


def _texture(size=(32, 24), seed=7):
    return Image.fromarray(
        np.random.default_rng(seed).integers(40, 190, size[::-1], dtype=np.uint8)
    )


def _source():
    image = Image.new("L", (120, 80), 24)
    image.paste(_texture(), (16, 24))
    return _png(image)


_BOX = [16, 24, 48, 48]


def test_existing_resized_audit_box_locates_shifted_rescaled_brighter_still():
    source = _source()
    # The target landmark has moved independently of the source ROI.
    still = Image.new("L", (240, 160), 50)
    patch = _texture().resize((66, 49), Image.Resampling.LANCZOS)
    still.paste(patch.point(lambda n: n + 25), (102, 66))
    image = _png(still)
    rois = {"gate": [8, 12, 24, 24]}
    before = json.dumps(rois)
    result = match_reference_landmarks(
        image, source=source, rois=rois, roi_size=[60, 40]
    )
    assert json.dumps(rois) == before
    assert result["status"] == "OBSERVED"
    assert result["image_sha256"] == hashlib.sha256(image).hexdigest()
    assert result["source_sha256"] == hashlib.sha256(source).hexdigest()
    assert (result["width_px"], result["height_px"]) == still.size
    assert (result["source_width_px"], result["source_height_px"]) == (120, 80)
    assert result["roi_size"] == [60, 40]
    item = result["matches"]["gate"]
    assert item["status"] == "visible"
    assert item["score"] > 0.99 and item["runner_up"] < 0.8
    assert item["scale"] == 1.03 and item["roi"] == rois["gate"]
    assert item["y"] == (66 + 49 / 2) / 160
    assert result["observations"] == {"gate": item["x"]} == {"gate": 135 / 240}
    json.dumps(result, allow_nan=False)


def test_odd_frame_includes_final_pixel_and_keeps_missing_labels_in_report():
    origin = Image.new("L", (117, 71))
    origin.paste(_texture(), (16, 24))
    target = Image.new("L", origin.size)
    target.paste(_texture(), (85, 47))
    rois = {"gate": _BOX, "flat": (75, 8, 95, 19), "tiny": (1, 0, 3, 2)}
    result = match_reference_landmarks(_png(target), source=_png(origin), rois=rois)
    assert result["status"] == "PARTIAL"
    assert result["observations"] == {"gate": 101 / 117}
    assert result["matches"]["gate"]["y"] == 59 / 71
    assert result["matches"]["flat"]["reason"] == "weak_texture"
    assert result["matches"]["tiny"]["reason"] == "insufficient_resolution"
    for key in ("flat", "tiny"):
        assert result["matches"][key]["status"] == "missing"
        assert result["matches"][key]["x"] is None


def test_repeated_target_even_at_different_scale_is_ambiguous():
    target = Image.new("L", (120, 80))
    target.paste(_texture(), (3, 8))
    target.paste(_texture().resize((35, 26), Image.Resampling.LANCZOS), (79, 41))
    result = match_reference_landmarks(
        _png(target), source=_source(), rois={"gate": _BOX}
    )
    assert result["status"] == "NOT_EVALUATED"
    assert result["observations"] == {}
    item = result["matches"]["gate"]
    assert item["status"] == "ambiguous" and item["reason"] == "competing_peaks"
    assert item["runner_up"] > 0.99
    assert item["x"] is item["y"] is None


@pytest.mark.parametrize("repeat", [False, True])
def test_reduced_search_does_not_prefer_the_copy_aligned_to_the_sampling_grid(repeat):
    origin = Image.new("L", (960, 480))
    target = Image.new("L", origin.size)
    patch = _texture((76, 50), seed=1)
    origin.paste(patch, (0, 0))
    target.paste(patch, (480, 240))
    if repeat:
        target.paste(patch, (581, 240))
    result = match_reference_landmarks(
        _png(target), source=_png(origin), rois={"gate": [0, 0, 76, 50]}
    )
    item = result["matches"]["gate"]
    if repeat:
        assert item["status"] == "ambiguous"
        assert not result["observations"]
    else:
        assert item["status"] == "visible"
        assert item["x"] == pytest.approx(518 / 960, abs=0.003)


def test_two_labels_cannot_reuse_one_target_peak():
    target = Image.new("L", (120, 80))
    target.paste(_texture(), (24, 42))
    result = match_reference_landmarks(
        _png(target), source=_source(), rois={"near": _BOX, "far": _BOX}
    )
    assert result["observations"] == {}
    for item in result["matches"].values():
        assert item["status"] == "ambiguous" and item["reason"] == "shared_peak"
        assert item["x"] is item["y"] is None


def test_normalize_exif_before_measuring_but_hash_original_bytes():
    target = Image.new("L", (120, 80))
    target.paste(_texture(), (55, 12))
    exif = Image.Exif()
    exif[274] = 6
    raw = _png(target.transpose(Image.Transpose.ROTATE_90), exif=exif)
    result = match_reference_landmarks(raw, source=_source(), rois={"gate": _BOX})
    assert result["image_sha256"] == hashlib.sha256(raw).hexdigest()
    assert (result["width_px"], result["height_px"]) == target.size
    assert result["observations"] == {"gate": 71 / 120}


def test_animation_is_not_a_single_still():
    frames = _png(_texture(), save_all=True, append_images=[_texture(seed=13)])
    with pytest.raises(AiVideoError) as exc:
        match_reference_landmarks(frames, source=_source(), rois={"gate": _BOX})
    assert exc.value.code == ErrorCode.IMAGE_ASSET_INVALID


@pytest.mark.parametrize("case", ["blank", "noise", "hidden", "wrap", "same"])
def test_no_invented_locations_for_unreliable_targets(case):
    target = Image.new("L", (120, 80), 24)
    if case == "noise":
        target = _texture(target.size, seed=139)
    elif case == "hidden":
        target.paste(_texture(), (37, 23))
        target.putalpha(0)
    elif case == "wrap":
        # A circular FFT match across the edges would be a false positive.
        target.paste(_texture(), (-16, 20))
        target.paste(_texture(), (104, 20))
    elif case == "same":
        target.paste(_texture(), (16, 24))
    image = _png(target, compress_level=0)
    assert image != _source()
    result = match_reference_landmarks(image, source=_source(), rois={"gate": _BOX})
    assert result["status"] == "NOT_EVALUATED" and not result["observations"]
    item = result["matches"]["gate"]
    assert item["status"] == "missing" and item["x"] is item["y"] is None
    if case == "same":
        assert item["reason"] == "same_as_template_source"
    json.dumps(result, allow_nan=False)


def test_single_edge_does_not_locate_a_point():
    origin = Image.new("L", (120, 80))
    origin.paste(230, box=(32, 0, 120, 80))
    result = match_reference_landmarks(
        _source(), source=_png(origin), rois={"rail": _BOX}
    )
    assert result["matches"]["rail"]["reason"] == "weak_texture"
    assert not result["observations"]


@pytest.mark.parametrize(
    "rois,size",
    [
        ({}, None),
        ({" ": _BOX}, None),
        ({"gate": [False, 0, 48, 48]}, None),
        ({"gate": [-1, 0, 15, 25]}, None),
        ({"gate": [0, 30, 18, 30]}, None),
        ({"gate": _BOX}, (0, 80)),
        ({"gate": _BOX}, (120, 47)),
        ({"gate": _BOX}, [120, 80.0]),
    ],
)
def test_invalid_audit_data_is_not_clipped_or_coerced(rois, size):
    with pytest.raises(AiVideoError) as exc:
        match_reference_landmarks(_source(), source=_source(), rois=rois, roi_size=size)
    assert exc.value.code == ErrorCode.REVIEW_EVIDENCE_INVALID


@pytest.mark.parametrize("bad", [b"", b"not-an-image", "not-bytes"])
def test_invalid_bytes_rejected_on_either_side(bad):
    for image, source in ((bad, _source()), (_source(), bad)):
        with pytest.raises(AiVideoError) as exc:
            match_reference_landmarks(image, source=source, rois={"gate": _BOX})
        assert exc.value.code == ErrorCode.IMAGE_ASSET_INVALID


def test_missing_optional_decoder_is_explicit(monkeypatch):
    data = _source()
    monkeypatch.setitem(sys.modules, "PIL", None)
    with pytest.raises(AiVideoError) as exc:
        match_reference_landmarks(data, source=data, rois={"gate": _BOX})
    assert exc.value.code == ErrorCode.CONFIG_INVALID
