"""Derive planned asset continuity from Shot declarations in composition order."""

from itertools import groupby
from operator import attrgetter
from typing import Annotated

from pydantic import Field, StringConstraints, model_validator

from ai_video.production.artifact_contracts import StrictModel

_Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")]
_Value = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
_Fields = Annotated[dict[_Id, _Value], Field(min_length=1)]
_Snapshot = dict[str, dict[str, str]]


class AssetChange(StrictModel):
    """One effect of an existing ReferenceEvent on a stable asset identifier."""

    event_id: _Id
    asset_id: _Id
    field: _Id
    before: _Value
    after: _Value


class AssetState(StrictModel):
    """First known facts and ordered event effects authored on one Shot.

    Fields are independent, e.g. costume on an actor, glow and held_by on
    a lamp. Use explicit values such as "off" or "unheld" to end a state.
    Omitted fields carry forward, including while the asset is off screen.
    """

    initial: dict[_Id, _Fields] = Field(default_factory=dict)
    changes: tuple[AssetChange, ...] = ()

    @model_validator(mode="after")
    def _contiguous_events(self):
        groups = [key for key, _ in groupby(self.changes, attrgetter("event_id"))]
        if len(groups) != len(set(groups)):
            raise ValueError("effects of one asset event must be grouped together")
        return self


def _snapshot(current: _Snapshot) -> _Snapshot:
    return {asset_id: fields.copy() for asset_id, fields in current.items()}


def _event_gaps(
    occurrence: str, current: _Snapshot, effects: tuple[AssetChange, ...]
) -> list[str]:
    gaps = []
    seen = set()
    for effect in effects:
        key = (effect.asset_id, effect.field)
        label = f"{occurrence}:{effect.asset_id}:{effect.field}:{effect.event_id}"
        prior = current.get(effect.asset_id, {}).get(effect.field)
        if key in seen:
            gaps.append(f"ASSET_STATE_DUPLICATE_EFFECT:{label}")
        elif prior is None:
            gaps.append(f"ASSET_STATE_MISSING_INITIAL:{label}")
        elif prior != effect.before:
            gaps.append(f"ASSET_STATE_BEFORE_MISMATCH:{label}")
        elif prior == effect.after:
            gaps.append(f"ASSET_STATE_UNCHANGED:{label}")
        seen.add(key)
    return gaps


def state_report(rows: list[tuple[str, AssetState | None]]) -> dict:
    """Fold occurrences supplied by the composition owner, without sorting.

    ReferencePlanningIntent owns event identity and order. Each event is
    applied atomically to the last consistent planned state. Snapshots are
    independent of the input and of any media acceptance evidence.
    """
    current: _Snapshot = {}
    shots = {}
    gaps = []
    for occurrence, state in rows:
        if occurrence in shots:
            raise ValueError(f"duplicate asset state occurrence: {occurrence}")
        if state is not None:
            for asset_id, fields in state.initial.items():
                known = current.setdefault(asset_id, {})
                for field, value in fields.items():
                    if known.setdefault(field, value) != value:
                        gaps.append(
                            f"ASSET_STATE_UNEXPLAINED_CHANGE:{occurrence}:{asset_id}:{field}"
                        )

        start = _snapshot(current)
        applied = []
        changes = state.changes if state is not None else ()
        for event_id, group in groupby(changes, attrgetter("event_id")):
            effects = tuple(group)
            issues = _event_gaps(occurrence, current, effects)
            if issues:
                gaps.extend(issues)
                continue
            for effect in effects:
                current[effect.asset_id][effect.field] = effect.after
            applied.append(event_id)
        shots[occurrence] = {
            "start": start,
            "end": _snapshot(current),
            "applied_event_ids": applied,
        }
    return {"gaps": gaps, "shots": shots}
