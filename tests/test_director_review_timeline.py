import hashlib
import json
import os
import sys

import pytest

from ai_video.director_review_timeline import main, project_directory
from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.composition import timeline_fingerprint
from ai_video.production.composition_contracts import ResolvedAudioSpan
from ai_video.production.hashing import seal_artifact
from test_production_models import make_resolved_timeline


def _write_export(root, timeline, measured_audio=None):
    timeline = seal_artifact(timeline.model_copy(update={
        "composition_fingerprint": timeline_fingerprint(timeline),
    }))
    (root / "resolved-timeline.json").write_text(timeline.model_dump_json())
    media = root / "短剧.mp4"
    media.write_bytes(b"test payload whose identity and declared timing are under test")
    receipt = {
        "output": media.name,
        "sha256": hashlib.sha256(media.read_bytes()).hexdigest(),
        "bytes": media.stat().st_size,
        "timeline_frames": timeline.total_frames,
        "timeline_fingerprint": timeline.composition_fingerprint,
        "measured": {
            "width": timeline.delivery_profile.width, "height": timeline.delivery_profile.height,
            "fps_num": timeline.delivery_profile.fps, "fps_den": 1,
            "duration_frames": timeline.total_frames, "codec_name": "h264", "audio": measured_audio,
        },
    }
    (root / "render-receipt.json").write_text(json.dumps(receipt))
    return receipt


def _rejected(root):
    with pytest.raises(AiVideoError) as error:
        project_directory(root)
    assert error.value.code == ErrorCode.REVIEW_EVIDENCE_INVALID
    assert not error.value.retryable
    assert str(root) not in str(error.value)


def test_overlapping_visuals_and_piecewise_audio_keep_source_ranges(tmp_path):
    timeline = make_resolved_timeline()
    still = timeline.visual_spans[0]
    video = still.model_copy(update={
        "layer_id": "video", "shot_id": "turn", "asset_role": "primary_visual", "asset_id": "take",
        "asset_mime_type": "video/mp4", "start_frame": 24, "duration_frames": 24,
        "start_sample": 48_000, "duration_samples": 48_000,
        "trim_start_frame": 12, "trim_duration_frames": 36,
    })
    audio = ResolvedAudioSpan(
        track_id="native-video-audio::video", audio_kind="native_video",
        asset_id=video.asset_id, asset_sha256=video.asset_sha256,
        start_sample=48_000, duration_samples=48_000,
        source_start_sample=24_000, source_duration_samples=72_000,
        gain_millidb=0, fade_in_samples=0, fade_out_samples=0,
        native_audio_retime={
            "visual_layer_id": "video", "time_map_sha256": "a" * 64,
            "segments": [
                {"source_start_sample": 24_000, "source_duration_samples": 24_000,
                 "output_offset_sample": 0, "output_duration_samples": 12_000},
                {"source_start_sample": 48_000, "source_duration_samples": 48_000,
                 "output_offset_sample": 12_000, "output_duration_samples": 36_000},
            ],
        },
    )
    timeline = timeline.model_copy(update={"schema_version": "2.4", "visual_spans": (still, video),
                                           "audio_spans": (audio,)})
    receipt = _write_export(tmp_path, timeline, {
        "stream_count": 1, "codec_name": "aac", "sample_rate_hz": timeline.sample_rate,
        "channels": 2, "channel_layout": "stereo", "decoded_samples": 96_000,
        "encoder_priming_samples": 1024, "encoder_padding_samples": 0,
        "measurement_method": "test measurement",
    })
    result = project_directory(tmp_path)
    version = result["version"]
    assert result["mediaName"] == "短剧.mp4"
    assert version["timelineFingerprint"] == receipt["timeline_fingerprint"]
    assert version["baseSha256"] is None and version["audioMatch"] is None
    assert str(tmp_path) not in json.dumps(result)
    overlay, performance = version["visualSpans"]
    assert overlay["sourceStartFrame"] is None and overlay["sourceDurationFrames"] is None
    assert (performance["startFrame"], performance["endFrame"]) == (24, 48)
    assert (performance["sourceStartFrame"], performance["sourceDurationFrames"]) == (12, 36)
    before, after = version["audioSpans"]
    assert (before["startSample"], before["endSample"], before["sourceDurationSamples"]) == (48000, 60000, 24000)
    assert (after["startSample"], after["sourceStartSample"], after["endSample"]) == (60000, 48000, 96000)


