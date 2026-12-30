"""Audit and compile the authored asset-layer constraints for one Shot.

The asset package used to carry rich constraints in the director rehearsal while
the adapter snapshot only carried a short hand-written summary.  This module is
the boundary check between those two surfaces.  It is deliberately offline and
does not submit, upload, or mutate a provider request.

The compiler keeps authored text intact, adds timing and source provenance, and
returns a report that can be attached to a preview approval.  A request is
blocked when the selected prompt is stale, reference bytes drift, or a required
constraint is absent from the request.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping


_STALE_TOKENS = (
    "stale",
    "recompile",
    "not_compiled",
    "invalidated",
    "authored_not_recompiled",
    "needs_recompile",
)
_PLACEHOLDERS = {"", "none", "null", "unknown", "not_evaluated", "pending"}
_FRESH_STATE_TOKENS = {"current", "fresh", "compiled", "ready_for_preview", "ready"}
_AUDIT_SOURCE_KEYS = (
    "director_draft",
    "director_preflight",
    "typed_reference_package",
    "selected_compile",
    "asset_manifest",
)
_STRUCTURED_PERFORMANCE_FIELDS = {
    "character_id",
    "screen_identity",
    "role",
    "visibility",
    "offscreen_reason",
    "phase",
    "intensity",
}
_STRUCTURED_DIALOGUE_FIELDS = {"speaker_id", "language", "kind", "on_screen"}
_STRUCTURED_CAMERA_FIELDS = {"position_lock", "orientation_lock"}
_STRUCTURED_ENUM_VALUES = {
    "true",
    "false",
    "static",
    "forbid",
    "locked",
    "locked-off",
    "semantic_prompt_allowed",
    "fictional-only",
    "realist-look",
    "no-brand-text",
    "split-balance",
    "required_change=true",
}
_VERIFICATION_BOUND_TEXTS = {
    "fictional-only",
    "split-balance",
    "same-task-fairness",
    "no-strawman-developer",
    "non_protagonist_comparison_pair",
}
_PROVIDER_CONSUMED_TEXTS = {
    "realist-look",
    "no-brand-text",
    "skydive-visible",
    "doubao-failure-visible",
    "act2-state-anchors",
}


def _constraint_mode(atom: "ConstraintAtom") -> str:
    normalized = _norm(atom.text)
    if normalized in _VERIFICATION_BOUND_TEXTS:
        return "verification_bound"
    if normalized in _PROVIDER_CONSUMED_TEXTS:
        return "provider_consumed"
    if _representation_type(atom) == "audit_only":
        return "audit_only"
    return "provider_consumed"


def _creative_audit_only(atom: "ConstraintAtom") -> bool:
    return _constraint_mode(atom) in {"provider_consumed", "verification_bound"} and _representation_type(atom) == "audit_only"


def classify_constraint_mode(text: str) -> str:
    """Classify a creative constraint while retaining both input and output duties."""
    normalized = _norm(text)
    if normalized in _VERIFICATION_BOUND_TEXTS:
        return "verification_bound"
    if normalized in _PROVIDER_CONSUMED_TEXTS:
        return "provider_consumed"
    return "unclassified"


def build_dual_gate(
    atoms: Iterable[ConstraintAtom],
    *,
    representations: Mapping[str, str] | None = None,
    payload_fidelity_status: str = "NOT_EVALUATED",
    payload_fidelity_scope: str = "offline_pre_transport",
    request_hash: str | None = None,
    constraint_package_hash: str | None = None,
    payload_fidelity_receipt: Mapping[str, Any] | None = None,
    semantic_review_receipt: Mapping[str, Any] | None = None,
    revision_child_hash: str | None = None,
    exact_output_sha256: str | None = None,
    semantic_verdict: str = "NOT_EVALUATED",
) -> dict[str, Any]:
    """Separate preview-level payload consumption from production acceptance."""
    representations = representations or {}
    rows = []
    missing_provider = []
    for atom in atoms:
        mode = classify_constraint_mode(atom.text)
        representation = representations.get(atom.constraint_id, _representation_type(atom))
        if representation not in {"prompt", "structured_binding", "dialogue_binding", "audio_binding", "reference_binding"}:
            missing_provider.append(atom.constraint_id)
        elif mode in {"provider_consumed", "verification_bound"} and representation == "audit_only":
            missing_provider.append(atom.constraint_id)
        rows.append({
            "constraint_id": atom.constraint_id,
            "text": atom.text,
            "mode": mode,
            "representation": representation,
            "provider_input_required": mode in {"provider_consumed", "verification_bound"},
            "exact_output_verification_required": mode in {"provider_consumed", "verification_bound"},
        })
    receipt = payload_fidelity_receipt or {}
    receipt_ok = (
        isinstance(receipt, Mapping)
        and receipt.get("status") == "PASS"
        and receipt.get("binding_scope") == "transport_wire"
        and bool(receipt.get("wire_body_sha256"))
        and (request_hash is None or receipt.get("request_hash") == request_hash)
        and (constraint_package_hash is None or receipt.get("constraint_package_hash") == constraint_package_hash)
    )
    provider_ok = (
        not missing_provider
        and payload_fidelity_status == "PASS"
        and payload_fidelity_scope == "transport_wire"
        and receipt_ok
    )
    semantic = semantic_review_receipt or {}
    semantic_ok = (
        isinstance(semantic, Mapping)
        and semantic.get("status", semantic.get("verdict")) == "PASS"
        and bool(exact_output_sha256)
        and semantic.get("output_sha256") == exact_output_sha256
        and (request_hash is None or semantic.get("request_hash") == request_hash)
        and (constraint_package_hash is None or semantic.get("constraint_package_hash") == constraint_package_hash)
        and semantic.get("viewing_mode", "full_playback") == "full_playback"
        and semantic.get("audio_reviewed", True) is True
    )
    production_ok = provider_ok and semantic_ok and bool(exact_output_sha256) and semantic_verdict == "PASS"
    return {
        "constraint_modes": rows,
        "provider_consumption_gate": {
            "status": "PASS" if provider_ok else "BLOCKED",
            "preview_level_call_allowed": provider_ok,
            "missing_constraint_ids": missing_provider,
            "payload_fidelity_status": payload_fidelity_status,
            "payload_fidelity_scope": payload_fidelity_scope,
            "payload_receipt_ok": receipt_ok,
        },
        "production_submission_gate": {
            "status": "PASS" if production_ok else "BLOCKED",
            "exact_output_sha256": exact_output_sha256,
            "semantic_verdict": semantic_verdict,
            "semantic_receipt_ok": semantic_ok,
        },
    }


def _field_name(source_path: str) -> str:
    return source_path.rsplit(".", 1)[-1].split("[", 1)[0]


def _representation_type(atom: "ConstraintAtom") -> str:
    """Classify where an authored atom must be represented.

    The authored ledger is deliberately broader than a provider prompt. Asset
    IDs, coverage IDs, typed timeline metadata and internal role enums remain
    structured evidence or audit-only data. Only model-executable prose is
    emitted into ``native_prompt``.
    """

    path = atom.source_path
    field = _field_name(path)
    if atom.category == "authored_intent":
        return "audit_only"
    if atom.category == "coverage":
        return "audit_only"
    if atom.category == "reference_duty":
        return "reference_binding"
    if atom.category == "dialogue_timeline":
        return "dialogue_binding"
    if atom.category == "continuity" and ".shot.continuity_constraints" in path:
        return "audit_only"
    if atom.category == "performance" and field in _STRUCTURED_PERFORMANCE_FIELDS:
        return "structured_binding"
    if atom.category == "dialogue" and field in _STRUCTURED_DIALOGUE_FIELDS:
        return "dialogue_binding"
    if atom.category == "audio" and field == "native_sound_required":
        return "audio_binding"
    if atom.category == "audio" and field == "speaker_id":
        return "audio_binding"
    if atom.category == "camera" and field in _STRUCTURED_CAMERA_FIELDS:
        return "structured_binding"
    if _norm(atom.text) in _STRUCTURED_ENUM_VALUES:
        return "structured_binding"
    if atom.category == "identity" and _norm(atom.text) == "bounded_variation":
        return "audit_only"
    if atom.category == "scene" and _norm(atom.text) in {"未定", "unspecified"}:
        return "audit_only"
    return "prompt"


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def _clean(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if value and value.lower() not in _PLACEHOLDERS else None


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def _valid_sha256(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _mapping(value: Any) -> Mapping[str, Any] | None:
    return value if isinstance(value, Mapping) else None


def _prompt_line_matches(prompt: str, text: str) -> bool:
    """Require an authored atom to occupy a compiled prompt line.

    Substring matching lets a short value such as ``1s`` pass because it occurs
    inside ``11s``.  The compiler emits one bullet per atom, so line matching
    gives us an explicit, deterministic boundary while still accepting event
    marker suffixes such as ``[failure@11s]``.
    """

    return _prompt_line_for_atom(prompt, text) is not None


def _prompt_line_for_atom(prompt: str, text: str) -> str | None:
    matches = _prompt_lines_for_atom(prompt, text)
    return matches[0] if matches else None


def _prompt_lines_for_atom(prompt: str, text: str) -> list[str]:
    expected = _norm(text)
    if not expected:
        return []
    matches: list[str] = []
    for raw_line in prompt.splitlines():
        authored_line = raw_line.strip()
        if authored_line.startswith("-"):
            authored_line = authored_line[1:].strip()
        text_line = re.sub(r"\s*\[[^\]]*\]\s*$", "", authored_line).strip()
        if _norm(authored_line) == expected or _norm(text_line) == expected:
            matches.append(authored_line)
    return matches


def _prompt_markers(line: str) -> set[str]:
    match = re.search(r"\[([^\]]*)\]\s*$", line)
    if not match:
        return set()
    return {_norm(item) for item in match.group(1).split(",") if _norm(item)}


@dataclass(frozen=True)
class ConstraintAtom:
    constraint_id: str
    source_path: str
    text: str
    category: str
    required: bool = True
    markers: tuple[str, ...] = ()


def _add(
    atoms: list[ConstraintAtom],
    seen: set[tuple[str, str]],
    *,
    source_path: str,
    text: Any,
    category: str,
    required: bool = True,
    markers: Iterable[str] = (),
) -> None:
    value = _clean(text)
    if value is None:
        return
    key = (source_path, _norm(value))
    if key in seen:
        return
    seen.add(key)
    atoms.append(
        ConstraintAtom(
            constraint_id=source_path,
            source_path=source_path,
            text=value,
            category=category,
            required=required,
            markers=tuple(m for m in markers if _clean(m)),
        )
    )


def _add_mapping_fields(
    atoms: list[ConstraintAtom],
    seen: set[tuple[str, str]],
    mapping: Mapping[str, Any] | None,
    prefix: str,
    category: str,
    fields: Iterable[str],
) -> None:
    if not isinstance(mapping, Mapping):
        return
    for field in fields:
        value = mapping.get(field)
        if isinstance(value, bool):
            if value:
                _add(
                    atoms,
                    seen,
                    source_path=f"{prefix}.{field}",
                    text=f"{field}=true",
                    category=category,
                )
        elif isinstance(value, (list, tuple)):
            for index, item in enumerate(value):
                _add(
                    atoms,
                    seen,
                    source_path=f"{prefix}.{field}[{index}]",
                    text=item,
                    category=category,
                )
        else:
            _add(
                atoms,
                seen,
                source_path=f"{prefix}.{field}",
                text=value,
                category=category,
            )


def _row_for_unit(draft: Mapping[str, Any], unit_id: str) -> Mapping[str, Any]:
    rows = draft.get("rows")
    if not isinstance(rows, list):
        raise ValueError("director draft must contain a rows array")
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        shot = row.get("shot")
        if isinstance(shot, Mapping) and (
            row.get("occurrence_id") == unit_id
            or shot.get("shot_id") == unit_id
        ):
            return row
    raise ValueError(f"unknown occurrence or shot id: {unit_id}")


def _preflight_for_unit(
    preflight: Mapping[str, Any] | None, row: Mapping[str, Any]
) -> Mapping[str, Any] | None:
    if not isinstance(preflight, Mapping):
        return None
    shots = preflight.get("shots")
    if not isinstance(shots, Mapping):
        return None
    occurrence = row.get("occurrence_id")
    shot_id = (row.get("shot") or {}).get("shot_id")
    return shots.get(occurrence) or shots.get(shot_id)


def collect_constraints(
    draft: Mapping[str, Any],
    *,
    unit_id: str,
    preflight: Mapping[str, Any] | None = None,
    typed_package: Mapping[str, Any] | None = None,
) -> tuple[ConstraintAtom, ...]:
    """Collect constraints from the authored draft and rehearsal evidence.

    This function does not infer creative choices.  It only promotes text that
    already exists in an authored source into explicit, traceable atoms.
    """

    row = _row_for_unit(draft, unit_id)
    shot = row.get("shot") if isinstance(row.get("shot"), Mapping) else {}
    generation = (
        row.get("generation") if isinstance(row.get("generation"), Mapping) else {}
    )
    intent = (
        generation.get("generation_intent")
        if isinstance(generation.get("generation_intent"), Mapping)
        else {}
    )
    atoms: list[ConstraintAtom] = []
    seen: set[tuple[str, str]] = set()

    _add(atoms, seen, source_path=f"rows[{unit_id}].shot.intent", text=shot.get("intent"), category="authored_intent")
    for index, value in enumerate(shot.get("continuity_constraints", ()) or ()):
        _add(
            atoms,
            seen,
            source_path=f"rows[{unit_id}].shot.continuity_constraints[{index}]",
            text=value,
            category="continuity",
        )
    for index, role in enumerate(shot.get("required_asset_roles", ()) or ()):
        if not isinstance(role, Mapping):
            continue
        _add(
            atoms,
            seen,
            source_path=f"rows[{unit_id}].shot.required_asset_roles[{index}].role",
            text=role.get("role"),
            category="reference_duty",
        )
        asset_ids = role.get("asset_ids")
        if not isinstance(asset_ids, (list, tuple)):
            asset_ids = ()
        for asset_index, asset_id in enumerate(asset_ids):
            _add(
                atoms,
                seen,
                source_path=f"rows[{unit_id}].shot.required_asset_roles[{index}].asset_ids[{asset_index}]",
                text=asset_id,
                category="reference_duty",
            )

    _add_mapping_fields(
        atoms,
        seen,
        intent.get("open_state"),
        f"rows[{unit_id}].generation.generation_intent.open_state",
        "state",
        ("state_text",),
    )
    _add_mapping_fields(
        atoms,
        seen,
        intent.get("close_state"),
        f"rows[{unit_id}].generation.generation_intent.close_state",
        "state",
        ("state_text", "required_change"),
    )
    for name, fields, category in (
        ("identity_continuity", ("preservation", "allowed_variation"), "identity"),
        ("scene_continuity", ("time_of_day", "mood", "state_constraints"), "scene"),
        ("space_continuity", ("subject_position", "screen_direction", "entrance_state", "exit_state", "crossing_policy"), "space"),
        ("axis_continuity", ("camera_axis", "framing_continuity", "crossing_policy"), "axis"),
        ("subject_action", ("start_state", "progression"), "action"),
        ("motion_envelope", ("onset", "peak", "settle", "direction", "amplitude_class"), "motion"),
        ("pacing", ("cadence", "tempo_class", "shot_duration_seconds"), "timing"),
        ("camera_intent", ("movement", "stability", "framing_intent"), "camera"),
        ("camera_endpoint", ("start_framing", "end_framing", "position_lock", "orientation_lock"), "camera"),
    ):
        _add_mapping_fields(
            atoms,
            seen,
            intent.get(name),
            f"rows[{unit_id}].generation.generation_intent.{name}",
            category,
            fields,
        )
    endpoint = (intent.get("subject_action") or {}).get("endpoint")
    _add_mapping_fields(
        atoms,
        seen,
        endpoint,
        f"rows[{unit_id}].generation.generation_intent.subject_action.endpoint",
        "action",
        ("state_text", "required_change"),
    )

    performance = intent.get("performance_intent")
    _add_mapping_fields(
        atoms,
        seen,
        performance,
        f"rows[{unit_id}].generation.generation_intent.performance_intent",
        "performance",
        ("trigger", "visible_response", "gaze_target", "body_behavior", "hand_behavior", "terminal_performance_state"),
    )
    if isinstance(performance, Mapping):
        for actor_index, actor in enumerate(performance.get("character_directions", ()) or ()):
            if not isinstance(actor, Mapping):
                continue
            prefix = f"rows[{unit_id}].generation.generation_intent.performance_intent.character_directions[{actor_index}]"
            _add_mapping_fields(atoms, seen, actor, prefix, "performance", ("character_id", "screen_identity", "role", "visibility", "offscreen_reason"))
            for beat_index, beat in enumerate(actor.get("beats", ()) or ()):
                if not isinstance(beat, Mapping):
                    continue
                _add_mapping_fields(
                    atoms,
                    seen,
                    beat,
                    f"{prefix}.beats[{beat_index}]",
                    "performance",
                    ("phase", "trigger", "emotion", "intensity", "facial_expression", "gaze_target", "breathing", "body_behavior"),
                )

    dialogue = intent.get("dialogue_intent")
    if isinstance(dialogue, Mapping) and dialogue.get("mode") not in (None, "none"):
        _add_mapping_fields(
            atoms,
            seen,
            dialogue,
            f"rows[{unit_id}].generation.generation_intent.dialogue_intent",
            "dialogue",
            ("language", "speaker_id", "verbatim_text", "start_seconds", "end_seconds", "on_screen", "response_obligation"),
        )
    music = intent.get("music_intent")
    if isinstance(music, Mapping) and music.get("mode") != "none":
        _add_mapping_fields(atoms, seen, music, f"rows[{unit_id}].generation.generation_intent.music_intent", "audio", ("mode", "instrumentation", "tempo_rhythm", "dynamics"))

    rehearsal = _preflight_for_unit(preflight, row)
    if isinstance(rehearsal, Mapping):
        coverage = rehearsal.get("coverage_unit")
        if isinstance(coverage, Mapping):
            for index, constraint_id in enumerate(coverage.get("constraint_ids", ()) or ()):
                _add(atoms, seen, source_path=f"director-preflight.shots.{row.get('occurrence_id')}.coverage_unit.constraint_ids[{index}]", text=constraint_id, category="coverage")
        for index, event in enumerate(rehearsal.get("events", ()) or ()):
            if not isinstance(event, Mapping) or event.get("priority") != "required":
                continue
            prefix = f"director-preflight.shots.{row.get('occurrence_id')}.events[{index}]"
            _add(atoms, seen, source_path=f"{prefix}.visual_state", text=event.get("visual_state"), category="event", markers=(f"{event.get('event_id')}@{event.get('at_seconds')}s",))
            _add(atoms, seen, source_path=f"{prefix}.purpose", text=event.get("purpose"), category="event")
        camera = rehearsal.get("camera")
        if isinstance(camera, Mapping):
            for name in ("intent", "endpoint", "staging", "axis"):
                value = camera.get(name)
                if isinstance(value, Mapping):
                    _add_mapping_fields(atoms, seen, value, f"director-preflight.shots.{row.get('occurrence_id')}.camera.{name}", "camera", value.keys())

    if isinstance(typed_package, Mapping):
        shot_id = (shot or {}).get("shot_id")
        timeline = (typed_package.get("dialogue_timeline_contract") or {}).get("units", {})
        if isinstance(timeline, Mapping) and isinstance(timeline.get(shot_id), list):
            for index, item in enumerate(timeline[shot_id]):
                if isinstance(item, Mapping):
                    prefix = f"typed-reference-package.dialogue_timeline_contract.units.{shot_id}[{index}]"
                    _add_mapping_fields(atoms, seen, item, prefix, "dialogue_timeline", ("start", "end", "speaker_id", "kind", "text", "on_screen"))
        sound = (typed_package.get("sound_performance_units") or {}).get(shot_id)
        if isinstance(sound, Mapping):
            prefix = f"typed-reference-package.sound_performance_units.{shot_id}"
            _add_mapping_fields(atoms, seen, sound, prefix, "audio", ("native_sound_required", "ambience", "mechanical"))
            for index, speaker in enumerate(sound.get("speakers", ()) or ()):
                if not isinstance(speaker, Mapping):
                    continue
                _add_mapping_fields(atoms, seen, speaker, f"{prefix}.speakers[{index}]", "dialogue", ("speaker_id", "language", "script_text", "on_screen"))
            for index, control in enumerate(sound.get("delivery_controls", ()) or ()):
                if isinstance(control, Mapping):
                    _add_mapping_fields(atoms, seen, control, f"{prefix}.delivery_controls[{index}]", "audio", control.keys())

    return tuple(atoms)


def _display_line(atom: ConstraintAtom) -> str:
    marker = f" [{', '.join(atom.markers)}]" if atom.markers else ""
    return f"- {atom.text}{marker}"


def compile_constraint_prompt(
    *,
    base_prompt: str,
    atoms: Iterable[ConstraintAtom],
    unit_id: str,
) -> tuple[str, tuple[dict[str, Any], ...]]:
    """Create a provider-neutral prose block without dropping authored facts."""

    atoms = tuple(atoms)
    base_prompt = (base_prompt or "").split("\n\n[Asset layer contract", 1)[0].strip()
    lines = [
        base_prompt.strip(),
        "",
        f"[Asset layer contract · unit {unit_id}]",
        "以下是从已声明导演输入中提取的 provider 可执行控制句。资产绑定、审计 ID 和内部枚举保留在结构化 constraint ledger，不在此处展开。",
    ]
    emitted: set[tuple[str, tuple[str, ...]]] = set()
    for category in ("authored_intent", "state", "event", "performance", "camera", "axis", "space", "action", "timing", "dialogue_timeline", "dialogue", "audio", "continuity", "reference_duty", "coverage", "identity", "scene", "motion"):
        group = [
            atom for atom in atoms
            if atom.category == category and _representation_type(atom) == "prompt"
        ]
        if not group:
            continue
        lines.append(f"{category} constraints:")
        for atom in group:
            key = (_norm(atom.text), atom.markers)
            if key in emitted:
                continue
            emitted.add(key)
            lines.append(_display_line(atom))
    prompt = "\n".join(lines).strip() + "\n"
    coverage = tuple(
        {
            "constraint_id": atom.constraint_id,
            "source_path": atom.source_path,
            "category": atom.category,
            "required": atom.required,
            "text": atom.text,
            "markers": list(atom.markers),
            "representation_type": _representation_type(atom),
            "status": "COMPILED_PROMPT" if _representation_type(atom) == "prompt" else "STRUCTURED_REQUIRED",
        }
        for atom in atoms
    )
    return prompt, coverage


def _asset_sha_by_id(asset_manifest: Mapping[str, Any] | None) -> dict[str, str]:
    if not isinstance(asset_manifest, Mapping):
        return {}
    assets = asset_manifest.get("assets")
    if not isinstance(assets, list):
        return {}
    result: dict[str, str] = {}
    for item in assets:
        if isinstance(item, Mapping) and isinstance(item.get("asset_id"), str) and isinstance(item.get("sha256"), str):
            result[item["asset_id"]] = item["sha256"]
    return result


def _derive_expected_asset_ids(
    draft: Mapping[str, Any],
    *,
    unit_id: str | None,
    asset_manifest: Mapping[str, Any] | None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Resolve required asset roles once for every audit entry point."""

    rows = draft.get("rows") if isinstance(draft, Mapping) else None
    if not isinstance(rows, list):
        return (), ("REQUIRED_ASSET_ROLES_INVALID",) if rows is not None else ()
    row: Mapping[str, Any] | None = None
    if unit_id:
        try:
            row = _row_for_unit(draft, unit_id)
        except ValueError:
            return (), ("REQUIRED_ASSET_ROLES_INVALID",)
    elif len(rows) == 1 and isinstance(rows[0], Mapping):
        row = rows[0]
    if row is None:
        return (), ("REQUIRED_ASSET_ROLES_INVALID",) if rows else ()
    shot = row.get("shot") if isinstance(row.get("shot"), Mapping) else {}
    roles = shot.get("required_asset_roles")
    if roles is None:
        return (), ()
    if not isinstance(roles, list):
        return (), ("REQUIRED_ASSET_ROLES_INVALID",)
    raw_ids: list[str] = []
    errors: list[str] = []
    for role in roles:
        if not isinstance(role, Mapping):
            errors.append("REQUIRED_ASSET_IDS_INVALID")
            continue
        asset_ids = role.get("asset_ids")
        if not isinstance(asset_ids, (list, tuple)):
            errors.append("REQUIRED_ASSET_IDS_INVALID")
            continue
        for asset_id in asset_ids:
            if not isinstance(asset_id, str) or not _clean(asset_id):
                errors.append("REQUIRED_ASSET_IDS_INVALID")
            else:
                raw_ids.append(asset_id)
    manifest_assets = asset_manifest.get("assets") if isinstance(asset_manifest, Mapping) else None
    path_to_id = {
        asset.get("artifact_path"): asset.get("asset_id")
        for asset in manifest_assets or ()
        if isinstance(asset, Mapping)
        and isinstance(asset.get("artifact_path"), str)
        and isinstance(asset.get("asset_id"), str)
    } if isinstance(manifest_assets, list) else {}
    resolved = tuple(dict.fromkeys(path_to_id.get(item, item) for item in raw_ids))
    return resolved, tuple(dict.fromkeys(errors))


