"""Read-only rehearsal of the authored cast by relative phase and by actor."""

from __future__ import annotations

from itertools import combinations, pairwise
from typing import TYPE_CHECKING

from ai_video.production.performance_direction import _PHASE_ORDER

if TYPE_CHECKING:
    from ai_video.production.video_requirement import GenerationIntent


_VISIBLE_FIELDS = ("facial_expression", "gaze_target", "breathing", "body_behavior")


def _shared_changes(tracks: list[dict]) -> list[dict]:
    """Compare written changes across the same pair of authored phases.

    A shared look at a target alone is common. Show at least two matching
    changes, with identical wording at both ends. Identical final responses
    already appear in SHARED_VISIBLE_RESPONSE.
    """
    transitions = {}
    for track in tracks:
        for before, after in pairwise(track["beats"]):
            phases = before["phase"], after["phase"]
            transitions.setdefault(phases, []).append(
                (track["character_id"], before, after)
            )

    shared = []
    for (previous, phase), rows in transitions.items():
        groups = {}
        for (a, start_a, end_a), (b, start_b, end_b) in combinations(rows, 2):
            if all(end_a[key] == end_b[key] for key in _VISIBLE_FIELDS):
                continue
            changes = tuple(
                (key, start_a[key], end_a[key])
                for key in end_a["changed_fields"]
                if start_a[key] == start_b[key] and end_a[key] == end_b[key]
            )
            if len(changes) >= 2:
                groups.setdefault(changes, set()).update((a, b))
        for changes, ids in groups.items():
            shared.append(
                {
                    "character_ids": [key for key, _, _ in rows if key in ids],
                    "previous_phase": previous,
                    "phase": phase,
                    "fields": [key for key, _, _ in changes],
                }
            )
    return shared


def performance_rehearsal(intent: GenerationIntent | None) -> dict:
    """Keep whole-shot directions separate from the ordered phases.

    Notes compare exact wording in the observable fields. A held reaction or a
    shared response can be intentional. No timing or quality verdict is inferred.
    """
    performance = intent.performance_intent if intent is not None else None
    cast = performance.character_directions if performance is not None else ()
    by_phase = {phase: [] for phase in ("throughout", *_PHASE_ORDER)}
    offscreen = []
    tracks = []
    for actor in cast:
        identity = actor.model_dump(
            mode="json", include={"character_id", "screen_identity", "role"}
        )
        if actor.visibility == "offscreen":
            offscreen.append({**identity, "offscreen_reason": actor.offscreen_reason})
            continue
        steps = []
        for beat in actor.beats:
            response = beat.model_dump(mode="json", exclude={"phase"})
            by_phase[beat.phase].append({**identity, **response})
            step = {"phase": beat.phase, **response}
            if steps:
                prior = steps[-1]
                step["changed_fields"] = [
                    key for key in _VISIBLE_FIELDS if prior[key] != step[key]
                ]
                step["unchanged_fields"] = [
                    key for key in _VISIBLE_FIELDS if prior[key] == step[key]
                ]
            steps.append(step)
        tracks.append({**identity, "beats": steps})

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

    report = {"beats": beats, "offscreen": offscreen, "notes": notes}
    if tracks:
        report["actor_tracks"] = tracks
        report["shared_changes"] = _shared_changes(tracks)
    return report
