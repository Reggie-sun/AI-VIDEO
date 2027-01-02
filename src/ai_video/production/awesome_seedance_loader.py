"""Pinned source and package loader for the awesome-seedance adapter.

This module only validates source and package bytes. It has no subprocess,
provider, Registry writer, Manifest writer or lifecycle code.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from pathlib import Path, PureWindowsPath
from typing import Any

from pydantic import ValidationError
import yaml

from ai_video.production.hashing import canonical_sha256
from ai_video.production.reference_planning_contracts import ReferenceRole
from .awesome_seedance_contracts import (
    AwesomeSeedancePackage,
    AwesomeSeedanceReference,
    AwesomeSeedanceShot,
    AwesomeSeedanceSourcePin,
    AwesomeSeedanceControlStructure,
    AwesomeSeedanceExtensionPlan,
    AwesomeSeedancePromptArtifact,
    AwesomeSeedanceProviderCapabilitySnapshot,
    AwesomeSeedanceSegmentHandoff,
)


class _NoDuplicateYamlLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in mapping:
                raise yaml.constructor.ConstructorError(
                    "while constructing a mapping", node.start_mark,
                    f"found duplicate key {key!r}", key_node.start_mark,
                )
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping

PINNED_REPOSITORY = "https://github.com/LearnPrompt/awesome-seedance"
PINNED_COMMIT = "67df3707a4f25f860088790fb0a74d8f99a50cbb"
PINNED_LICENSE = "MIT"
PACKAGE_SCHEMA = "awesome-seedance-package/1"
ADAPTER_VERSION = "awesome-seedance-canonical-adapter/1"

_ALLOWED_SOURCE_FILES = {
    "UPSTREAM.md",
    "LICENSE",
    "references/editable-template.md",
    "references/deliverables.md",
    "references/provider-capabilities.md",
    "references/qa-rubric.md",
}
_BANNED_SUFFIXES = {
    ".py", ".pyc", ".sh", ".bash", ".zsh", ".cjs", ".js", ".ts", ".tsx",
    ".exe", ".dll", ".so",
}
_BANNED_NAMES = {
    "validate_plan.py",
    "run-manifest.json",
    "manifest.json",
    "registry.json",
}
_MARKER_RE = re.compile(
    r"(?:\[\s*([A-Za-z0-9._:/-]+)\s*\]|\{\{\s*([A-Za-z0-9._:/-]+)\s*\}\}|<\s*([A-Za-z0-9._:/-]+)\s*>)"
)
_ROLE_ALIASES = {
    "identity": ReferenceRole.IDENTITY,
    "character": ReferenceRole.IDENTITY,
    "product": ReferenceRole.PRODUCT,
    "product_object": ReferenceRole.PRODUCT,
    "scene": ReferenceRole.SCENE,
    "scene_environment": ReferenceRole.SCENE,
    "style": ReferenceRole.STYLE,
    "style_lighting": ReferenceRole.STYLE,
    "composition": ReferenceRole.COMPOSITION,
    "storyboard": ReferenceRole.COMPOSITION,
    "layout": ReferenceRole.COMPOSITION,
    "keyframe": ReferenceRole.KEYFRAME,
    "temporal_keyframe": ReferenceRole.KEYFRAME,
    "pose": ReferenceRole.POSE,
    "action_pose": ReferenceRole.POSE,
    "motion": ReferenceRole.MOTION,
    "motion_camera_video": ReferenceRole.MOTION,
    "camera_view": ReferenceRole.CAMERA_VIEW,
    "camera_path": ReferenceRole.CAMERA_PATH,
    "blocking": ReferenceRole.BLOCKING,
    "physical_previsualization": ReferenceRole.BLOCKING,
    "graphics": ReferenceRole.GRAPHICS,
    "postproduction_graphics": ReferenceRole.GRAPHICS,
}
_LIFECYCLE_KEYS = {
    "manifest", "run_manifest", "registry", "status", "state", "phase", "submit",
    "poll", "fetch", "provider_call", "provider_request", "task_id", "resource_id",
    "receipt", "receipts", "lifecycle",
}


class AwesomeSeedanceAdapterError(ValueError):
    """Typed fail-closed error raised before any provider call."""


def _fail(message: str) -> None:
    raise AwesomeSeedanceAdapterError(message)


def _role(role: str) -> ReferenceRole:
    try:
        return _ROLE_ALIASES[role.strip().lower()]
    except KeyError:
        _fail(f"unsupported reference role: {role}")


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical_json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _safe_relative_path(value: object, label: str) -> Path:
    if not isinstance(value, str) or not value:
        _fail(f"{label} must be a non-empty relative path")
    if "\x00" in value:
        _fail(f"{label} contains a NUL byte")
    path = Path(value)
    windows_path = PureWindowsPath(value)
    if (
        path.is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or ".." in path.parts
        or path == Path(".")
        or not path.name
    ):
        _fail(f"{label} must be a clean project-relative path")
    if any(part in {"", "."} for part in path.parts):
        _fail(f"{label} contains an unsafe path component")
    if path.name.lower() in _BANNED_NAMES or path.suffix.lower() in _BANNED_SUFFIXES:
        _fail(f"{label} names a forbidden runtime or lifecycle file")
    return path


def _contained_file(root: Path, value: object, label: str) -> tuple[Path, bytes]:
    relative = _safe_relative_path(value, label)
    candidate = root / relative
    try:
        root_real = root.resolve(strict=True)
        candidate_real = candidate.resolve(strict=True)
    except OSError as exc:
        _fail(f"{label} cannot be resolved: {exc}")
    try:
        candidate_real.relative_to(root_real)
    except ValueError:
        _fail(f"{label} escapes package root")
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            _fail(f"{label} may not traverse a symlink")
    if not candidate.is_file() or candidate.is_symlink():
        _fail(f"{label} must name a regular file")
    try:
        payload = candidate.read_bytes()
    except OSError as exc:
        _fail(f"{label} cannot be read: {exc}")
    return relative, payload


def _reject_tree_symlinks(root: Path) -> None:
    if root.is_symlink():
        _fail("package root may not be a symlink")
    for path in root.rglob("*"):
        if path.is_symlink():
            _fail(f"package contains a symlink: {path.relative_to(root)}")


def _reject_runtime_files(root: Path) -> None:
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if relative.name.lower() in _BANNED_NAMES or relative.suffix.lower() in _BANNED_SUFFIXES:
            _fail(f"package contains a forbidden runtime or lifecycle file: {relative}")


def verify_pinned_awesome_seedance_source(source_root: Path | None = None) -> AwesomeSeedanceSourcePin:
    """Verify SOURCE.json, its allowlist, every file hash and MIT license."""

    root = source_root or Path(__file__).resolve().parents[3] / ".agents/skills/open-video/references/awesome-seedance"
    if not root.is_dir():
        _fail(f"pinned awesome-seedance source directory is missing: {root}")
    _reject_tree_symlinks(root)
    manifest_path = root / "SOURCE.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        _fail("pinned source SOURCE.json is missing or unsafe")
    try:
        manifest_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes)
    except (OSError, json.JSONDecodeError) as exc:
        _fail(f"SOURCE.json is malformed: {exc}")
    if not isinstance(manifest, dict):
        _fail("SOURCE.json must contain an object")
    if (
        manifest.get("repository") != PINNED_REPOSITORY
        or manifest.get("commit") != PINNED_COMMIT
        or manifest.get("license") != PINNED_LICENSE
    ):
        _fail("SOURCE.json does not match the pinned repository, commit or license")
    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        _fail("SOURCE.json files must be a non-empty list")
    actual_names = set()
    file_hashes: dict[str, str] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            _fail("SOURCE.json contains a malformed file entry")
        local_path = entry.get("local_path")
        if not isinstance(local_path, str) or local_path in actual_names:
            _fail("SOURCE.json contains a duplicate or invalid local_path")
        rel = _safe_relative_path(local_path, "SOURCE.json local_path")
        if str(rel) not in _ALLOWED_SOURCE_FILES:
            _fail(f"SOURCE.json file is outside the allowlist: {local_path}")
        actual_names.add(str(rel))
        expected = entry.get("sha256")
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            _fail(f"SOURCE.json hash is malformed for {local_path}")
        path = root / rel
        if not path.is_file() or path.is_symlink():
            _fail(f"pinned source file is missing or unsafe: {local_path}")
        actual = _sha256_bytes(path.read_bytes())
        if actual != expected:
            _fail(f"pinned source hash mismatch: {local_path}")
        file_hashes[rel.as_posix()] = actual
    actual_files = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name != "SOURCE.json"
    }
    if actual_names != _ALLOWED_SOURCE_FILES or actual_files != _ALLOWED_SOURCE_FILES:
        _fail("SOURCE.json file set does not match the pinned allowlist")
    license_bytes = (root / "LICENSE").read_bytes()
    license_text = license_bytes.decode("utf-8", errors="replace")
    if "MIT License" not in license_text or "Permission is hereby granted" not in license_text:
        _fail("pinned source does not contain the expected MIT license text")
    return AwesomeSeedanceSourcePin(
        repository=PINNED_REPOSITORY,
        commit=PINNED_COMMIT,
        license=PINNED_LICENSE,
        source_manifest_sha256=_sha256_bytes(manifest_bytes),
        file_hashes=file_hashes,
    )


def _load_json_bytes(root: Path, value: object, label: str, hashes: dict[str, str]) -> Any:
    if isinstance(value, Mapping):
        return dict(value)
    if isinstance(value, list):
        return value
    rel, payload = _contained_file(root, value, label)
    hashes[rel.as_posix()] = _sha256_bytes(payload)
    try:
        return json.loads(payload, object_pairs_hook=_reject_duplicate_pairs)
    except json.JSONDecodeError:
        if rel.suffix.lower() in {".md", ".markdown"}:
            return _parse_markdown_document(payload.decode("utf-8", errors="strict"), label)
        if rel.suffix.lower() in {".yaml", ".yml"}:
            try:
                parsed = yaml.load(payload, Loader=_NoDuplicateYamlLoader)
            except yaml.YAMLError as exc:
                _fail(f"{label} must contain valid YAML: {exc}")
            if not isinstance(parsed, (dict, list)):
                _fail(f"{label} YAML must contain an object or list")
            return parsed
        _fail(f"{label} must contain valid JSON")


def _normalise_field_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise json.JSONDecodeError(f"duplicate key: {key}", "", 0)
        result[key] = value
    return result


def _strict_float(value: object, label: str) -> float:
    if isinstance(value, bool):
        _fail(f"{label} must be a finite number")
    try:
        number = float(value)
    except (TypeError, ValueError):
        _fail(f"{label} must be a finite number")
    if not math.isfinite(number):
        _fail(f"{label} must be a finite number")
    return number


_REFERENCE_FIELDS = {
    "stable_id", "id", "registry_asset_id", "source", "rights", "role", "controls", "must_not_control",
    "must-not-control", "position", "order", "path", "artifact_path", "source_path",
    "sha256", "asset_sha256",
}
_SHOT_FIELDS = {
    "shot_id", "id", "scene_id", "storyboard_beat_id", "start_seconds", "start",
    "end_seconds", "end", "action", "camera", "audio", "entry_state", "entry",
    "exit_state", "exit", "references", "reference_ids", "prompt", "prompt_markers",
    "marker_order", "dialogue", "narration",
    "character_ids", "provider_reference_ids", "provider_order",
    "facets", "events", "anchors", "camera_references", "natural_generation",
    "motion_reference_policy",
}
_BRIEF_FIELDS = {
    "concept", "title", "subject", "objective", "audience", "duration_seconds", "duration",
    "ratio", "format", "look", "language", "constraints", "characters", "scenes", "location",
    "time", "mood", "irrelevant_dimensions", "acceptance", "continuity", "audio", "entry_point",
    "budget", "platform", "rights", "unknowns", "story", "product", "must_have_actions",
    "canonical_shot",
}
_CHARACTER_FIELDS = {
    "character_id", "id", "name", "identity", "appearance_bible", "appearance", "wardrobe",
    "voice_profile", "reference_asset_ids", "allowed_variations",
}
_SCENE_FIELDS = {
    "scene_id", "id", "location", "time", "mood", "participant_ids", "continuity_constraints",
    "visual_reference_asset_ids",
}
_RIGHTS_FIELDS = {"status", "evidence_status", "record_id", "rights_record_id", "owner", "license", "source", "evidence", "url", "notes"}
_DELIVERABLE_FIELDS = {"video_prompt", "qa", "files", "storyboard", "prompts", "assets", "output", "acceptance"}
_QA_FIELDS = {"checks", "dimensions", "required", "rubric", "notes", "exemptions"}
_BRIEF_TEXT_FIELDS = {"concept", "title", "subject", "objective", "audience", "ratio", "format", "look", "language", "location", "time", "mood"}
_CHARACTER_TEXT_FIELDS = {"character_id", "id", "name", "identity", "appearance_bible", "appearance"}
_SCENE_TEXT_FIELDS = {"scene_id", "id", "location", "time", "mood"}


def _parse_markdown_document(text: str, label: str) -> dict[str, Any]:
    """Parse the small key/value and table subset used by the upstream templates.

    Markdown remains source evidence.  This parser is intentionally narrow so
    an unrecognised document fails closed instead of silently inventing a plan.
    """

    result: dict[str, Any] = {}
    table_rows: list[list[str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("<!--"):
            continue
        if line.startswith("|") and line.endswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if cells and not all(set(cell) <= {"-", ":", " "} for cell in cells):
                table_rows.append(cells)
            continue
        match = re.match(r"^(?:[-*]\s+)?(?:#+\s*)?([A-Za-z][A-Za-z0-9 _/-]*?)\s*:\s*(.+)$", line)
        if match:
            key = _normalise_field_name(match.group(1))
            value = match.group(2).strip()
            if key in result:
                _fail(f"{label} repeats field {key}")
            result[key] = value
    if table_rows:
        header = [_normalise_field_name(cell) for cell in table_rows[0]]
        if all(header):
            rows = []
            for cells in table_rows[1:]:
                if len(cells) != len(header):
                    _fail(f"{label} contains an uneven table row")
                rows.append(dict(zip(header, cells, strict=True)))
            result.setdefault("rows", rows)
    if not result:
        _fail(f"{label} markdown has no supported structured fields")
    return result


def _load_text_value(root: Path, value: object, label: str, hashes: dict[str, str]) -> str:
    if not isinstance(value, str) or not value:
        _fail(f"{label} must be a non-empty string or relative text path")
    maybe_path = Path(value)
    try:
        is_file_path = (
            not maybe_path.is_absolute()
            and ".." not in maybe_path.parts
            and (root / maybe_path).is_file()
        )
    except OSError:
        is_file_path = False
    if is_file_path:
        rel, payload = _contained_file(root, value, label)
        hashes[rel.as_posix()] = _sha256_bytes(payload)
        try:
            return payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            _fail(f"{label} is not UTF-8 text: {exc}")
    if (
        not maybe_path.is_absolute()
        and (maybe_path.suffix.lower() in {".txt", ".md", ".markdown"} or "/" in value)
        and not any(char.isspace() for char in value)
    ):
        _fail(f"{label} names a missing text file")
    return value


def _required(mapping: Mapping[str, Any], *names: str, label: str) -> Any:
    for name in names:
        if name in mapping:
            return mapping[name]
    _fail(f"{label} is missing required field {names[0]}")


def _required_text(mapping: Mapping[str, Any], *names: str, label: str) -> str:
    value = _required(mapping, *names, label=label)
    if not isinstance(value, str) or not value.strip():
        _fail(f"{label} field {names[0]} must be a non-empty string")
    return value


def _reject_alias_conflicts(mapping: Mapping[str, Any], aliases: Sequence[tuple[str, str]], label: str) -> None:
    for left, right in aliases:
        if left in mapping and right in mapping:
            _fail(f"{label} cannot specify both {left} and {right}")


def _reject_alias_groups(mapping: Mapping[str, Any], groups: Sequence[Sequence[str]], label: str) -> None:
    for group in groups:
        present = [name for name in group if name in mapping]
        if len(present) > 1:
            _fail(f"{label} cannot specify aliases together: {', '.join(present)}")


def _as_text_tuple(value: object, label: str, *, required: bool = False) -> tuple[str, ...]:
    if value is None:
        if required:
            _fail(f"{label} is required")
        return ()
    if isinstance(value, str):
        if required and not value.strip():
            _fail(f"{label} must contain at least one non-empty string")
        return (value,)
    if not isinstance(value, Sequence) or isinstance(value, (bytes, bytearray)):
        _fail(f"{label} must be a string or ordered list of strings")
    result = tuple(item for item in value if isinstance(item, str) and item)
    if len(result) != len(value):
        _fail(f"{label} must contain only non-empty strings")
    if required and not result:
        _fail(f"{label} must contain at least one item")
    return result


def _reject_lifecycle_payload(value: object, label: str) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            normalized = _normalise_field_name(str(key))
            check_item = re.fullmatch(r"qa_intent\.(?:checks|dimensions)\[\d+\]", label)
            rights_item = label.endswith(".rights") and normalized in {"status", "evidence_status"}
            semantic_item = any(token in label for token in (".events[", ".anchors[", ".camera_references["))
            semantic_field = semantic_item and normalized in {"phase", "control", "priority", "kind"}
            if normalized in _LIFECYCLE_KEYS and not semantic_field and not (check_item and normalized == "status") and not rights_item:
                _fail(f"{label} cannot provide lifecycle state or receipts")
            _reject_lifecycle_payload(nested, f"{label}.{key}")
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, nested in enumerate(value):
            _reject_lifecycle_payload(nested, f"{label}[{index}]")


def _parse_package(root: Path, source_pin: AwesomeSeedanceSourcePin) -> AwesomeSeedancePackage:
    if not root.is_dir():
        _fail("package root must be an existing directory")
    _reject_tree_symlinks(root)
    _reject_runtime_files(root)
    hashes: dict[str, str] = {}
    package_rel, package_bytes = _contained_file(root, "package.json", "package.json")
    hashes[package_rel.as_posix()] = _sha256_bytes(package_bytes)
    try:
        raw = json.loads(package_bytes, object_pairs_hook=_reject_duplicate_pairs)
    except json.JSONDecodeError as exc:
        _fail(f"package.json is malformed: {exc}")
    if not isinstance(raw, dict) or raw.get("schema_version") != PACKAGE_SCHEMA:
        _fail(f"package.json schema_version must be {PACKAGE_SCHEMA}")
    _reject_alias_groups(raw, (
        ("reference_map", "reference-map", "references", "reference_map_path"),
        ("shot_plan", "shot-plan", "shots", "shot_plan_path"),
        ("authored_prompts", "authored-prompts", "authored_prompts_path"),
        ("qa_intent", "qa-intent", "qa_intent_path"),
        ("brief", "brief_path"), ("deliverables", "deliverables_path"),
    ), "package.json")
    allowed = {
        "schema_version", "brief", "brief_path", "reference_map", "reference_map_path",
        "references", "shot_plan", "shot_plan_path", "shots", "authored_prompts",
        "authored_prompts_path", "deliverables", "deliverables_path", "qa_intent",
        "qa_intent_path", "reference-map", "shot-plan", "authored-prompts", "qa-intent",
        "master_reference_prompt", "master_reference_prompt_path", "storyboard_prompt",
        "storyboard_prompt_path", "control_structure", "extension_plan", "segment_handoff",
        "provider_capabilities",
    }
    for alias, canonical in (
        ("reference-map", "reference_map"),
        ("shot-plan", "shot_plan"),
        ("authored-prompts", "authored_prompts"),
        ("qa-intent", "qa_intent"),
    ):
        if alias in raw and canonical not in raw:
            raw[canonical] = raw[alias]
    unknown = sorted(set(raw) - allowed)
    if unknown:
        _fail(f"package.json contains unsupported fields: {', '.join(unknown)}")

    def pick(inline: str, path: str, label: str, default: object = None) -> Any:
        if inline in raw and path in raw:
            _fail(f"{label} cannot specify both inline and path forms")
        if inline in raw:
            value = raw[inline]
            if isinstance(value, str) and not Path(value).is_absolute() and (root / value).is_file():
                return _load_json_bytes(root, value, label, hashes)
            return value
        if path in raw:
            return _load_json_bytes(root, raw[path], label, hashes)
        if default is not None:
            return default
        _fail(f"package.json is missing {label}")

    brief = pick("brief", "brief_path", "brief")
    reference_map = pick("reference_map", "reference_map_path", "reference-map", default=None)
    if reference_map is None:
        reference_map = raw.get("references")
    shot_plan = pick("shot_plan", "shot_plan_path", "shot-plan", default=None)
    if shot_plan is None:
        shot_plan = raw.get("shots")
    if isinstance(reference_map, Mapping) and "rows" in reference_map:
        reference_map = reference_map["rows"]
    if isinstance(shot_plan, Mapping) and "rows" in shot_plan:
        shot_plan = shot_plan["rows"]
    if not isinstance(brief, Mapping) or not isinstance(reference_map, Sequence) or isinstance(reference_map, (str, bytes)):
        _fail("brief and reference-map must be object/list values")
    unknown_brief = sorted(set(brief) - _BRIEF_FIELDS)
    if unknown_brief:
        _fail(f"brief contains unsupported fields: {', '.join(unknown_brief)}")
    for key in _BRIEF_TEXT_FIELDS & set(brief):
        if not isinstance(brief[key], str) or not brief[key].strip():
            _fail(f"brief field {key} must be non-empty text")
    if "constraints" in brief:
        _as_text_tuple(brief["constraints"], "brief constraints")
    if not isinstance(shot_plan, Sequence) or isinstance(shot_plan, (str, bytes)):
        _fail("shot plan must be an ordered list")
    for key, collection, fields in (("characters", brief.get("characters"), _CHARACTER_FIELDS), ("scenes", brief.get("scenes"), _SCENE_FIELDS)):
        if collection is None:
            continue
        if not isinstance(collection, Sequence) or isinstance(collection, (str, bytes)):
            _fail(f"brief.{key} must be an ordered list")
        for index, item in enumerate(collection):
            if not isinstance(item, Mapping):
                _fail(f"brief.{key}[{index}] must be an object")
            if key == "characters":
                _reject_alias_groups(item, (("character_id", "id"), ("appearance_bible", "appearance")), f"brief.{key}[{index}]")
            else:
                _reject_alias_groups(item, (("scene_id", "id"),), f"brief.{key}[{index}]")
            unknown = sorted(set(item) - fields)
            if unknown:
                _fail(f"brief.{key}[{index}] contains unsupported fields: {', '.join(unknown)}")
            text_fields = _CHARACTER_TEXT_FIELDS if key == "characters" else _SCENE_TEXT_FIELDS
            for field in text_fields & set(item):
                if not isinstance(item[field], str) or not item[field].strip():
                    _fail(f"brief.{key}[{index}] field {field} must be non-empty text")

    authored_raw = pick("authored_prompts", "authored_prompts_path", "authored_prompts", default={})
    if isinstance(authored_raw, str):
        authored_raw = _load_json_bytes(root, authored_raw, "authored_prompts", hashes)
    if not isinstance(authored_raw, Mapping):
        _fail("authored_prompts must be an object keyed by shot ID")
    authored: dict[str, str] = {}
    for shot_id, value in authored_raw.items():
        if not isinstance(shot_id, str):
            _fail("authored_prompts keys must be strings")
        authored[shot_id] = _load_text_value(root, value, f"authored prompt {shot_id}", hashes)

    deliverables = pick("deliverables", "deliverables_path", "deliverables", default={})
    qa_intent = pick("qa_intent", "qa_intent_path", "qa_intent", default={})
    def prompt_artifact(inline: str, path_key: str, label: str):
        if inline not in raw and path_key not in raw:
            return None
        value = pick(inline, path_key, label)
        if isinstance(value, Mapping):
            text = value.get("text")
            source_path = value.get("source_path")
            declared_hash = value.get("sha256")
        else:
            text = value
            source_path = None
            declared_hash = None
        if not isinstance(text, str) or not text:
            _fail(f"{label} must contain non-empty text")
        import hashlib
        actual_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if declared_hash is not None and declared_hash != actual_hash:
            _fail(f"{label} sha256 does not match exact text bytes")
        return AwesomeSeedancePromptArtifact(
            text=text, sha256=actual_hash,
            source_path=Path(source_path) if isinstance(source_path, str) else None,
        )
    master_reference_prompt = prompt_artifact("master_reference_prompt", "master_reference_prompt_path", "master_reference_prompt")
    storyboard_prompt = prompt_artifact("storyboard_prompt", "storyboard_prompt_path", "storyboard_prompt")
    control_structure = raw.get("control_structure")
    if control_structure is not None:
        try:
            control_structure = AwesomeSeedanceControlStructure.model_validate(control_structure)
        except ValidationError as exc:
            _fail(f"control_structure is invalid: {exc}")
    extension_plan = raw.get("extension_plan")
    if extension_plan is not None:
        try:
            extension_plan = AwesomeSeedanceExtensionPlan.model_validate(extension_plan)
        except ValidationError as exc:
            _fail(f"extension_plan is invalid: {exc}")
    segment_handoff = raw.get("segment_handoff")
    if segment_handoff is not None:
        try:
            segment_handoff = AwesomeSeedanceSegmentHandoff.model_validate(segment_handoff)
        except ValidationError as exc:
            _fail(f"segment_handoff is invalid: {exc}")
    provider_capabilities = raw.get("provider_capabilities")
    if provider_capabilities is not None:
        try:
            provider_capabilities = AwesomeSeedanceProviderCapabilitySnapshot.model_validate(provider_capabilities)
        except ValidationError as exc:
            _fail(f"provider_capabilities is invalid: {exc}")
    if not isinstance(deliverables, Mapping) or not isinstance(qa_intent, Mapping):
        _fail("deliverables and qa_intent must be objects")
    _reject_lifecycle_payload(brief, "brief")
    _reject_lifecycle_payload(reference_map, "reference_map")
    _reject_lifecycle_payload(shot_plan, "shot_plan")
    _reject_lifecycle_payload(deliverables, "deliverables")
    _reject_lifecycle_payload(qa_intent, "qa_intent")
    unknown_deliverables = sorted(set(deliverables) - _DELIVERABLE_FIELDS)
    if unknown_deliverables:
        _fail(f"deliverables contains unsupported fields: {', '.join(unknown_deliverables)}")
    unknown_qa = sorted(set(qa_intent) - _QA_FIELDS)
    if unknown_qa:
        _fail(f"qa_intent contains unsupported fields: {', '.join(unknown_qa)}")
    checks = qa_intent.get("checks", qa_intent.get("dimensions", ()))
    if isinstance(checks, Sequence) and not isinstance(checks, (str, bytes)):
        explicit_exemptions = set(_as_text_tuple(brief.get("irrelevant_dimensions", ()), "brief irrelevant_dimensions"))
        for check in checks:
            if not isinstance(check, Mapping):
                _fail("qa_intent checks must contain objects")
            status = str(check.get("status", "")).upper()
            if status not in {"PASS", "FAIL", "NOT_EVALUATED", "EXEMPT"}:
                _fail("qa_intent contains an unsupported verdict")
            dimension = str(check.get("dimension", check.get("id", "")))
            if status == "EXEMPT" and dimension not in explicit_exemptions:
                _fail("EXEMPT requires the brief to explicitly declare the dimension irrelevant")
    elif "checks" in qa_intent or "dimensions" in qa_intent:
        _fail("qa_intent checks must be an ordered list")

    references: list[AwesomeSeedanceReference] = []
    for index, item in enumerate(reference_map):
        if not isinstance(item, Mapping):
            _fail(f"reference-map item {index} must be an object")
        unknown_reference = sorted(set(item) - _REFERENCE_FIELDS)
        if unknown_reference:
            _fail(f"reference-map item {index} contains unsupported fields: {', '.join(unknown_reference)}")
        _reject_alias_groups(item, (
            ("stable_id", "id"), ("position", "order"),
            ("path", "artifact_path", "source_path"),
            ("sha256", "asset_sha256"), ("must_not_control", "must-not-control"),
        ), f"reference {index}")
        stable_id = _required_text(item, "stable_id", "id", label=f"reference {index}")
        source = _required_text(item, "source", label=f"reference {stable_id}")
        rights = _required(item, "rights", label=f"reference {stable_id}")
        role = _required_text(item, "role", label=f"reference {stable_id}")
        controls = _required(item, "controls", label=f"reference {stable_id}")
        must_not = _required(item, "must_not_control", "must-not-control", label=f"reference {stable_id}")
        position = _required(item, "position", "order", label=f"reference {stable_id}")
        path_value = _required_text(item, "path", "artifact_path", "source_path", label=f"reference {stable_id}")
        rel, payload = _contained_file(root, path_value, f"reference {stable_id} path")
        actual_sha = _sha256_bytes(payload)
        declared_sha = _required_text(item, "sha256", "asset_sha256", label=f"reference {stable_id} exact hash")
        registry_asset_id = item.get("registry_asset_id", stable_id)
        if not isinstance(registry_asset_id, str) or not registry_asset_id.strip():
            _fail(f"reference {stable_id} registry_asset_id must be text")
        if declared_sha != actual_sha:
            _fail(f"reference {stable_id} exact bytes hash mismatch")
        if not isinstance(rights, (str, Mapping)) or not rights:
            _fail(f"reference {stable_id} rights metadata is empty")
        if isinstance(rights, Mapping):
            unknown_rights = sorted(set(rights) - _RIGHTS_FIELDS)
            if unknown_rights:
                _fail(f"reference {stable_id} rights contains unsupported fields: {', '.join(unknown_rights)}")
        if not isinstance(position, int) or isinstance(position, bool):
            _fail(f"reference {stable_id} position must be a strict integer")
        try:
            references.append(
                AwesomeSeedanceReference(
                    stable_id=stable_id, registry_asset_id=registry_asset_id, source=source, rights=rights,
                    role=str(role), controls=_as_text_tuple(controls, f"reference {stable_id} controls", required=True),
                    must_not_control=_as_text_tuple(must_not, f"reference {stable_id} must_not_control", required=True),
                    position=int(position), path=rel, sha256=actual_sha, size_bytes=len(payload),
                )
            )
        except (ValidationError, ValueError, TypeError) as exc:
            _fail(f"reference {stable_id} is invalid: {exc}")
        hashes[rel.as_posix()] = actual_sha
    if len({ref.stable_id for ref in references}) != len(references):
        _fail("reference-map stable IDs must be unique")
    if len({ref.registry_asset_id or ref.stable_id for ref in references}) != len(references):
        _fail("reference-map registry_asset_id values must be unique")
    if tuple(ref.position for ref in references) != tuple(range(len(references))):
        _fail("reference-map positions must be contiguous and ordered from zero")
    for ref in references:
        _role(str(ref.role))

    shots: list[AwesomeSeedanceShot] = []
    last_end = 0.0
    for index, item in enumerate(shot_plan):
        if not isinstance(item, Mapping):
            _fail(f"shot plan item {index} must be an object")
        unknown_shot = sorted(set(item) - _SHOT_FIELDS)
        if unknown_shot:
            _fail(f"shot plan item {index} contains unsupported fields: {', '.join(unknown_shot)}")
        _reject_alias_groups(item, (
            ("shot_id", "id"), ("start_seconds", "start"), ("end_seconds", "end"),
            ("entry_state", "entry"), ("exit_state", "exit"),
            ("references", "reference_ids"), ("prompt_markers", "marker_order"),
            ("provider_reference_ids", "provider_order"),
        ), f"shot {index}")
        shot_id = _required_text(item, "shot_id", "id", label=f"shot {index}")
        start = _strict_float(_required(item, "start_seconds", "start", label=f"shot {shot_id}"), f"shot {shot_id} start")
        end = _strict_float(_required(item, "end_seconds", "end", label=f"shot {shot_id}"), f"shot {shot_id} end")
        if start != last_end or end <= start:
            _fail(f"shot {shot_id} has a non-contiguous or invalid time range")
        action = _required_text(item, "action", label=f"shot {shot_id}")
        camera = _required_text(item, "camera", label=f"shot {shot_id}")
        audio = _required_text(item, "audio", label=f"shot {shot_id}")
        entry = _required_text(item, "entry_state", "entry", label=f"shot {shot_id}")
        exit_state = _required_text(item, "exit_state", "exit", label=f"shot {shot_id}")
        refs = _as_text_tuple(item.get("references", item.get("reference_ids", ())), f"shot {shot_id} references")
        if len(refs) != len(set(refs)) or any(ref not in {r.stable_id for r in references} for ref in refs):
            _fail(f"shot {shot_id} references are unknown or duplicated")
        prompt_value = item.get("prompt", authored.get(shot_id))
        if prompt_value is None:
            _fail(f"shot {shot_id} is missing authored prompt")
        prompt = _load_text_value(root, prompt_value, f"shot {shot_id} prompt", hashes)
        if shot_id in authored and authored[shot_id] != prompt:
            _fail(f"shot {shot_id} authored prompt disagrees with shot plan")
        authored[shot_id] = prompt
        markers_raw = item.get("prompt_markers", item.get("marker_order", ()))
        markers = _as_text_tuple(markers_raw, f"shot {shot_id} prompt_markers")
        provider_refs = _as_text_tuple(item.get("provider_reference_ids", item.get("provider_order", refs)), f"shot {shot_id} provider_reference_ids")
        if len(provider_refs) != len(refs) or set(provider_refs) != set(refs):
            _fail(f"shot {shot_id} provider reference order must contain the same authored marker IDs")
        extracted = tuple(next(group for group in match.groups() if group is not None) for match in _MARKER_RE.finditer(prompt))
        if markers and markers != extracted:
            _fail(f"shot {shot_id} prompt marker order does not match authored prompt")
        if refs and not extracted:
            _fail(f"shot {shot_id} authored prompt is missing required reference markers")
        if extracted and extracted != refs:
            _fail(f"shot {shot_id} prompt marker order does not match reference order")
        try:
            shots.append(
                AwesomeSeedanceShot(
                    shot_id=shot_id,
                    scene_id=_required_text(item, "scene_id", label=f"shot {shot_id}") if "scene_id" in item else "scene-1",
                    storyboard_beat_id=_required_text(item, "storyboard_beat_id", label=f"shot {shot_id}") if "storyboard_beat_id" in item else shot_id,
                    start_seconds=start, end_seconds=end, action=str(action), camera=str(camera),
                    audio=audio, entry_state=entry, exit_state=exit_state,
                    reference_ids=refs, provider_reference_ids=provider_refs, prompt=prompt, prompt_markers=extracted or markers,
                    character_ids=_as_text_tuple(item.get("character_ids", ()), f"shot {shot_id} character_ids"),
                    dialogue=item.get("dialogue", "") if isinstance(item.get("dialogue", ""), str) else _fail(f"shot {shot_id} dialogue must be text"),
                    narration=item.get("narration", "") if isinstance(item.get("narration", ""), str) else _fail(f"shot {shot_id} narration must be text"),
                    facets=_as_text_tuple(item.get("facets", ()), f"shot {shot_id} facets"),
                    events=tuple(item.get("events", ())),
                    anchors=tuple(item.get("anchors", ())),
                    camera_references=tuple(item.get("camera_references", ())),
                    natural_generation=_as_text_tuple(item.get("natural_generation", ()), f"shot {shot_id} natural_generation"),
                    motion_reference_policy=str(item.get("motion_reference_policy", "auto")),
                )
            )
        except (ValidationError, ValueError, TypeError) as exc:
            _fail(f"shot {shot_id} is invalid: {exc}")
        last_end = end
    if not shots:
        _fail("shot plan must contain at least one shot")
    if len({shot.shot_id for shot in shots}) != len(shots):
        _fail("shot IDs must be unique")
    declared_duration = brief.get("duration_seconds", brief.get("duration"))
    if declared_duration is not None and abs(_strict_float(declared_duration, "brief duration") - last_end) > 1e-6:
        _fail("brief duration does not equal ordered shot plan duration")
    package_provenance = canonical_sha256({
        "schema_version": PACKAGE_SCHEMA,
        "source_manifest_sha256": source_pin.source_manifest_sha256,
        "input_file_hashes": dict(sorted(hashes.items())),
        "brief": brief,
        "references": [ref.model_dump(mode="json") for ref in references],
        "shots": [shot.model_dump(mode="json") for shot in shots],
        "authored_prompts": authored,
        "deliverables": deliverables,
        "qa_intent": qa_intent,
        "master_reference_prompt": master_reference_prompt.model_dump(mode="json") if master_reference_prompt else None,
        "storyboard_prompt": storyboard_prompt.model_dump(mode="json") if storyboard_prompt else None,
        "control_structure": control_structure.model_dump(mode="json") if control_structure else None,
        "extension_plan": extension_plan.model_dump(mode="json") if extension_plan else None,
        "segment_handoff": segment_handoff.model_dump(mode="json") if segment_handoff else None,
        "provider_capabilities": provider_capabilities.model_dump(mode="json") if provider_capabilities else None,
    })
    return AwesomeSeedancePackage(
        package_root=root,
        package_provenance_sha256=package_provenance,
        brief=dict(brief), references=tuple(references), shots=tuple(shots),
        authored_prompts=dict(authored), deliverables=dict(deliverables), qa_intent=dict(qa_intent),
        master_reference_prompt=master_reference_prompt, storyboard_prompt=storyboard_prompt,
        control_structure=control_structure, extension_plan=extension_plan,
        segment_handoff=segment_handoff, provider_capabilities=provider_capabilities,
        input_file_hashes=dict(sorted(hashes.items())), source_pin=source_pin,
    )
