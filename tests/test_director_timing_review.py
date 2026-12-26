"""One-shot timing diagnostics consume explicit evidence without changing QA."""

from copy import deepcopy

import pytest

from ai_video.production.director_timing_review import review_timing


ORDER = dict(id="react", basis="author", kind="order", start="cue", end="look")
COUNT = dict(id="single", basis="author", kind="audible_count", event="cue", expected=1)
HOLD = dict(id="wait", basis="author", kind="duration", start="both", end="let-go")


def test_unquantified_beat_preserves_measurement_and_separate_review_limit():
    data = {
        "events": {"both": [1.2, 1.3], "let-go": [2.6, 2.7]},
        "constraints": [HOLD, dict(HOLD, id="pace", basis="review", max_s=1)],
    }
    before = deepcopy(data)
    authored, review = review_timing(data)["findings"]
    assert data == before
    assert authored["delta_s"] == review["delta_s"] == [1.3, 1.5]
    assert authored["status"] == "NOT_EVALUATED"
    assert authored["code"] == "UNQUANTIFIED_DURATION"
    assert review["basis"] == "review"
    assert review["status"] == "MISMATCH"
    assert review["code"] == "DURATION_OUT_OF_RANGE"


@pytest.mark.parametrize(
    "bounds, expected",
    [
        ({"min_s": 0.1, "max_s": 0.4}, "MATCH"),
        ({"min_s": 0.2}, "NOT_EVALUATED"),
        ({"max_s": 0.1}, "NOT_EVALUATED"),
        ({"max_s": 0.09}, "MISMATCH"),
        ({"min_s": 0.5}, "MISMATCH"),
    ],
)
def test_closed_duration_bounds_use_full_uncertainty(bounds, expected):
    data = {
        "events": {"both": [0.1, 0.2], "let-go": [0.3, 0.5]},
        "constraints": [dict(HOLD, **bounds)],
    }
    (check,) = review_timing(data)["checks"]
    assert check["delta_s"] == [0.1, 0.4]
    assert check["status"] == expected


@pytest.mark.parametrize(
    "look, expected",
    [
        ([2.1, 3], "MATCH"),
        ([2, 3], "NOT_EVALUATED"),
        ([0, 3], "NOT_EVALUATED"),
        ([0, 0.9], "MISMATCH"),
    ],
)
def test_strict_order_requires_definite_precedence(look, expected):
    data = {"events": {"cue": [1, 2], "look": look}, "constraints": [ORDER]}
    assert review_timing(data)["checks"][0]["status"] == expected


def test_peaks_in_event_window_trigger_review_without_establishing_heard_count():
    data = {
        "events": {"look": [4.1, 4.17]},
        "audio": {
            "cue": {
                "transients_s": [3.47, 4.74, 4.92, 5.02, 5.6],
                "window_s": [4.74, 5.02],
            }
        },
        "constraints": [ORDER, COUNT],
    }
    order, count = review_timing(data)["findings"]
    assert order["status"] == count["status"] == "NOT_EVALUATED"
    assert order["code"] == "PROXY_ORDER_REVIEW"
    assert order["proxy_delta_s"] == [-0.64, -0.57]
    assert count["code"] == "TRANSIENT_EXCESS_REVIEW"
    assert count["heard_count"] is None
    assert count["transients_s"] == [4.74, 4.92, 5.02]

    data["audio"]["cue"]["heard_s"] = [4.74, 4.92, 5.02]
    order, count = review_timing(data)["findings"]
    assert order["status"] == count["status"] == "MISMATCH"
    assert order["code"] == "ORDER_VIOLATION"
    assert order["delta_s"] == [-0.64, -0.57]
    assert count["code"] == "AUDIBLE_COUNT_MISMATCH"
    assert count["heard_count"] == 3


def test_one_audible_contact_can_have_multiple_peaks_and_follow_visual_contact():
    data = {
        "events": {"touch": [1.8, 1.9], "look": [2.1, 2.3]},
        "audio": {"cue": {"heard_s": [2], "transients_s": [1.7, 2, 2.1]}},
        "constraints": [dict(HOLD, start="touch", end="cue", max_s=0.2), ORDER, COUNT],
    }
    report = review_timing(data)
    assert report["findings"] == []
    assert [c["status"] for c in report["checks"]] == ["MATCH"] * 3


def test_missing_evidence_and_confirmed_silence_are_distinct():
    data = {"constraints": [ORDER, COUNT]}
    order, count = review_timing(data)["findings"]
    assert order["missing"] == ["cue", "look"]
    assert order["status"] == count["status"] == "NOT_EVALUATED"
    data["audio"] = {"cue": {"heard_s": [], "transients_s": [1]}}
    order, count = review_timing(data)["findings"]
    assert order["status"] == "NOT_EVALUATED"
    assert count["status"] == "MISMATCH" and count["heard_count"] == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"constraints": []},
        {"constraints": [ORDER, ORDER]},
        {"constraints": [dict(ORDER, basis="implied")]},
        {"constraints": [dict(ORDER, end="cue")]},
        {"constraints": [dict(ORDER, max_s=1)]},
        {"constraints": [dict(HOLD, min_s=1, max_s=0)]},
        {"constraints": [dict(COUNT, expected=True)]},
        {"events": {" ": [0, 1]}},
        {"events": {"cue": [1, 0]}},
        {"events": {"cue": [0, "1"]}},
        {"events": {"cue": [0, float("inf")]}},
        {"events": {"cue": [0, 1]}, "audio": {"cue": {}}},
        {"audio": {"cue": {"heard_s": [True]}}},
        {"audio": {"cue": {"heard_s": [1, 1]}}},
        {"audio": {"cue": {"heard_s": [1], "window_s": [0, 0.9]}}},
        {"audio": {"cue": {"transients_s": [2, 1]}}},
        {"audio": {"cue": {"transients_s": [float("nan")]}}},
        {"audio": {"cue": {"transients_s": [-1]}}},
        {"audio": {"cue": {"count": 1}}},
    ],
)
def test_invalid_timing_does_not_produce_a_result(changes):
    with pytest.raises(ValueError):
        review_timing({"constraints": [ORDER], **changes})
