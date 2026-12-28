"""Read-only rehearsal of Shot intent, staged camera references and exact text.

These views have no execution or acceptance authority. Even a matching draft
coverage digest says nothing about project provenance or preview approval.
"""

from __future__ import annotations

from ai_video.production.performance_rehearsal import performance_rehearsal
from ai_video.production.performance_reference import performance_reference_plan
from ai_video.production.reference_authoring import reference_authoring_issues
from ai_video.production.shot_camera_reference import (
    camera_checks,
    camera_cut,
    subject_cut_continuity,
)
from ai_video.production.video_requirement import GenerationIntent

_UNKNOWN = "NOT_EVALUATED"
_REF = "generation_intent.reference_planning"


def _dump(value):
    return value.model_dump(mode="json") if value is not None else None


def _rehearse_events(planning, text, gaps):
    events = []
    for index, event in enumerate(planning.events if planning else ()):
        missing = []
        if text is not None:
            for field in ("visual_state", "purpose"):
                if getattr(event, field) not in text:
                    missing.append(field)
                    gaps.append(f"{_REF}.events.{index}.{field}[text]")
        events.append(
            {
                **_dump(event),
                "missing_from_text": missing if text is not None else _UNKNOWN,
            }
        )
    for index, camera in enumerate(planning.camera_references if planning else ()):
        for _, kind, guide in camera.guides():
            if text is not None and guide.purpose not in text:
                gaps.append(f"{_REF}.camera_references.{index}.{kind}.purpose[text]")
    return events


def director_shot_report(*, intent, performance, text, text_source, ecommerce=False):
    """Rehearse the same declarations in draft, compiled and diagnostic views."""
    if not isinstance(intent, GenerationIntent):
        return {
            "text_source": text_source,
            "design_gaps": ["generation_intent"],
            "actual_quality": _UNKNOWN,
        }
    planning = intent.reference_planning
    binding = planning.director_coverage if planning else None
    gaps = list(performance.get("issues", ()))
    obligations = reference_authoring_issues(intent, ecommerce=ecommerce)
    # Preview approval follows design. Never let a draft indicate approval.
    gaps.extend(key for key in obligations if key != f"{_REF}.preview_approval")
    if performance.get("input_expression") == "UNEXPRESSED":
        gaps.append("generation_intent.performance_intent.character_directions[text]")
    motion = intent.primary_camera_motion
    if motion is None and intent.camera_intent.movement == "unspecified":
        gaps.append("generation_intent.camera_intent.movement")
    events = _rehearse_events(planning, text, gaps)
    observations, conflicts = camera_checks(intent) if planning else ([], [])
    camera = {
        "intent": _dump(intent.camera_intent),
        "movement": _dump(motion),
        "endpoint": _dump(intent.camera_endpoint),
        "relation": _dump(intent.camera_subject_relation),
        "staging": _dump(intent.space_continuity),
        "axis": _dump(intent.axis_continuity),
        "composition": [e["event_id"] for e in events if e["kind"] == "composition"],
        "samples": observations or _UNKNOWN,
        "reference_gaps": list(conflicts),
    }
    rehearsal = performance_rehearsal(intent)
    return {
        "text_source": text_source,
        "coverage_binding": _dump(binding),
        "planning_owner": "ad_creative_plan" if ecommerce else "director_coverage",
        "design_gaps": list(dict.fromkeys(gaps)),
        "events": events,
        "performance": rehearsal,
        "performance_reference_plan": performance_reference_plan(intent, rehearsal),
        "camera": camera,
        "text_expression": performance.get("input_expression", _UNKNOWN),
        "acting_acceptance": performance.get("acceptance_mapping", _UNKNOWN),
        "preview_approval": _UNKNOWN,
        "actual_quality": _UNKNOWN,
    }


def _bind_unit(report, intent, coverage, expected):
    """Compare an optional draft against its content address and explicit assignment."""
    binding = report.get("coverage_binding")
    if not binding or coverage is None:
        return _UNKNOWN
    digest, units = coverage
    if digest != binding["coverage_hash"]:
        report["design_gaps"].append(f"{_REF}.director_coverage.coverage_hash")
        return _UNKNOWN
    unit = units.get(binding["unit_id"])
    if unit is None or (expected is not None and binding["unit_id"] != expected):
        report["design_gaps"].append(f"{_REF}.director_coverage.unit_id")
        return _UNKNOWN
    treatment = unit["camera_treatment"]
    motion = intent.primary_camera_motion
    # Tracking, handheld, POV and compound shots admit multiple realisations.
    families = {
        "static": {"locked"},
        "truck": {"truck_left", "truck_right"},
        "pan": {"pan_left", "pan_right"},
        "tilt": {"tilt_up", "tilt_down"},
        "push_in": {"dolly_in"},
        "pull_out": {"dolly_out"},
        "crane": {"crane_up", "crane_down"},
        "arc": {"orbit_left", "orbit_right"},
    }
    if (
        motion
        and treatment in families
        and motion.movement_kind.value not in families[treatment]
    ):
        report["design_gaps"].append("coverage_unit.camera_treatment")
    return unit


