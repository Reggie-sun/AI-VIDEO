"""Read existing Canvas composition order. Never create a second timeline or mutate assets."""

from ai_video.production.asset_interaction import interaction_report
from ai_video.production.asset_sound import sound_registry_gaps, sound_report
from ai_video.production.asset_state import state_report
from ai_video.production.reference_planning_contracts import ReferencePlanningIntent


def _handoff_state_gaps(states, shots, contacts):
    """Match an interaction to one applied transfer, even in a longer chain."""
    for key, state in states:
        contact = contacts.get(key)
        if contact is None or contact["giver_id"] is None:
            continue
        obj = contact["object_id"]
        shot = shots[key]
        if "held_by" not in shot["start"].get(obj, {}):
            continue
        giver, receiver = contact["giver_id"], contact["actor_id"]
        applied = set(shot["applied_event_ids"])
        changes = state.changes if state is not None else ()
        if not any(
            change.event_id in applied
            and change.asset_id == obj
            and change.field == "held_by"
            and change.before == giver
            and change.after == receiver
            for change in changes
        ):
            yield f"ASSET_HANDOFF_STATE_MISMATCH:{receiver}:{obj}:{giver}:{key}"


def asset_sequence_report(rows, order, *, assets=None):
    """Check declared continuity across a whole edit. Legacy inputs remain unchanged."""
    by_id = {row["occurrence_id"]: row for row in rows}
    if len(by_id) != len(rows) or len(order) != len(rows) or set(order) != set(by_id):
        raise ValueError("asset review requires the exact selected composition order")
    states, sounds, contacts, gaps = [], [], {}, []
    for key in order:
        row = by_id[key]
        generation = row.get("generation") or {}
        raw = (generation.get("generation_intent") or {}).get(
            "reference_planning"
        ) or {}
        plan = None
        if any(
            raw.get(name) is not None
            for name in ("asset_state", "asset_interaction", "asset_sound")
        ):
            plan = ReferencePlanningIntent.model_validate(raw)
        states.append((key, plan.asset_state if plan else None))
        sounds.append(
            (
                key,
                plan.asset_sound if plan else None,
                {
                    **generation,
                    "composition": row.get("composition") or {},
                    "voice_routing": (row.get("shot") or {}).get("voice_routing")
                    or generation.get("voice_routing"),
                },
            )
        )
        if plan and plan.asset_interaction:
            contacts[key] = interaction_report(plan.asset_interaction)
            gaps.extend(f"{issue}:{key}" for issue in contacts[key]["gaps"])
    result = {}
    if any(state is not None for _, state in states):
        result["state"] = state_report(states)
        gaps.extend(result["state"]["gaps"])
        gaps.extend(_handoff_state_gaps(states, result["state"]["shots"], contacts))
    if any(sound is not None for _, sound, _ in sounds):
        result["sound"] = sound_report(sounds)
        if assets is not None:
            sound = result["sound"]
            sound["gaps"].extend(sound_registry_gaps(sound["shots"], assets))
        gaps.extend(result["sound"]["gaps"])
    if contacts:
        result["interactions"] = contacts
    if result:
        result.update(
            gaps=gaps, composition_order=list(order), output_match="NOT_EVALUATED"
        )
    return result


def requirement_sound_gaps(requirement):
    intent = requirement.generation_intent
    plan = intent.reference_planning
    if plan is None or plan.asset_sound is None:
        return ()
    route = requirement.voice_routing
    detail = {
        "audio_need": requirement.audio_need.value,
        "voice_routing": route.model_dump(mode="json") if route else None,
        "generation_intent": {
            "dialogue_intent": (
                intent.dialogue_intent.model_dump(mode="json")
                if intent.dialogue_intent
                else None
            )
        },
    }
    return tuple(sound_report([("shot", plan.asset_sound, detail)])["gaps"])
