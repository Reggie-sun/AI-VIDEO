"""Read-only compatibility surfaces for the full pinned awesome-seedance tree."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any

from .awesome_seedance_full_repo import PINNED_COMMIT, build_full_repository_inventory


@dataclass(frozen=True)
class PlanDiagnostic:
    passed: bool
    errors: tuple[str, ...]
    source: str
    upstream_returncode: int | None = None
    stdout: str = ""
    stderr: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "schema_version": "awesome-seedance-plan-diagnostic/1",
            "passed": self.passed,
            "errors": self.errors,
            "source": self.source,
            "upstream_returncode": self.upstream_returncode,
            "stdout": self.stdout,
            "stderr": self.stderr,
        }


def validate_plan_compat(plan: dict[str, Any]) -> PlanDiagnostic:
    """Port upstream plan checks without importing upstream code."""
    errors: list[str] = []
    duration = plan.get("duration_seconds")
    if type(duration) not in {int, float} or isinstance(duration, bool) or duration <= 0:
        errors.append("duration_seconds must be a positive finite number")
    references = plan.get("references")
    if not isinstance(references, list) or not references:
        errors.append("references must be a non-empty list")
        references = []
    reference_ids: list[str] = []
    for index, item in enumerate(references):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            errors.append(f"references[{index}] must contain a non-empty string id")
            continue
        reference_ids.append(item["id"])
    if len(reference_ids) != len(set(reference_ids)):
        errors.append("reference IDs must be unique")
    shots = plan.get("shots")
    if not isinstance(shots, list) or not shots:
        errors.append("shots must be a non-empty list")
        shots = []
    expected_ids = list(range(1, len(shots) + 1))
    actual_ids = [item.get("id") for item in shots if isinstance(item, dict)]
    if actual_ids != expected_ids:
        errors.append("shot IDs must be consecutive integers starting at 1")
    last_end = 0.0
    used: set[str] = set()
    for index, item in enumerate(shots):
        if not isinstance(item, dict):
            errors.append(f"shots[{index}] must be an object")
            continue
        for field in ("action", "camera", "audio", "entry_state", "exit_state"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                errors.append(f"shots[{index}].{field} is required")
        start, end = item.get("start"), item.get("end")
        if type(start) not in {int, float} or isinstance(start, bool) or type(end) not in {int, float} or isinstance(end, bool):
            errors.append(f"shots[{index}] start/end must be numbers")
            continue
        if start != last_end or end <= start:
            errors.append(f"shots[{index}] timing is not contiguous")
        last_end = end
        refs = item.get("references", [])
        if not isinstance(refs, list) or any(not isinstance(ref, str) for ref in refs):
            errors.append(f"shots[{index}].references must be string IDs")
        else:
            unknown = set(refs) - set(reference_ids)
            if unknown:
                errors.append(f"shots[{index}] has unknown references: {sorted(unknown)}")
            used.update(refs)
    if isinstance(duration, (int, float)) and not isinstance(duration, bool) and shots and last_end != duration:
        errors.append("last shot end must equal duration_seconds")
    unused = set(reference_ids) - used
    if unused:
        errors.append(f"unused references: {sorted(unused)}")
    return PlanDiagnostic(not errors, tuple(errors), "canonical_compat_validator")


def project_upstream_plan(plan: dict[str, Any]) -> tuple[dict[str, object], ...]:
    """Project numeric upstream plan rows into canonical string Shot rows."""
    diagnostic = validate_plan_compat(plan)
    if not diagnostic.passed:
        raise ValueError("upstream plan is invalid: " + "; ".join(diagnostic.errors))
    rows: list[dict[str, object]] = []
    for item in plan["shots"]:
        source_id = item["id"]
        rows.append({
            "shot_id": f"upstream-shot-{source_id}",
            "source_numeric_id": source_id,
            "scene_id": f"upstream-scene-{source_id}",
            "storyboard_beat_id": f"upstream-beat-{source_id}",
            "start_seconds": item["start"],
            "end_seconds": item["end"],
            "action": item["action"],
            "camera": item["camera"],
            "audio": item["audio"],
            "entry_state": item["entry_state"],
            "exit_state": item["exit_state"],
            "references": tuple(item["references"]),
        })
    return tuple(rows)


def run_upstream_validate_plan(plan: dict[str, Any], *, repository_root: str | Path) -> PlanDiagnostic:
    """Run only pure upstream validation in a temporary isolated directory."""
    root = Path(repository_root).resolve(strict=True)
    script = root / "agents/skills/seedance-production-workflow/scripts/validate_plan.py"
    if not script.is_file():
        return PlanDiagnostic(False, ("pinned upstream validate_plan.py is missing",), "upstream_isolated")
    with tempfile.TemporaryDirectory(prefix="awesome-seedance-plan-") as temp:
        plan_path = Path(temp) / "plan.json"
        plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(script), str(plan_path)],
            cwd=temp,
            env={"PATH": "/usr/bin:/bin", "PYTHONPATH": ""},
            capture_output=True, text=True, timeout=30, check=False,
        )
        canonical = validate_plan_compat(plan)
        errors = list(canonical.errors)
        if (result.returncode == 0) != canonical.passed:
            errors.append("upstream validator result differs from canonical compatibility result")
        return PlanDiagnostic(
            not errors, tuple(errors), "upstream_isolated", result.returncode,
            result.stdout, result.stderr,
        )


def build_case_catalog(repository_root: str | Path) -> tuple[dict[str, object], ...]:
    """Index cases as rights-blocked read-only catalog entries."""
    root = Path(repository_root).resolve(strict=True)
    path = root / "data/cases.json"
    if not path.is_file():
        return ()
    payload = json.loads(path.read_text(encoding="utf-8"))
    cases = payload.get("cases", []) if isinstance(payload, dict) else []
    if not isinstance(cases, list):
        raise ValueError("upstream cases.json cases must be a list")
    entries: list[dict[str, object]] = []
    for item in cases:
        if not isinstance(item, dict):
            continue
        case_id = item.get("id") or item.get("caseId") or item.get("slug")
        if not isinstance(case_id, str) or not case_id:
            continue
        entries.append({
            "schema_version": "awesome-seedance-case-catalog-entry/1",
            "case_id": case_id,
            "source_url": item.get("sourceUrl") or item.get("url"),
            "creator": item.get("creator") or item.get("author"),
            "model": item.get("model"),
            "rights_status": "NOT_EVALUATED",
            "production_selectable": False,
            "content_sha256": None,
            "provenance": "pinned-awesome-seedance-data/cases.json",
        })
    return tuple(entries)


def build_skill_catalog(repository_root: str | Path) -> tuple[dict[str, object], ...]:
    """Index every upstream Skill as a compatibility method, never as a runtime owner."""
    root = Path(repository_root).resolve(strict=True)
    path = root / "data/skills.json"
    if not path.is_file():
        return ()
    payload = json.loads(path.read_text(encoding="utf-8"))
    skills = payload.get("skills", []) if isinstance(payload, dict) else []
    if not isinstance(skills, list):
        raise ValueError("upstream skills.json skills must be a list")
    result: list[dict[str, object]] = []
    for item in skills:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            continue
        result.append({
            "schema_version": "awesome-seedance-skill-catalog-entry/1",
            "skill_id": item["id"],
            "title": item.get("title"),
            "description": item.get("description"),
            "install": item.get("install"),
            "source_url": item.get("url"),
            "support_status": "COMPATIBILITY_ONLY",
            "execution_owner": "open-video canonical adapter",
            "rights_status": "MIT_PROJECT_CODE",
        })
    return tuple(result)


def require_case_media_rights(entry: dict[str, object]) -> dict[str, object]:
    """Return a production-selectable copy only after explicit rights evidence."""
    if entry.get("rights_status") != "PASS":
        raise PermissionError("case/media production import requires explicit rights PASS")
    for field in ("source_url", "creator", "model", "content_sha256"):
        if not entry.get(field):
            raise ValueError(f"case/media production import requires {field}")
    result = dict(entry)
    result["production_selectable"] = True
    return result


def full_repo_summary(repository_root: str | Path) -> dict[str, object]:
    inventory = build_full_repository_inventory(repository_root)
    return {
        "repository": inventory.repository,
        "commit": PINNED_COMMIT,
        "inventory_sha256": inventory.inventory_sha256,
        "file_count": len(inventory.files),
        "catalog_case_count": len(build_case_catalog(repository_root)),
        "skill_count": len(build_skill_catalog(repository_root)),
        "canonical_execution_owner": "ProductionStateCommitter",
        "provider_owner": "JimengVideoProvider/JimengCliTransport",
    }


__all__ = [
    "PlanDiagnostic", "build_case_catalog", "build_skill_catalog", "full_repo_summary",
    "require_case_media_rights",
    "project_upstream_plan", "run_upstream_validate_plan", "validate_plan_compat",
]