def _rehearse_cut(a, b, reports, intents):
    before, after = reports[a], reports[b]
    left, right = intents[a].reference_planning, intents[b].reference_planning
    observation = _UNKNOWN
    subject_cuts = {}
    axis_declared = False
    if left and right and left.camera_references and right.camera_references:
        prev_cam, curr_cam = left.camera_references[-1], right.camera_references[0]
        observation = camera_cut(prev_cam, curr_cam)
        subject_cuts = subject_cut_continuity(prev_cam, curr_cam)
        axis_declared = prev_cam.axis is not None or curr_cam.axis is not None
    policy = intents[b].axis_continuity.crossing_policy
    previous, current = before["coverage_unit"], after["coverage_unit"]
    return {
        "from_occurrence": a,
        "to_occurrence": b,
        "sampled_axis": observation,
        "incoming_policy": policy,
        "conflict": observation == "crossing" and policy == "forbid"
        if observation in {"same_side", "crossing"}
        else None,
        "axis_not_evaluated": bool(observation == _UNKNOWN and policy == "forbid" and axis_declared),
        "axis_declared": axis_declared,
        "subject_cuts": subject_cuts,
        "exit": previous["close_state"] if isinstance(previous, dict) else _UNKNOWN,
        "transition": previous["transition_out"]
        if isinstance(previous, dict)
        else _UNKNOWN,
        "entry": current["open_state"] if isinstance(current, dict) else _UNKNOWN,
        "actual_continuity": _UNKNOWN,
    }


def _rehearse_selection(selection, intent, cast, text):
    """Check the supplied raw criteria separately from the draft prose hints."""
    from ai_video.production.performance_authoring import performance_authoring_report
    from ai_video.production.requirement_semantics import RequirementExpressionFields

    if not isinstance(selection, dict):
        raise ValueError("expected selected_qa object")
    profile = selection.get("profile_payload")
    required = selection.get("required_requirement_ids")
    if not (
        isinstance(profile, dict)
        and isinstance(profile.get("generation_requirements"), list)
        and isinstance(required, list)
        and all(isinstance(x, str) and x for x in required)
        and len(set(required)) == len(required)
    ):
        raise ValueError("incomplete selected_qa")
    rules = [
        RequirementExpressionFields.model_validate(item)
        for item in profile["generation_requirements"]
    ]
    ids = {rule.requirement_id for rule in rules}
    if len(ids) != len(rules) or not set(required) <= ids:
        raise ValueError("ambiguous or missing selected_qa rules")
    selected = performance_authoring_report(
        intent=intent,
        characters=cast or (),
        prompt_text=text,
        rules=[rule for rule in rules if rule.requirement_id in required],
        required_ids=required,
    )
    return {
        "required_ids": required,
        "acting_acceptance": selected["acceptance_mapping"],
        "text_expression": selected["input_expression"],
        "issues": list(selected["issues"]),
        "mapping_issues": selected["final_text_mapping_issues"],
        "missing_text_paths": selected["missing_final_text_paths"],
    }