def _structured_atom_status(
    atom: ConstraintAtom,
    *,
    selected_compile: Mapping[str, Any],
    typed_package: Mapping[str, Any] | None,
    reference_order: list[Any],
) -> str:
    representation = _representation_type(atom)
    if representation == "audit_only":
        return "AUDIT_ONLY"
    if representation == "reference_binding":
        return "STRUCTURED_BOUND" if reference_order else "MISSING_FROM_BINDING"
    if representation in {"dialogue_binding", "audio_binding"}:
        if not isinstance(typed_package, Mapping):
            return "MISSING_FROM_BINDING"
        if representation == "dialogue_binding":
            present = isinstance(typed_package.get("dialogue_timeline_contract"), Mapping)
        else:
            present = isinstance(typed_package.get("sound_performance_units"), Mapping)
        return "STRUCTURED_BOUND" if present else "MISSING_FROM_BINDING"
    return "STRUCTURED_BOUND" if isinstance(typed_package, Mapping) else "MISSING_FROM_BINDING"


def audit_selected_compile(
    *,
    draft: Mapping[str, Any],
    selected_compile: Mapping[str, Any],
    atoms: Iterable[ConstraintAtom],
    asset_manifest: Mapping[str, Any] | None = None,
    typed_package: Mapping[str, Any] | None = None,
    expected_asset_ids: Iterable[str] | None = None,
    unit_id: str | None = None,
) -> dict[str, Any]:
    """Audit an existing selected request against source atoms and exact bytes."""

    atoms = tuple(atoms)
    selected = _mapping(selected_compile) or {}
    reasons: list[str] = []
    request_projection = _mapping(selected.get("request_projection"))
    if request_projection is None:
        reasons.append("REQUEST_PROJECTION_INVALID")
    prompt = (request_projection or {}).get("native_prompt") or ""
    if not isinstance(prompt, str):
        reasons.append("NATIVE_PROMPT_INVALID")
        prompt = ""
    reference_order_for_coverage = (request_projection or {}).get("reference_order")
    if not isinstance(reference_order_for_coverage, list):
        reference_order_for_coverage = []
    coverage = []
    missing = []
    for atom in atoms:
        representation = _representation_type(atom)
        if representation == "prompt":
            matched_lines = _prompt_lines_for_atom(prompt, atom.text)
            expressed = bool(matched_lines)
            if expressed and atom.markers:
                required_markers = {_norm(marker) for marker in atom.markers}
                expressed = any(required_markers.issubset(_prompt_markers(line)) for line in matched_lines)
            status = "EXPRESSED" if expressed else "MISSING_FROM_REQUEST"
        else:
            status = _structured_atom_status(
                atom,
                selected_compile=selected,
                typed_package=typed_package,
                reference_order=reference_order_for_coverage,
            )
        row = {
            "constraint_id": atom.constraint_id,
            "source_path": atom.source_path,
            "category": atom.category,
            "required": atom.required,
            "text": atom.text,
            "markers": list(atom.markers),
            "representation_type": representation,
            "status": status,
        }
        coverage.append(row)
        if atom.required and status in {"MISSING_FROM_REQUEST", "MISSING_FROM_BINDING"}:
            missing.append(atom.constraint_id)

    stale_values: list[str] = []
    for path, value in (
        ("status", selected.get("status")),
        ("compile_freshness", selected.get("compile_freshness")),
        ("asset_layer_compile.status", (_mapping(selected.get("asset_layer_compile")) or {}).get("status")),
        ("asset_layer_compile.compile_freshness", (_mapping(selected.get("asset_layer_compile")) or {}).get("compile_freshness")),
        ("dialogue_timeline_status", selected.get("dialogue_timeline_status")),
    ):
        value_text = _clean(value)
        if value_text and any(token in value_text.casefold() for token in _STALE_TOKENS):
            stale_values.append(f"{path}={value_text}")
    if stale_values:
        reasons.append("STALE_COMPILE")
    if not atoms:
        reasons.append("NO_AUTHORED_CONSTRAINTS")
    if not _clean(prompt):
        reasons.append("EMPTY_NATIVE_PROMPT")
    state_values = [
        selected.get("status"),
        selected.get("compile_freshness"),
        (_mapping(selected.get("asset_layer_compile")) or {}).get("status"),
        (_mapping(selected.get("asset_layer_compile")) or {}).get("compile_freshness"),
    ]
    present_states = [_clean(value) for value in state_values if _clean(value)]
    if not present_states:
        reasons.append("COMPILE_STATE_MISSING")
    elif any(
        value.casefold() not in _FRESH_STATE_TOKENS
        and not any(token in value.casefold() for token in _STALE_TOKENS)
        for value in present_states
    ):
        reasons.append("COMPILE_STATE_UNKNOWN")
    if missing:
        if any(item["status"] == "MISSING_FROM_BINDING" for item in coverage):
            reasons.append("MISSING_FROM_BINDING")
        if any(item["status"] == "MISSING_FROM_REQUEST" for item in coverage):
            reasons.append("MISSING_FROM_REQUEST")

    expected_sha = _asset_sha_by_id(asset_manifest)
    if asset_manifest is not None and (
        not isinstance(asset_manifest, Mapping)
        or not isinstance(asset_manifest.get("assets"), list)
    ):
        reasons.append("ASSET_MANIFEST_SHAPE_INVALID")
    manifest_sha_invalid = [
        item.get("asset_id")
        for item in (asset_manifest.get("assets", ()) if isinstance(asset_manifest, Mapping) and isinstance(asset_manifest.get("assets"), list) else ())
        if isinstance(item, Mapping) and isinstance(item.get("asset_id"), str)
        and not _valid_sha256(item.get("sha256"))
    ]
    if manifest_sha_invalid:
        reasons.append("ASSET_MANIFEST_SHA_INVALID")
    refs = request_projection.get("reference_order") if request_projection is not None else None
    if not isinstance(refs, list):
        refs = []
        reasons.append("REFERENCE_ORDER_INVALID")
    ref_drift: list[dict[str, str]] = []
    for ref in refs:
        if not isinstance(ref, Mapping):
            ref_drift.append({"asset_id": "<invalid>", "selected_sha256": "INVALID", "actual_sha256": "INVALID"})
            continue
        asset_id = ref.get("asset_id")
        selected_sha = ref.get("asset_sha256")
        actual_sha = expected_sha.get(asset_id)
        if not actual_sha:
            ref_drift.append({"asset_id": asset_id, "selected_sha256": selected_sha, "actual_sha256": "MISSING"})
        elif not _valid_sha256(selected_sha) or selected_sha != actual_sha:
            ref_drift.append({"asset_id": asset_id, "selected_sha256": selected_sha, "actual_sha256": actual_sha})
    if ref_drift:
        reasons.append("REFERENCE_SHA_DRIFT")
    selected_asset_ids = {
        ref.get("asset_id") for ref in refs if isinstance(ref, Mapping) and isinstance(ref.get("asset_id"), str)
    }
    derived_asset_ids, asset_shape_errors = _derive_expected_asset_ids(
        draft, unit_id=unit_id, asset_manifest=asset_manifest
    )
    reasons.extend(asset_shape_errors)
    if expected_asset_ids is None:
        expected_asset_ids = derived_asset_ids
    expected_asset_ids = {item for item in expected_asset_ids if isinstance(item, str)}
    if not expected_asset_ids and atoms:
        reasons.append("REFERENCE_EXPECTATIONS_MISSING")
    missing_assets = sorted(expected_asset_ids - selected_asset_ids)
    if missing_assets:
        reasons.append("REFERENCE_BINDING_MISSING")

    package_hash = typed_package.get("package_hash") if isinstance(typed_package, Mapping) else None
    selected_hash = selected.get("reference_package_hash")
    if not _valid_sha256(package_hash) or not _valid_sha256(selected_hash):
        reasons.append("REFERENCE_PACKAGE_HASH_MISSING_OR_INVALID")
    elif package_hash != selected_hash:
        reasons.append("REFERENCE_PACKAGE_HASH_DRIFT")

    return {
        "decision": "blocked" if reasons else "pass",
        "can_submit": not reasons,
        "reasons": list(dict.fromkeys(reasons)),
        "stale_values": stale_values,
        "missing_constraint_ids": missing,
        "reference_sha_drift": ref_drift,
        "missing_reference_asset_ids": missing_assets,
        "reference_package_hash": {"selected": selected_hash, "current": package_hash},
        "constraint_coverage": coverage,
        "source_atom_count": len(atoms),
        "expressed_constraint_count": sum(item["status"] == "EXPRESSED" for item in coverage),
        "structured_bound_constraint_count": sum(item["status"] == "STRUCTURED_BOUND" for item in coverage),
        "audit_only_constraint_count": sum(item["status"] == "AUDIT_ONLY" for item in coverage),
    }


