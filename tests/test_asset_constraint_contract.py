from __future__ import annotations

import json

from scripts.asset_constraint_contract import (
    audit_package,
    AssetConstraintBlocked,
    audit_selected_compile,
    collect_constraints,
    compile_constraint_prompt,
    require_submit_allowed,
    main,
)


def _draft() -> dict:
    return {
        "rows": [
            {
                "occurrence_id": "A2",
                "shot": {
                    "shot_id": "act2-split",
                    "intent": "同一任务同时执行，失败后开始修正。",
                    "continuity_constraints": ["中心竖线固定", "不越轴"],
                    "required_asset_roles": [
                        {"role": "scene_reference", "asset_ids": ["scene-a"]}
                    ],
                },
                "generation": {
                    "generation_intent": {
                        "open_state": {"state_text": "两位开发者收到同一任务。"},
                        "close_state": {
                            "state_text": "右侧测试失败并开始修正。",
                            "required_change": True,
                        },
                        "space_continuity": {
                            "subject_position": "左右保持同构位置",
                            "crossing_policy": "forbid",
                        },
                        "pacing": {"cadence": "0s/5s/11s/14s", "shot_duration_seconds": 15},
                        "performance_intent": {
                            "trigger": "测试失败面板出现",
                            "visible_response": "工程师指向失败区域并回话",
                            "character_directions": [
                                {
                                    "character_id": "developer_cn",
                                    "beats": [
                                        {
                                            "phase": "response",
                                            "emotion": "烦躁",
                                            "body_behavior": "指向失败区域",
                                        }
                                    ],
                                }
                            ],
                        },
                    }
                },
            }
        ]
    }


def _preflight() -> dict:
    return {
        "shots": {
            "A2": {
                "coverage_unit": {"constraint_ids": ["same-task-fairness"]},
                "events": [
                    {
                        "event_id": "failure",
                        "priority": "required",
                        "at_seconds": 11,
                        "visual_state": "右侧出现测试失败",
                        "purpose": "把差异落到真实失败",
                    }
                ],
            }
        }
    }


def test_collect_constraints_preserves_timing_and_actor_beats() -> None:
    atoms = collect_constraints(_draft(), unit_id="A2", preflight=_preflight())
    texts = {atom.text for atom in atoms}
    paths = {atom.source_path for atom in atoms}
    assert "0s/5s/11s/14s" in texts
    assert "右侧出现测试失败" in texts
    assert any("character_directions[0].beats[0].body_behavior" in path for path in paths)
    assert any(atom.markers == ("failure@11s",) for atom in atoms)


def test_compile_constraint_prompt_is_deterministic_and_complete() -> None:
    atoms = collect_constraints(_draft(), unit_id="A2", preflight=_preflight())
    first, coverage = compile_constraint_prompt(
        base_prompt="三张参考图。", atoms=atoms, unit_id="A2"
    )
    second, second_coverage = compile_constraint_prompt(
        base_prompt="三张参考图。", atoms=atoms, unit_id="A2"
    )
    assert first == second
    assert coverage == second_coverage
    assert "0s/5s/11s/14s" in first
    assert "右侧出现测试失败" in first
    assert all(item["status"] == "EXPRESSED" for item in coverage)


def test_audit_blocks_stale_request_and_reference_byte_drift() -> None:
    atoms = collect_constraints(_draft(), unit_id="A2", preflight=_preflight())
    report = audit_selected_compile(
        draft=_draft(),
        selected_compile={
            "status": "NEEDS_RECOMPILE",
            "compile_freshness": "STALE_AFTER_CAMERA_UPDATE",
            "reference_package_hash": "a" * 64,
            "request_projection": {
                "native_prompt": "三张参考图。",
                "reference_order": [
                    {"asset_id": "scene-a", "asset_sha256": "b" * 64}
                ],
            },
        },
        atoms=atoms,
        asset_manifest={"assets": [{"asset_id": "scene-a", "sha256": "c" * 64}]},
        typed_package={"package_hash": "d" * 64},
    )
    assert report["decision"] == "blocked"
    assert "STALE_COMPILE" in report["reasons"]
    assert "MISSING_FROM_REQUEST" in report["reasons"]
    assert "REFERENCE_SHA_DRIFT" in report["reasons"]
    assert "REFERENCE_PACKAGE_HASH_DRIFT" in report["reasons"]


def test_audit_passes_only_when_all_required_atoms_are_in_request() -> None:
    draft = _draft()
    preflight = _preflight()
    atoms = collect_constraints(draft, unit_id="A2", preflight=preflight)
    prompt, _ = compile_constraint_prompt(base_prompt="", atoms=atoms, unit_id="A2")
    report = audit_selected_compile(
        draft=draft,
        selected_compile={
            "status": "READY_FOR_PREVIEW",
            "compile_freshness": "CURRENT",
            "reference_package_hash": "a" * 64,
            "request_projection": {
                "native_prompt": prompt,
                "reference_order": [
                    {"asset_id": "scene-a", "asset_sha256": "c" * 64}
                ],
            },
        },
        atoms=atoms,
        asset_manifest={"assets": [{"asset_id": "scene-a", "sha256": "c" * 64}]},
        typed_package={"package_hash": "a" * 64},
    )
    assert report["decision"] == "pass"
    assert report["can_submit"] is True
    assert report["missing_constraint_ids"] == []


