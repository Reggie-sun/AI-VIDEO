import hashlib
import json
from fractions import Fraction
from subprocess import CompletedProcess

import pytest

from scripts import export_director_shot_review as exporter
from test_production_strategy_salvage import make_persisted_salvage_fixture
from test_production_strategy_salvage_contracts import playback, review, take, window


@pytest.fixture
def source(tmp_path, monkeypatch):
    original = b"exact-source-fixture"
    digest = hashlib.sha256(original).hexdigest()
    original_take = take(
        asset_sha256=digest, size_bytes=len(original),
        playback=playback(source_sha256=digest, size_bytes=len(original)),
        protected_windows=(window(31, 47),),
    )
    raw_review = review(takes=(original_take,)).model_dump_json().encode("utf-8")
    receipt = tmp_path / "salvage.json"
    receipt.write_bytes(raw_review)
    media = tmp_path / "source.mp4"
    media.write_bytes(original)
    monkeypatch.setattr(exporter, "_probe_grid", lambda *_: (
        Fraction(24), tuple(Fraction(index, 24) for index in range(49)),
    ))
    return receipt, media, original, original_take


def test_exports_strict_take_with_original_proof_and_half_open_windows(source, tmp_path):
    receipt, media, original, original_take = source
    output = exporter.export_review(receipt, "take-1", media, tmp_path / "exported")
    manifest = json.loads((output / "take.shot-review.json").read_bytes())
    assert (output / "take.mp4").read_bytes() == original
    report = output / "review-source.json"
    assert report.read_bytes() == receipt.read_bytes()
    assert manifest["sources"][0]["sha256"] == hashlib.sha256(report.read_bytes()).hexdigest()
    assert manifest["media"] == {
        "sha256": original_take.asset_sha256, "fps": 24, "bytes": len(original),
        "totalFrames": 48, "durationMs": 2000,
    }
    assert manifest["shotId"] == "shot-1"
    assert {item["verdict"] for item in manifest["observations"]} == {"NOT_EVALUATED"}
    protected = next(item["window"] for item in manifest["windows"] if item["kind"] == "protected")
    assert protected == {"startMs": 1292, "endMs": 1958}
    assert "decisions" not in manifest


@pytest.mark.parametrize("reason", ["digest", "length", "grid", "unknown_take", "existing"])
def test_failed_export_does_not_publish_or_overwrite(reason, source, tmp_path, monkeypatch):
    receipt, media, original, _ = source
    output = tmp_path / "exported"
    take_id = "take-1"
    if reason == "digest":
        media.write_bytes(b"x" * len(original))
    elif reason == "length":
        media.write_bytes(original + b"x")
    elif reason == "grid":
        def unknown_grid(*_):
            raise ValueError("Unknown frame grid")

        monkeypatch.setattr(exporter, "_probe_grid", unknown_grid)
    elif reason == "unknown_take":
        take_id = "missing"
    elif reason == "existing":
        output.mkdir()
        (output / "existing").write_bytes(b"keep")
    with pytest.raises((ValueError, OSError)):
        exporter.export_review(receipt, take_id, media, output)
    if reason == "existing":
        assert list(output.iterdir()) == [output / "existing"]
        assert (output / "existing").read_bytes() == b"keep"
    else:
        assert not output.exists()
    assert not list(tmp_path.glob(".director-shot-*"))


def test_vfr_windows_follow_presentation_timestamps(tmp_path, monkeypatch):
    payload = {
        "streams": [{"avg_frame_rate": "20/1", "time_base": "1/1000",
                     "start_pts": 17, "duration_ts": 150}],
        "frames": [{"pts": pts} for pts in (17, 50, 110)],
    }
    monkeypatch.setattr(exporter.subprocess, "run", lambda *_, **__: CompletedProcess(
        [], 0, stdout=json.dumps(payload).encode(),
    ))
    fps, boundaries = exporter._probe_grid(tmp_path / "take.mp4", 3)
    assert fps == 20
    assert exporter._window(window(1, 2), boundaries) == {"startMs": 33, "endMs": 93}
    assert exporter._window(window(2, 3), boundaries) == {"startMs": 93, "endMs": 150}
    payload["frames"][0]["pts"] = 18
    with pytest.raises(ValueError, match="frame rate or decoded frame count"):
        exporter._probe_grid(tmp_path / "take.mp4", 3)


def test_reads_a_sealed_qa_policy_and_refuses_drift(tmp_path):
    _, _, loaded, _, expected_take, _ = make_persisted_salvage_fixture(tmp_path)
    payload = loaded.qa_policy.model_dump_json()
    selected, _ = exporter._select_take(payload.encode(), expected_take.take_id)
    assert selected == expected_take
    tampered = json.loads(payload)
    tampered["policy_id"] += "-changed"
    with pytest.raises(ValueError, match="QA policy seal"):
        exporter._select_take(json.dumps(tampered).encode(), expected_take.take_id)
