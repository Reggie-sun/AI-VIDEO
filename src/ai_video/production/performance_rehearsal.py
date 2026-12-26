"""Read-only rehearsal of the authored cast, grouped by relative phase."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ai_video.production.performance_direction import _PHASE_ORDER

if TYPE_CHECKING:
    from ai_video.production.video_requirement import GenerationIntent


_VISIBLE_FIELDS = ("facial_expression", "gaze_target", "breathing", "body_behavior")


def performance_rehearsal(intent: GenerationIntent | None) -> dict:
    """Keep whole-shot directions separate from the ordered phases.

    Notes compare exact wording in the observable fields. A held reaction or a
    shared response can be intentional. No timing or quality verdict is inferred.
    """
    performance = intent.performance_intent if intent is not None else None
    cast = performance.character_directions if performance is not None else ()
    by_phase = {phase: [] for phase in ("throughout", *_PHASE_ORDER)}
    offscreen = []
    for actor in cast:
        identity = actor.model_dump(
            mode="json", include={"character_id", "screen_identity", "role"}
        )
        if actor.visibility == "offscreen":
            offscreen.append({**identity, "offscreen_reason": actor.offscreen_reason})
            continue
        for beat in actor.beats:
            response = beat.model_dump(mode="json", exclude={"phase"})
            by_phase[beat.phase].append({**identity, **response})

    beats = []
    notes = []
    previous = {}
    for phase, characters in by_phase.items():
        if not characters:
            continue
        beats.append({"phase": phase, "characters": characters})
        groups = {}
        for character in characters:
            actor_id = character["character_id"]
            visible = tuple(character[field] for field in _VISIBLE_FIELDS)
            groups.setdefault(visible, []).append(actor_id)
            if actor_id in previous and previous[actor_id][1] == visible:
                notes.append(
                    {
                        "code": "REPEATED_VISIBLE_RESPONSE",
                        "character_ids": [actor_id],
                        "phase": phase,
                        "previous_phase": previous[actor_id][0],
                    }
                )
            previous[actor_id] = phase, visible

        for ids in groups.values():
            if len(ids) > 1:
                notes.append(
                    {
                        "code": "SHARED_VISIBLE_RESPONSE",
                        "character_ids": ids,
                        "phase": phase,
                    }
                )

    return {"beats": beats, "offscreen": offscreen, "notes": notes}