def test_audit_package_emits_compiled_prompt_and_source_hashes() -> None:
    draft = _draft()
    preflight = _preflight()
    typed = {"package_hash": "a" * 64}
    selected = {
        "status": "READY_FOR_PREVIEW",
        "compile_freshness": "CURRENT",
        "reference_package_hash": "a" * 64,
        "request_projection": {"native_prompt": "summary", "reference_order": []},
    }
    report = audit_package(
        draft=draft,
        preflight=preflight,
        typed_package=typed,
        selected_compile=selected,
        asset_manifest={"assets": []},
        unit_id="A2",
    )
    assert report["schema_version"] == "asset-constraint-audit/1"
    assert len(report["source_hashes"]) == 5
    assert "0s/5s/11s/14s" in report["compiled_prompt"]
    assert report["decision"] == "blocked"



def test_empty_atoms_and_prompt_fail_closed() -> None:
    report = audit_selected_compile(
        draft={},
        selected_compile={"status": "READY_FOR_PREVIEW", "compile_freshness": "CURRENT"},
        atoms=(),
        asset_manifest={"assets": []},
        typed_package={},
    )
    assert report["decision"] == "blocked"
    assert "NO_AUTHORED_CONSTRAINTS" in report["reasons"]
    assert "EMPTY_NATIVE_PROMPT" in report["reasons"]
    require_submit_allowed({"decision": "pass", "can_submit": True})
    try:
        require_submit_allowed(report)
    except AssetConstraintBlocked as exc:
        assert "NO_AUTHORED_CONSTRAINTS" in str(exc)
    else:  # pragma: no cover - explicit fail-closed assertion
        raise AssertionError("blocked report was accepted")


def test_unknown_compile_state_and_unknown_reference_fail_closed() -> None:
    atom = collect_constraints(_draft(), unit_id="A2")[0]
    report = audit_selected_compile(
        draft=_draft(),
        selected_compile={
            "status": "MAYBE",
            "compile_freshness": "CURRENT",
            "request_projection": {
                "native_prompt": atom.text,
                "reference_order": [{"asset_id": "missing", "asset_sha256": "a" * 64}],
            },
        },
        atoms=(atom,),
        asset_manifest={"assets": []},
        typed_package={},
    )
    assert "COMPILE_STATE_UNKNOWN" in report["reasons"]
    assert "REFERENCE_SHA_DRIFT" in report["reasons"]


def test_malformed_manifest_and_reference_order_fail_closed() -> None:
    atom = collect_constraints(_draft(), unit_id="A2")[0]
    report = audit_selected_compile(
        draft=_draft(),
        selected_compile={
            "status": "READY_FOR_PREVIEW",
            "compile_freshness": "CURRENT",
            "reference_package_hash": "a" * 64,
            "request_projection": {"native_prompt": atom.text, "reference_order": {"bad": True}},
        },
        atoms=(atom,),
        asset_manifest={"assets": [{"asset_id": "scene-a", "sha256": "bad"}]},
        typed_package={"package_hash": "a" * 64},
    )
    assert "ASSET_MANIFEST_SHA_INVALID" in report["reasons"]
    assert "REFERENCE_ORDER_INVALID" in report["reasons"]


def test_missing_package_hash_and_invalid_cli_input_are_blocked(tmp_path) -> None:
    atom = collect_constraints(_draft(), unit_id="A2")[0]
    report = audit_selected_compile(
        draft=_draft(),
        selected_compile={
            "status": "READY_FOR_PREVIEW",
            "compile_freshness": "CURRENT",
            "request_projection": {"native_prompt": atom.text, "reference_order": []},
        },
        atoms=(atom,),
        asset_manifest={"assets": []},
        typed_package={},
    )
    assert "REFERENCE_PACKAGE_HASH_MISSING_OR_INVALID" in report["reasons"]
    output = tmp_path / "invalid.json"
    rc = main([
        "--draft", str(tmp_path / "missing.json"),
        "--preflight", str(tmp_path / "missing-preflight.json"),
        "--typed-package", str(tmp_path / "missing-typed.json"),
        "--selected-compile", str(tmp_path / "missing-selected.json"),
        "--asset-manifest", str(tmp_path / "missing-manifest.json"),
        "--unit", "A2", "--output", str(output),
    ])
    assert rc == 2
    assert json.loads(output.read_text())["blockers"] == ["INPUT_INVALID:FileNotFoundError"]
