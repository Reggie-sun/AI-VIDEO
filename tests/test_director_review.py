"""Offline diagnostics bind the local files, never authorize or accept them."""

from hashlib import sha256
import json

import numpy as np
import pytest

from scripts import director_review as review
from tests.test_director_preflight import draft


def example(tmp_path, monkeypatch):
    direction = tmp_path / "direction.json"
    movie = tmp_path / "local.mp4"
    packet = tmp_path / "analysis.json"
    direction.write_text(json.dumps(draft()))
    movie.write_bytes(b"local media identity fixture")
    data = {
        "kind": "director-review/1",
        "occurrence_id": "a",
        "draft_sha256": sha256(direction.read_bytes()).hexdigest(),
        "media_sha256": sha256(movie.read_bytes()).hexdigest(),
        "measure_audio": True,
        "timing": {
            "events": {"reaction": [1, 1.2]},
            "audio": {"cue": {"window_s": [1.5, 2.5]}},
            "constraints": [
                dict(
                    id="order",
                    kind="order",
                    start="cue",
                    end="reaction",
                    basis="author",
                ),
                dict(
                    id="sound",
                    kind="audible_count",
                    event="cue",
                    expected=1,
                    basis="author",
                ),
            ],
        },
    }
    monkeypatch.setattr(
        review, "_local_media", lambda path, *, peaks: (4, True, [1.7, 2.0, 3.1])
    )
    return (direction, movie, packet), data


def test_review_is_read_only_and_peaks_do_not_count_as_confirmed_sounds(
    tmp_path, monkeypatch, capsys
):
    args, data = example(tmp_path, monkeypatch)
    args[-1].write_text(json.dumps(data))
    before = [p.read_bytes() for p in args]
    assert review.main(list(map(str, args))) == 1
    result = json.loads(capsys.readouterr().out)
    assert not result["can_submit"] and result["actual_quality"] == "NOT_EVALUATED"
    assert [f["code"] for f in result["findings"]] == [
        "PROXY_ORDER_REVIEW",
        "TRANSIENT_EXCESS_REVIEW",
    ]
    assert result["findings"][1]["transients_s"] == [1.7, 2.0]
    assert result["findings"][1]["heard_count"] is None
    assert before == [p.read_bytes() for p in args]
    assert set(tmp_path.iterdir()) == set(args)


@pytest.mark.parametrize(
    "field",
    ["draft_sha256", "media_sha256", "occurrence_id", "extra", "window", "timing"],
)
def test_wrong_inputs_cannot_produce_clear_review(tmp_path, monkeypatch, capsys, field):
    args, data = example(tmp_path, monkeypatch)
    if field == "window":
        data["timing"]["audio"]["cue"]["window_s"] = [1.5, 4.1]
    elif field == "timing":
        data["timing"]["events"]["reaction"] = [1, 5]
    else:
        data[field] = "0" * 64
    args[-1].write_text(json.dumps(data))
    assert review.main(list(map(str, args))) == 2
    assert not json.loads(capsys.readouterr().err)["can_submit"]


def test_no_implicit_camera_override_and_unknown_coverage(tmp_path, monkeypatch):
    args, data = example(tmp_path, monkeypatch)
    del data["timing"], data["measure_audio"]
    data["camera"] = dict(
        static_near="desk",
        static_far="wall",
        min_points=3,
        max_error_px=2,
        tolerance_px=4,
        traces=[{"t": 0.2}],
    )
    args[-1].write_text(json.dumps(data))
    result = review.inspect_shot(*args)
    assert result["camera"]["status"] == "NOT_EVALUATED"
    assert result["findings"][0]["code"] == "CAMERA_NOT_EVALUATED"
    data["camera"]["movement_kind"] = "truck_right"
    args[-1].write_text(json.dumps(data))
    with pytest.raises(ValueError, match="intent"):
        review.inspect_shot(*args)


def test_transients_are_derived_from_decoded_samples():
    audio = np.zeros(24000, dtype="<f4")
    assert review._transients(audio.tobytes()) == []
    audio[[2400, 2430, 14400]] = 0.7
    times = review._transients(audio.tobytes())
    assert len(times) == 2
    assert times == pytest.approx([0.1, 0.6], abs=0.011)
    with pytest.raises(ValueError):
        review._transients(b"")


def test_rejects_media_replaced_during_analysis(tmp_path, monkeypatch):
    args, data = example(tmp_path, monkeypatch)
    args[-1].write_text(json.dumps(data))

    def replaced(path, *, peaks):
        path.write_bytes(b"different")
        return (4, True, [])

    monkeypatch.setattr(review, "_local_media", replaced)
    with pytest.raises(ValueError, match="changed"):
        review.inspect_shot(*args)


def test_no_warnings_is_not_acceptance(tmp_path, monkeypatch):
    args, data = example(tmp_path, monkeypatch)
    data["timing"]["events"]["reaction"] = [2.4, 2.5]
    data["timing"]["audio"]["cue"]["heard_s"] = [1.9]
    args[-1].write_text(json.dumps(data))
    report = review.inspect_shot(*args)
    assert report["findings"] == []
    assert not report["can_submit"] and report["actual_quality"] == "NOT_EVALUATED"
