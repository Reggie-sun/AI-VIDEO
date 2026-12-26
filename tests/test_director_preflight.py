"""Local rehearsals do not authorize a provider call or accept a shot."""

from copy import deepcopy
import json
from pathlib import Path

import pytest

from ai_video.production.authoring_input import authoring_input_reference
from ai_video.production.performance_direction import render_performance_direction
from ai_video.production.video_requirement import GenerationIntent
from scripts.director_preflight import inspect_draft, main
from tests.test_open_video_skill import _v4_payload
from tests.test_performance_authoring import direction
from tests.test_reference_authoring import LOCKED, MOVING, REVEAL
from tests.test_shot_camera_reference import AXIS, pose


def draft():
    coverage = _v4_payload()
    units = coverage["coverage_units"]
    units[0]["camera_treatment"] = "static"
    units[1]["camera_treatment"] = "push_in"
    digest = authoring_input_reference(coverage).content_hash
    rows, assignments = [], {}
    for key, unit, motion in zip(("a", "b"), units, (LOCKED, MOVING), strict=True):
        assignments[key] = unit["unit_id"]
        planning = {
            "director_coverage": {"unit_id": unit["unit_id"], "coverage_hash": digest},
            "camera_references": [
                {
                    "axis": AXIS,
                    "view": {"purpose": "对准门口"},
                    "poses": [pose(0), pose(1, y=-2 if key == "b" else -3)],
                }
            ],
            "events": [REVEAL] if key == "b" else [],
        }
        intent = dict(
            reference_planning=planning,
            primary_camera_motion=motion,
            identity_continuity={"character_ids": ["host"]},
            axis_continuity={"crossing_policy": "forbid"},
            performance_intent=direction(),
        )
        text = render_performance_direction(
            GenerationIntent.model_validate(intent), language="zh"
        )
        text += "对准门口。" + (
            REVEAL["visual_state"] + REVEAL["purpose"] if key == "b" else ""
        )
        rows.append(
            {
                "occurrence_id": key,
                "shot": {"intent": text, "character_ids": ["host"]},
                "generation": {"generation_intent": intent},
            }
        )
    return {
        "shots": rows[::-1],
        "composition_order": ["a", "b"],
        "coverage": coverage,
        "assignments": assignments,
        "stage_marks": {"salt": {"door": [0, 0, 1]}},
    }


def test_rehearsal_cli_no_writes_and_no_acceptance(tmp_path, capsys):
    data = draft()
    path = tmp_path / "input.json"
    path.write_text(json.dumps(data))
    assert main([str(path)]) == 0
    assert list(tmp_path.iterdir()) == [path]
    assert json.loads(path.read_text()) == data
    result = json.loads(capsys.readouterr().out)
    assert result["can_submit"] is False and not result["design_gaps"]
    assert result["actual_quality"] == result["provider_admission"] == "NOT_EVALUATED"
    a, b = result["shots"].values()
    assert a["text_expression"] == "LEXICALLY_EXPRESSED"
    assert a["acting_acceptance"] == a["preview_approval"] == "NOT_EVALUATED"
    assert a["performance"]["beats"][0]["characters"][0]["character_id"] == "host"
    (cut,) = result["cuts"]
    assert cut["exit"] == a["coverage_unit"]["close_state"]
    assert cut["entry"] == b["coverage_unit"]["open_state"]
    assert cut["sampled_axis"] == "same_side" and cut["conflict"] is False
    assert b["blocking"][0]["reason"] == "missing_sensor_width"
    assert b["camera"]["composition"] == ["reveal"]