@pytest.mark.parametrize(("key", "wrong"), [
    ("sha256", "0" * 64), ("timeline_fingerprint", "f" * 64), ("timeline_frames", 30),
    ("size_bytes", 999), ("bytes", True), ("output", "../other/短剧.mp4"),
    ("output", "/elsewhere/短剧.mp4"),
])
def test_refuses_disagreeing_or_uncontained_receipt(tmp_path, key, wrong):
    receipt = _write_export(tmp_path, make_resolved_timeline())
    receipt[key] = wrong
    (tmp_path / "render-receipt.json").write_text(json.dumps(receipt))
    _rejected(tmp_path)


@pytest.mark.parametrize("fault", ["seal", "resealed_wrong_fingerprint", "video_tampered", "measured_fps"])
def test_verifies_file_and_both_levels_of_timeline_identity(tmp_path, fault):
    receipt = _write_export(tmp_path, make_resolved_timeline())
    path = tmp_path / "resolved-timeline.json"
    data = json.loads(path.read_text())
    if fault == "video_tampered":
        media = tmp_path / receipt["output"]
        media.write_bytes(b"X" * media.stat().st_size)
    elif fault == "measured_fps":
        receipt["measured"]["fps_num"] += 1
        (tmp_path / "render-receipt.json").write_text(json.dumps(receipt))
    elif fault == "seal":
        data["timeline_id"] += "-tampered"
        path.write_text(json.dumps(data))
    else:
        model = make_resolved_timeline().model_copy(update={"composition_fingerprint": "a" * 64})
        path.write_text(seal_artifact(model).model_dump_json())
        receipt["timeline_fingerprint"] = model.composition_fingerprint
        (tmp_path / "render-receipt.json").write_text(json.dumps(receipt))
    _rejected(tmp_path)


@pytest.mark.parametrize("modification", [
    {"start_frame": 47}, {"start_sample": 1}, {"duration_samples": 95_999},
    {"shot_id": "/private/recording"}, {"asset_id": "bad\npath"},
])
def test_rejects_invalid_bounds_and_unsafe_labels_even_when_resealed(tmp_path, modification):
    timeline = make_resolved_timeline()
    bad = timeline.visual_spans[0].model_copy(update=modification)
    _write_export(tmp_path, timeline.model_copy(update={"visual_spans": (bad,)}))
    _rejected(tmp_path)


@pytest.mark.parametrize("name", ["短剧.mp4", "resolved-timeline.json", "render-receipt.json"])
@pytest.mark.parametrize("link_kind", ["symlink", "hardlink"])
def test_rejects_links_to_files_outside_selected_directory(tmp_path, name, link_kind):
    root = tmp_path / "selection"
    root.mkdir()
    _write_export(root, make_resolved_timeline())
    source = root / name
    moved = source.rename(tmp_path / name)
    if link_kind == "symlink":
        source.symlink_to(moved)
    else:
        os.link(moved, source)
    _rejected(root)


def test_cli_rejects_ambiguous_json_without_path_or_traceback(tmp_path, monkeypatch, capsys):
    _write_export(tmp_path, make_resolved_timeline())
    path = tmp_path / "render-receipt.json"
    path.write_text('{"output": "other.mp4", ' + path.read_text()[1:])
    monkeypatch.setattr(sys, "argv", ["director_review_timeline", "--directory", str(tmp_path)])
    assert main() == 2
    output = capsys.readouterr()
    assert not output.out
    assert json.loads(output.err) == {"error": "review_evidence_invalid", "retryable": False}
