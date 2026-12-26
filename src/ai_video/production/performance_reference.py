"""Read-only acting reference advice from the director's rehearsal and Shot duties."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ai_video.production.reference_planning_contracts import ShotFacet

if TYPE_CHECKING:
    from ai_video.production.video_requirement import GenerationIntent


_POSE = ("gaze_target", "facial_expression", "body_behavior")
_REACTION = {"gaze_target", "facial_expression", "breathing"}


def _interactions(planning):
    """Keep each authored transfer, even when the same object returns later."""
    state = planning.asset_state if planning else None
    changes = state.changes if state else ()
    transfers = [
        (change.asset_id, change.before, change.after, change.event_id)
        for change in changes
        if change.field == "held_by" and change.before != change.after
    ]
    item = planning.asset_interaction if planning else None
    if item and not any(
        obj == item.object_id
        and item.actor_id in (giver, receiver)
        and (
            item.giver_id is None or (giver, receiver) == (item.giver_id, item.actor_id)
        )
        for obj, giver, receiver, _ in transfers
    ):
        transfers.append((item.object_id, item.giver_id, item.actor_id, None))

    duties = {}
    for obj, giver, receiver, event_id in transfers:
        contact = {"object_id": obj, "event_id": event_id}
        if giver is None:
            duties.setdefault(receiver, []).append(
                {**contact, "role": "actor", "checkpoints": ["contact"]}
            )
            continue
        duties.setdefault(giver, []).append(
            {
                **contact,
                "role": "giver",
                "to": receiver,
                "checkpoints": ["contact", "support_transfer", "release"],
            }
        )
        duties.setdefault(receiver, []).append(
            {
                **contact,
                "role": "receiver",
                "from": giver,
                "checkpoints": ["contact", "support_transfer", "stable_support"],
            }
        )
    return duties


def _actor_plan(track, duties):
    endpoints = {}
    intermediate = []
    for beat in track["beats"]:
        phase = beat["phase"]
        if phase in ("opening", "settle"):
            endpoints[phase] = {key: beat[key] for key in _POSE}
        changes = beat.get("changed_fields", ())
        if (phase == "response" and "changed_fields" not in beat) or changes:
            # A cue leading to the final pose is a transition, not an invented response beat.
            fields = (*_POSE, "breathing") if phase == "response" else changes
            intermediate.append(
                {
                    "phase": phase,
                    "trigger": beat["trigger"],
                    "changed_fields": list(changes),
                    **{key: beat[key] for key in fields},
                }
            )
    return {
        "character_id": track["character_id"],
        "screen_identity": track["screen_identity"],
        "endpoint_states": endpoints,
        "intermediate_states": intermediate,
        "interactions": duties.get(track["character_id"], []),
    }


def performance_reference_plan(
    intent: GenerationIntent | None, performance: dict
) -> dict:
    """Suggest what to inspect in a continuous take, without assigning unowned events.

    Only the explicit subject-motion selection is a candidate. No media, actual
    bindings or acting quality can be established by a rehearsal.
    """
    planning = intent.reference_planning if intent else None
    duties = _interactions(planning)
    actors = [
        _actor_plan(track, duties) for track in performance.get("actor_tracks", ())
    ]
    participants, actions, reactions = [], [], []
    for actor in actors:
        states = actor["intermediate_states"]
        if actor["interactions"]:
            participants.append(actor["character_id"])
        if any("body_behavior" in s["changed_fields"] for s in states):
            actions.append(actor["character_id"])
        if any(
            s["phase"] == "response" or _REACTION.intersection(s["changed_fields"])
            for s in states
        ):
            reactions.append(actor["character_id"])

    facets = set(planning.facets) if planning else set()
    events = planning.events if planning else ()
    transfer_ids = {row["event_id"] for rows in duties.values() for row in rows}
    action_events = [
        e.event_id
        for e in events
        if e.event_id in transfer_ids
        or (e.phase == "interior" and e.kind in ("contact", "force", "impact"))
    ]
    reaction_events = [
        e.event_id for e in events if e.phase == "interior" and e.kind == "performance"
    ]
    selected = {s.need_id: s.asset_id for s in planning.selections} if planning else {}
    candidate = selected.get("auto:motion")
    suggestions = []

    def suggest(kind, characters, event_ids, review):
        suggestions.append(
            {
                "kind": kind,
                "character_ids": characters,
                "event_ids": event_ids,
                "review": review,
                "declared_asset_id": candidate,
                "actual_binding": "NOT_EVALUATED",
                "reference_content": "NOT_EVALUATED",
            }
        )

    transfer = ShotFacet.SUPPORT_TRANSFER in facets or any(
        row["role"] == "giver" for rows in duties.values() for row in rows
    )
    contact = (
        bool(participants or action_events) or ShotFacet.SUSTAINED_CONTACT in facets
    )
    if transfer or contact or actions:
        review = "连续查看动作起因、身体轨迹和收势。"
        if transfer:
            review = "同一段动作中看清接触点、支撑如何转移及原支撑何时卸力撤开。"
        elif contact:
            review = "连续查看接触点、接触前后的动作和受力变化。"
        # An unrelated body movement cannot identify who touched the object.
        subjects = participants if transfer or contact else actions
        suggest("action_video", subjects, action_events, review)
    if reactions or reaction_events:
        suggest(
            "performance_video",
            reactions,
            reaction_events,
            "连同触发线索保留反应前后，逐人核对视线、表情、呼吸与身体变化。",
        )

    return {
        "actor_plans": actors,
        "video_suggestions": suggestions,
        "missing_declared_candidates": [
            s["kind"] for s in suggestions if not candidate
        ],
        "evidence_boundary": "首尾帧仅对照可见姿态。表演文字和素材选择均不能证明连续动作。",
        "actual_quality": "NOT_EVALUATED",
    }