def test_draft_surfaces_missing_control_and_actor_without_claiming_qa(tmp_path, capsys):
    data = draft()
    before = deepcopy(data)
    inspect_draft(data)
    assert data == before
    b = data["shots"][0]["shot"]
    b["character_ids"].append("guest")
    b["intent"] = b["intent"].replace(REVEAL["purpose"], "")
    path = tmp_path / "input.json"
    path.write_text(json.dumps(data))
    assert main([str(path)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert any("character_directions[guest]" in x for x in report["design_gaps"])
    assert any("events.0.purpose[text]" in x for x in report["design_gaps"])
    assert report["shots"]["b"]["events"][0]["missing_from_text"] == ["purpose"]


def test_cross_bound_unit_changed_coverage_and_motion_disagreement():
    data = draft()
    row = data["shots"][0]["generation"]["generation_intent"]
    row["reference_planning"]["director_coverage"]["unit_id"] = data["assignments"]["a"]
    assert any(x.endswith(".unit_id") for x in inspect_draft(data)["design_gaps"])
    del data["assignments"]
    assert "b:coverage_unit.camera_treatment" in inspect_draft(data)["design_gaps"]
    data["coverage"]["coverage_units"][0]["objective"] = "Another objective"
    assert (
        sum(x.endswith(".coverage_hash") for x in inspect_draft(data)["design_gaps"])
        == 2
    )


def test_incoming_axis_policy_depends_on_actual_composition_order():
    data = draft()
    b = data["shots"][0]["generation"]["generation_intent"]
    b["reference_planning"]["camera_references"][0]["poses"] = [pose(0, 3), pose(1, 2)]
    assert "a->b:forbidden_axis_crossing" in inspect_draft(data)["design_gaps"]
    b["axis_continuity"]["crossing_policy"] = "unspecified"
    assert not inspect_draft(data)["design_gaps"]
    data["composition_order"].reverse()
    assert "b->a:forbidden_axis_crossing" in inspect_draft(data)["design_gaps"]


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"rows": []},
        {"shots": [], "rows": []},
        {"rows": [{"occurrence_id": "a"}], "composition_order": ["z"]},
        {"rows": [{"occurrence_id": "a", "shot": {"character_ids": "host"}}]},
        {"rows": [{"occurrence_id": "a"}], "assignments": {"other": "missing"}},
    ],
)
def test_invalid_draft_fails_without_submission(tmp_path, data, capsys):
    path = tmp_path / "input.json"
    path.write_text(json.dumps(data))
    assert main([str(path)]) == 2
    assert json.loads(capsys.readouterr().err)["can_submit"] is False


def test_bare_asset_plan_cannot_imply_empty_cast():
    result = inspect_draft(
        {
            "rows": [
                {
                    "occurrence_id": "A",
                    "generation": {
                        "generation_intent": {
                            "reference_planning": {"facets": ["stable"]}
                        }
                    },
                }
            ]
        }
    )
    assert "A:shot.character_ids" in result["design_gaps"]
    assert result["shots"]["A"]["acting_status"] == "NOT_EVALUATED"


def test_canvas_draft_and_compiled_evidence_are_distinct(tmp_path):
    from ai_video.canvas_preflight import canvas_reference_preflight
    from ai_video.production.video_reference_controls import prepared_generation_report
    from test_canvas_source_expression import subject_service

    service, limits = subject_service(tmp_path)
    project = service._load()
    preview = canvas_reference_preflight(
        packet=service.packet,
        direction=service.direction,
        registry=project.registry,
        authored_shots=project.shots,
    )
    authored = preview["shots"][0]["director_control"]
    assert authored["text_source"] == "draft"
    assert authored["acting_acceptance"] == "NOT_EVALUATED"
    prepared = service.prepare(limits=limits)
    compiled = prepared_generation_report(prepared)["reference_control"][
        "director_control"
    ]
    assert compiled["text_source"] == "compiled_request"
    assert compiled["performance"] == authored["performance"]
    assert compiled["acting_acceptance"] == "DECLARED"
    assert compiled["actual_quality"] == "NOT_EVALUATED"


def test_director_skill_links_rehearsal_to_existing_compiled_view():
    skill = Path(__file__).resolve().parents[1] / ".agents/skills/open-video/SKILL.md"
    text = skill.read_text()
    assert "scripts.director_preflight" in text
    assert "prepare.reference_control.director_control" in text
    assert "text_source=compiled_request" in text


def test_distinguishes_camera_translation_from_pan():
    data = draft()
    intent = data["shots"][0]["generation"]["generation_intent"]
    intent["primary_camera_motion"] = {
        **MOVING,
        "movement_kind": "pan_left",
        "direction": "left",
    }
    assert "b:coverage_unit.camera_treatment" in inspect_draft(data)["design_gaps"]


def test_selected_criteria_do_not_borrow_draft_coverage_or_approve_it():
    from tests.test_performance_authoring import rule

    data = draft()
    selected = data["shots"][0]["selected_qa"] = {
        "profile_payload": {
            "generation_requirements": [
                rule(
                    dimension="performance",
                    observable="response",
                    measurement="review",
                    tolerance="hold",
                    production_owner="director",
                )
            ]
        },
        "required_requirement_ids": ["acting"],
    }
    shot = inspect_draft(data)["shots"]["b"]
    assert shot["acting_acceptance"] == "NOT_EVALUATED"
    assert shot["selected_qa_rehearsal"]["acting_acceptance"] == "DECLARED"
    assert not shot["design_gaps"]
    selected["required_requirement_ids"] = []
    result = inspect_draft(data)
    assert (
        result["shots"]["b"]["selected_qa_rehearsal"]["acting_acceptance"] == "MISSING"
    )
    assert any("selected_qa." in g for g in result["design_gaps"])
    assert not result["can_submit"]
    selected["required_requirement_ids"] = ["unrelated"]
    with pytest.raises(ValueError, match="selected_qa"):
        inspect_draft(data)
    selected["required_requirement_ids"] = ["acting", "acting"]
    with pytest.raises(ValueError, match="selected_qa"):
        inspect_draft(data)