def rehearse_direction(
    rows, order, *, coverage=None, assignments=None, stage_marks=None
):
    """Offline drama drafts only. No sealed Project, provider or QA policy is assumed."""
    from ai_video.production.asset_sequence import asset_sequence_report
    from ai_video.production.camera_blocking import project_stage_marks
    from ai_video.production.performance_authoring import performance_authoring_report
    from ai_video.production.reference_strategy import dynamic_reference_strategy
    from ai_video.production.reference_authoring import (
        director_coverage_authoring_input,
    )
    from ai_video.production.requirement_semantics import RequirementExpressionFields

    if not rows:
        raise ValueError("supply at least one shot")
    assets = asset_sequence_report(rows, order)
    assignments = assignments or {}
    if assignments and (set(assignments) != set(order) or coverage is None):
        raise ValueError(
            "coverage assignments require coverage and exact occurrence IDs"
        )
    if coverage is not None:
        digest, _ = director_coverage_authoring_input(coverage)
        coverage = (
            digest,
            {unit["unit_id"]: unit for unit in coverage["coverage_units"]},
        )
    reports, intents = {}, {}
    by_id = {row["occurrence_id"]: row for row in rows}
    for key in order:
        row = by_id[key]
        shot = row.get("shot") or {}
        text = shot.get("intent")
        cast = shot.get("character_ids")
        intent = GenerationIntent.model_validate(
            (row.get("generation") or {}).get("generation_intent") or {}
        )
        intents[key] = intent
        expressions = tuple(
            RequirementExpressionFields.model_validate(rule)
            for rule in row.get("draft_expressions", ())
        )
        acting = performance_authoring_report(
            intent=intent,
            characters=cast or (),
            prompt_text=text,
            draft_expressions=expressions,
        )
        report = director_shot_report(
            intent=intent, performance=acting, text=text, text_source="draft"
        )
        report["dynamic_reference_strategy"] = dynamic_reference_strategy(
            intent, performance=report["performance"]
        )
        report["missing_text_paths"] = acting.get("missing_final_text_paths", [])
        report["mapping_issues"] = acting.get("final_text_mapping_issues", {})
        if report["mapping_issues"]:
            report["design_gaps"].append("draft_expressions.native_text_mapping")
        if "selected_qa" in row:
            check = _rehearse_selection(row["selected_qa"], intent, cast, text)
            report["selected_qa_rehearsal"] = check
            report["design_gaps"].extend(
                f"selected_qa.{path}" for path in check["issues"]
            )
            if check["mapping_issues"] or check["missing_text_paths"]:
                report["design_gaps"].append("selected_qa.native_text_mapping")
        if cast is None or len(set(cast)) != len(cast):
            report["design_gaps"].append("shot.character_ids")
        if not text or not text.strip():
            report["design_gaps"].append("shot.intent")
        report["coverage_unit"] = _bind_unit(
            report, intent, coverage, assignments.get(key)
        )
        if (
            report["coverage_unit"] == _UNKNOWN
            and report["coverage_binding"]
            and coverage is None
        ):
            report["design_gaps"].append("coverage_source")
        report["acting_status"] = (
            acting["authoring_status"] if cast is not None else _UNKNOWN
        )
        if stage_marks and intent.reference_planning:
            report["camera_reference_count"] = len(intent.reference_planning.camera_references)
            report["blocking"] = [
                {
                    "segment_id": c.segment_id,
                    "space_id": c.axis.space_id,
                    **project_stage_marks(c, stage_marks[c.axis.space_id]),
                }
                for c in intent.reference_planning.camera_references
                if c.axis and c.axis.space_id in stage_marks
            ]
            if not report["blocking"]:
                report["blocking"] = _UNKNOWN
        reports[key] = report
    cuts = [_rehearse_cut(a, b, reports, intents) for a, b in zip(order, order[1:])]
    gaps = [
        f"{key}:{issue}"
        for key, report in reports.items()
        for issue in report["design_gaps"]
    ]
    gaps.extend(f"asset:{issue}" for issue in assets.get("gaps", ()))
    gaps.extend(
        f"{c['from_occurrence']}->{c['to_occurrence']}:forbidden_axis_crossing"
        for c in cuts
        if c["conflict"]
    )
    for c in cuts:
        cut_label = f"{c['from_occurrence']}->{c['to_occurrence']}"
        if c.get("axis_not_evaluated"):
            gaps.append(f"{cut_label}:axis_continuity_not_evaluated")
        enforce_subject_cut = c["incoming_policy"] == "forbid" or bool(c.get("axis_declared"))
        for anchor_id, row in c.get("subject_cuts", {}).items():
            if row.get("facing_flip"):
                gaps.append(f"{cut_label}:subject_facing_flip:{anchor_id}")
            if row.get("position_jump"):
                gaps.append(f"{cut_label}:subject_position_jump:{anchor_id}")
            if row["status"] == "NOT_EVALUATED" and enforce_subject_cut:
                gaps.append(f"{cut_label}:subject_cut_not_evaluated:{anchor_id}")
    return {
        "scope": "offline_drama_rehearsal",
        "composition_order": list(order),
        "shots": reports,
        "asset_sequence": assets,
        "cuts": cuts,
        "design_gaps": gaps,
        "assignment_check": "DECLARED" if assignments else _UNKNOWN,
        "provider_admission": _UNKNOWN,
        "actual_quality": _UNKNOWN,
        "can_submit": False,
    }