class AssetConstraintBlocked(ValueError):
    """Raised when a constraint audit cannot authorize a submission."""


def require_submit_allowed(report: Mapping[str, Any]) -> None:
    """Fail closed for callers that are about to submit a provider request."""

    blockers: list[str] = []
    if not isinstance(report, Mapping):
        blockers.append("REPORT_INVALID")
    elif report.get("schema_version") != "asset-constraint-audit/1":
        blockers.append("REPORT_SCHEMA_INVALID")
    else:
        source_hashes = report.get("source_hashes")
        if not isinstance(source_hashes, Mapping) or any(
            not _valid_sha256(source_hashes.get(key)) for key in _AUDIT_SOURCE_KEYS
        ):
            blockers.append("REPORT_SOURCE_HASHES_INVALID")
        selected_audit = report.get("selected_compile_audit")
        if not isinstance(selected_audit, Mapping):
            blockers.append("REPORT_SELECTED_AUDIT_MISSING")
        elif selected_audit.get("decision") != "pass" or selected_audit.get("can_submit") is not True:
            blockers.append("REPORT_SELECTED_AUDIT_BLOCKED")
        coverage = report.get("constraint_coverage")
        if not isinstance(coverage, list) or not coverage or any(
            not isinstance(item, Mapping)
            or item.get("status") not in {"EXPRESSED", "STRUCTURED_BOUND", "AUDIT_ONLY"}
            for item in coverage
        ):
            blockers.append("REPORT_CONSTRAINT_COVERAGE_INVALID")
        report_blockers = report.get("blockers")
        if report_blockers not in (None, [], ()):
            if not isinstance(report_blockers, (list, tuple)):
                blockers.append("REPORT_BLOCKERS_INVALID")
            elif report_blockers:
                blockers.append("REPORT_HAS_BLOCKERS")
        if report.get("can_submit") is not True or report.get("decision") != "pass":
            raw_blockers = report.get("blockers") or report.get("reasons") or ("UNKNOWN",)
            if not isinstance(raw_blockers, (list, tuple)):
                blockers.append("REPORT_BLOCKERS_INVALID")
            else:
                blockers.extend(str(item) for item in raw_blockers)
    if blockers:
        blockers = list(dict.fromkeys(blockers))
        raise AssetConstraintBlocked("asset constraint gate blocked submission: " + ", ".join(map(str, blockers)))


