"""Check measured shot-local geometry and transfer order for reference planning."""

from decimal import Decimal
from math import hypot, isfinite
from typing import Annotated

from pydantic import Field, model_validator

from ai_video.production.artifact_contracts import StrictModel

_Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")]
_Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]
_Point = tuple[_Number, _Number, _Number]
_UNKNOWN = "NOT_EVALUATED"


class AssetInteraction(StrictModel):
    """One interaction with one object, measured in a shared world pose in metres.

    The surface point is the intended contact site. The hand point is the
    corresponding point on the actor's hand. Reach is measured from the shoulder
    to that site, with max_reach_m defined for the same part of the hand.

    For a handoff the actor receives the object. The signed measurement is
    giver release minus receiver stable grip, never time since first touch.
    """

    actor_id: _Id
    object_id: _Id
    surface_xyz_m: _Point | None = None
    hand_xyz_m: _Point | None = None
    contact_tolerance_m: Annotated[_Number, Field(ge=0)] | None = None
    shoulder_xyz_m: _Point | None = None
    max_reach_m: Annotated[_Number, Field(gt=0)] | None = None
    giver_id: _Id | None = None
    grip_lead_seconds: _Number | None = None

    @model_validator(mode="after")
    def _distinct_participants(self):
        if self.giver_id == self.actor_id:
            raise ValueError("handoff requires distinct giver and receiver")
        return self


def _distance(point: _Point | None, target: _Point | None) -> float | None:
    if point is None or target is None:
        return None
    # Subtract the serialized decimal coordinates first. A shared origin must
    # not turn 0.4 - 0.3 into an overrun, or require relaxing the actual limit.
    deltas = (
        float(Decimal(str(a)) - Decimal(str(b)))
        for a, b in zip(point, target, strict=True)
    )
    distance = hypot(*deltas)
    return distance if isfinite(distance) else None


def interaction_report(item: AssetInteraction) -> dict:
    """Evaluate only supplied measurements. No inference of grip from distance."""
    key = f"{item.actor_id}:{item.object_id}"
    gaps: list[str] = []
    contact = reach = handoff = _UNKNOWN
    hand_gap = _distance(item.hand_xyz_m, item.surface_xyz_m)
    reach_distance = _distance(item.shoulder_xyz_m, item.surface_xyz_m)

    if item.hand_xyz_m is not None or item.contact_tolerance_m is not None:
        if hand_gap is None or item.contact_tolerance_m is None:
            gaps.append(f"ASSET_CONTACT_NOT_EVALUATED:{key}")
        elif hand_gap > item.contact_tolerance_m:
            contact = "separated"
            gaps.append(f"ASSET_CONTACT_SEPARATED:{key}")
        else:
            contact = "within_tolerance"

    if item.shoulder_xyz_m is not None or item.max_reach_m is not None:
        if reach_distance is None or item.max_reach_m is None:
            gaps.append(f"ASSET_REACH_NOT_EVALUATED:{key}")
        elif reach_distance > item.max_reach_m:
            reach = "out_of_reach"
            gaps.append(f"ASSET_OUT_OF_REACH:{key}")
        else:
            reach = "within_range"

    if item.giver_id is not None or item.grip_lead_seconds is not None:
        transfer_key = f"{key}:{item.giver_id}" if item.giver_id is not None else key
        if item.giver_id is None or item.grip_lead_seconds is None:
            gaps.append(f"ASSET_HANDOFF_NOT_EVALUATED:{transfer_key}")
        elif item.grip_lead_seconds <= 0:
            handoff = "release_before_or_at_grip"
            gaps.append(f"ASSET_HANDOFF_RELEASE_TOO_EARLY:{transfer_key}")
        else:
            handoff = "grip_before_release"

    if not gaps and contact == reach == handoff == _UNKNOWN:
        gaps.append(f"ASSET_INTERACTION_NOT_EVALUATED:{key}")

    return {
        "actor_id": item.actor_id,
        "object_id": item.object_id,
        "giver_id": item.giver_id,
        "contact": contact,
        "contact_distance_m": hand_gap,
        "contact_tolerance_m": item.contact_tolerance_m,
        "reach": reach,
        "reach_distance_m": reach_distance,
        "max_reach_m": item.max_reach_m,
        "handoff": handoff,
        "grip_lead_seconds": item.grip_lead_seconds,
        "gaps": gaps,
    }
