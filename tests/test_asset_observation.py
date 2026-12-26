"""Keep evidence attached to its original bytes through Shot serialization."""

import pytest
from pydantic import ValidationError
from ai_video.production.asset_observation import AssetObservation
from ai_video.production.subject_view_coverage import SubjectView
from tests.test_subject_view_coverage import orbit, study, tag

DATA = dict(
    asset_id="a",
    asset_sha256="1" * 64,
    source="vision",
    subject="truck",
    confidence=0.8,
    faces=["front", "right"],
    details=["headlights", "side door"],
)


@pytest.mark.parametrize(
    "changes",
    [
        dict(confidence=0.79),
        dict(details=[]),
        dict(subject="unknown"),
        dict(faces=[]),
        dict(faces=["left", "right"]),
        dict(faces=["top", "bottom"]),
        dict(faces=["front", "rear"]),
    ],
)
def test_abstain(changes):
    assert not AssetObservation(**{**DATA, **changes}).usable


@pytest.mark.parametrize(
    "changes",
    [
        dict(faces=["top", "top"]),
        dict(confidence=True),
        dict(confidence=float("nan")),
        dict(asset_sha256="g" * 64),
        dict(source="filename"),
        dict(faces=["back"]),
    ],
)
def test_invalid_record(changes):
    with pytest.raises(ValidationError):
        AssetObservation(**{**DATA, **changes})


@pytest.mark.parametrize(
    "bad",
    [
        dict(asset_id="b"),
        dict(confidence=0.2),
        dict(asset_sha256="2" * 64),
        dict(faces=["front"]),
    ],
)
def test_bound_selection(bad):
    item = tag("body", "a", "1" * 64, "front", "right")
    assert "observation" not in SubjectView(**item["subject_view"]).model_dump()
    item["subject_view"]["observation"] = DATA
    assert (
        study(orbit(2), selections=[item])
        .reference_planning.selections[0]
        .subject_view.observation.usable
    )
    item["subject_view"]["observation"] = {**DATA, **bad}
    with pytest.raises(ValidationError):
        study(orbit(2), selections=[item])