def _expected_asset_ids(draft: Mapping[str, Any], unit_id: str) -> tuple[str, ...]:
    row = _row_for_unit(draft, unit_id)
    shot = row.get("shot") if isinstance(row.get("shot"), Mapping) else {}
    values: list[str] = []
    for role in shot.get("required_asset_roles", ()) or ():
        if isinstance(role, Mapping):
            asset_ids = role.get("asset_ids")
            if isinstance(asset_ids, (list, tuple)):
                values.extend(item for item in asset_ids if isinstance(item, str))
    return tuple(dict.fromkeys(values))


def audit_package(
    *,
    draft: Mapping[str, Any],
    preflight: Mapping[str, Any],
    typed_package: Mapping[str, Any],
    selected_compile: Mapping[str, Any],
    asset_manifest: Mapping[str, Any],
    unit_id: str,
) -> dict[str, Any]:
    atoms = collect_constraints(
        draft,
        unit_id=unit_id,
        preflight=preflight,
        typed_package=typed_package,
    )
    selected = audit_selected_compile(
        draft=draft,
        selected_compile=selected_compile,
        atoms=atoms,
        asset_manifest=asset_manifest,
        typed_package=typed_package,
        unit_id=unit_id,
    )
    selected_projection = _mapping((_mapping(selected_compile) or {}).get("request_projection")) or {}
    base_prompt = selected_projection.get("native_prompt") or ""
    if not isinstance(base_prompt, str):
        base_prompt = ""
    compiled_prompt, compiled_coverage = compile_constraint_prompt(
        base_prompt=base_prompt,
        atoms=atoms,
        unit_id=unit_id,
    )
    representation_counts: dict[str, int] = {}
    for item in selected["constraint_coverage"]:
        key = str(item["representation_type"])
        representation_counts[key] = representation_counts.get(key, 0) + 1
    missing_categories = sorted({atom.category for atom in atoms if atom.required and not atom.text})
    return {
        "schema_version": "asset-constraint-audit/1",
        "unit_id": unit_id,
        "source_hashes": {
            "director_draft": sha256_json(draft),
            "director_preflight": sha256_json(preflight),
            "typed_reference_package": sha256_json(typed_package),
            "selected_compile": sha256_json(selected_compile),
            "asset_manifest": sha256_json(asset_manifest),
        },
        "decision": "blocked" if selected["reasons"] else "pass",
        "can_submit": selected["can_submit"],
        "blockers": selected["reasons"],
        "missing_categories": missing_categories,
        "source_atom_count": len(atoms),
        "selected_compile_audit": selected,
        "compiled_prompt": compiled_prompt,
        "constraint_coverage": selected["constraint_coverage"],
        "compiled_prompt_constraint_count": sum(
            item["representation_type"] == "prompt" for item in selected["constraint_coverage"]
        ),
        "structured_constraint_count": sum(
            item["representation_type"] != "prompt" for item in selected["constraint_coverage"]
        ),
        "provider_prompt_utf16_code_units": len(compiled_prompt.encode("utf-16-le")) // 2,
        "provider_prompt_line_count": len(compiled_prompt.splitlines()),
        "representation_counts": representation_counts,
        "constraint_ledger_hash": (_mapping(selected_compile) or {}).get("constraint_ledger_hash"),
        "next_action": "recompile_selected_adapter_request_and_obtain_fresh_preview_approval" if selected["reasons"] else "bind_preview_approval_to_this_constraint_contract",
    }


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft", type=Path, required=True)
    parser.add_argument("--preflight", type=Path, required=True)
    parser.add_argument("--typed-package", type=Path, required=True)
    parser.add_argument("--selected-compile", type=Path, required=True)
    parser.add_argument("--asset-manifest", type=Path, required=True)
    parser.add_argument("--unit", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        report = audit_package(
            draft=_load(args.draft),
            preflight=_load(args.preflight),
            typed_package=_load(args.typed_package),
            selected_compile=_load(args.selected_compile),
            asset_manifest=_load(args.asset_manifest),
            unit_id=args.unit,
        )
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        report = {
            "schema_version": "asset-constraint-audit/1",
            "unit_id": args.unit,
            "decision": "blocked",
            "can_submit": False,
            "blockers": [f"INPUT_INVALID:{type(exc).__name__}"],
            "error": str(exc),
            "next_action": "repair_input_files_and_rerun_offline_gate",
        }
    serialized = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(serialized, encoding="utf-8")
    else:
        print(serialized, end="")
    return 0 if report["can_submit"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
