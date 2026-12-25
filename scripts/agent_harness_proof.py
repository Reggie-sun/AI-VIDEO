"""Pure structural validation for completed development Harness receipts."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

try:
    from scripts.agent_harness_policy import coverage_groups
    from scripts.agent_harness_reuse import (
        extract_plain_pytest_files,
        verify_reused_check_record,
    )
except ModuleNotFoundError:  # Direct ``python scripts/agent_harness.py`` execution.
    from agent_harness_policy import coverage_groups  # type: ignore[no-redef]
    from agent_harness_reuse import (  # type: ignore[no-redef]
        extract_plain_pytest_files,
        verify_reused_check_record,
    )


ArgvBuilder = Callable[
    [Mapping[str, Any], Mapping[str, Any], Path | None], tuple[str, ...]
]
GIT_OID_PATTERN = re.compile(r"[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?")


def completion_scope_is_well_formed(scope: Mapping[str, Any]) -> bool:
    mode = scope.get("mode")
    changed_paths = scope.get("changed_paths")
    head_oid = scope.get("head_oid")
    if (
        mode not in {"staged", "commit_range"}
        or not isinstance(changed_paths, list)
        or not changed_paths
        or not all(isinstance(path, str) and path for path in changed_paths)
        or len(changed_paths) != len(set(changed_paths))
        or not isinstance(head_oid, str)
        or GIT_OID_PATTERN.fullmatch(head_oid) is None
        or scope.get("closure_eligible") is not True
    ):
        return False
    if mode == "staged":
        return True
    base_oid = scope.get("base_oid")
    base_ref = scope.get("base_ref")
    head_ref = scope.get("head_ref")
    return bool(
        isinstance(base_oid, str)
        and GIT_OID_PATTERN.fullmatch(base_oid)
        and isinstance(base_ref, str)
        and base_ref
        and not base_ref.startswith("-")
        and "\0" not in base_ref
        and isinstance(head_ref, str)
        and head_ref
        and not head_ref.startswith("-")
        and "\0" not in head_ref
    )


def inspection_matches_receipt(
    receipt: Mapping[str, Any], inspection: Mapping[str, Any]
) -> bool:
    expected_fields = {
        "changed_paths": "changed_paths",
        "ignored_paths": "ignored_paths",
        "sensitive_paths": "sensitive_paths",
        "categories": "categories",
        "fallback_paths": "fallback_paths",
        "selected_check_ids": "check_ids",
        "npm_workspace_dependency_paths": "npm_workspace_dependency_paths",
    }
    fields_match = all(
        isinstance(receipt.get(receipt_key), list)
        and list(receipt[receipt_key]) == list(inspection[inspection_key])
        for receipt_key, inspection_key in expected_fields.items()
        if receipt_key != "npm_workspace_dependency_paths"
    )
    if not fields_match:
        return False
    expected_dependency_paths = list(
        inspection["npm_workspace_dependency_paths"]
    )
    if "npm_workspace_dependency_paths" not in receipt:
        return expected_dependency_paths == []
    receipt_dependency_paths = receipt["npm_workspace_dependency_paths"]
    return (
        isinstance(receipt_dependency_paths, list)
        and list(receipt_dependency_paths) == expected_dependency_paths
    )


def validate_execution_records(
    receipt: Mapping[str, Any],
    policy: Mapping[str, Any],
    scope: Mapping[str, Any],
    *,
    receipt_dir: Path | None,
    argv_builder: ArgvBuilder,
) -> dict[str, bool]:
    selected = receipt.get("selected_check_ids")
    records = receipt.get("checks")
    if (
        not isinstance(selected, list)
        or not all(isinstance(check_id, str) for check_id in selected)
        or len(selected) != len(set(selected))
        or not isinstance(records, list)
        or not all(isinstance(record, dict) for record in records)
    ):
        return {
            "check_records_complete": False,
            "check_records_valid": False,
            "coverage_closed_same_run": False,
        }

    record_ids = [record.get("check_id") for record in records]
    complete = record_ids == selected
    records_valid = True
    coverage_closed = True
    passed_check_ids: set[str] = set()
    passed_files: dict[str, str] = {}
    runs_dir = receipt_dir.parent if receipt_dir is not None else None
    parallel_cfg = policy.get("pytest_parallel") or {}
    for check_index, record in enumerate(records, start=1):
        check_id = record.get("check_id")
        if not isinstance(check_id, str) or check_id not in policy["checks"]:
            records_valid = False
            coverage_closed = False
            continue
        config = policy["checks"][check_id]
        status = record.get("status")
        if status == "skipped":
            reason = record.get("reason")
            if reason == "covered by passed checks":
                recorded_covering_ids = record.get("covered_by_check_ids")
                allowed_groups = coverage_groups(policy, check_id)
                valid_coverage = (
                    isinstance(recorded_covering_ids, list)
                    and all(isinstance(item, str) for item in recorded_covering_ids)
                    and recorded_covering_ids in allowed_groups
                    and all(item in passed_check_ids for item in recorded_covering_ids)
                )
            elif reason == "covered by passed test files":
                plain_files = extract_plain_pytest_files(
                    config["argv"], cwd=config.get("cwd", ".")
                )
                covered_by_files = record.get("covered_by_files")
                valid_coverage = (
                    plain_files is not None
                    and isinstance(covered_by_files, Mapping)
                    and set(plain_files) <= set(covered_by_files)
                    and all(
                        isinstance(owner, str)
                        and owner in passed_check_ids
                        and passed_files.get(path) == owner
                        for path, owner in covered_by_files.items()
                        if path in plain_files
                    )
                )
            elif reason == "reused from verified prior receipt":
                valid_coverage = verify_reused_check_record(
                    record, runs_dir=runs_dir, receipt=receipt, policy=policy
                )
                if valid_coverage:
                    passed_check_ids.add(check_id)
                    plain_files = extract_plain_pytest_files(
                        config["argv"], cwd=config.get("cwd", ".")
                    )
                    if plain_files is not None:
                        for path in plain_files:
                            passed_files.setdefault(path, check_id)
            else:
                valid_coverage = False
            coverage_closed = coverage_closed and valid_coverage
            records_valid = records_valid and valid_coverage
            continue
        if status != "passed":
            records_valid = False
            coverage_closed = False
            continue

        expects_junit = bool(
            policy.get("capture_pytest_junit", False)
            and "pytest" in config["argv"]
        )
        junit_path = None
        if expects_junit:
            if receipt_dir is None:
                records_valid = False
            else:
                junit_path = receipt_dir / f"{check_index:02d}-{check_id}.junit.xml"
        workers = record.get("pytest_workers")
        dist = record.get("pytest_dist")
        parallel_ok = True
        extra_kwargs: dict[str, Any] = {}
        if workers is not None or dist is not None:
            max_workers = int(parallel_cfg.get("max_workers", 0))
            parallel_ok = (
                bool(parallel_cfg.get("enabled", False))
                and isinstance(workers, int)
                and not isinstance(workers, bool)
                and 1 < workers <= max_workers
                and dist == parallel_cfg.get("dist", "loadscope")
            )
            if parallel_ok:
                extra_kwargs["workers"] = workers
                extra_kwargs["dist"] = dist
        plain_files = extract_plain_pytest_files(
            config["argv"], cwd=config.get("cwd", ".")
        )
        deduped = record.get("deduplicated_files")
        dedup_ok = True
        remaining_files: list[str] | None = None
        if deduped is not None:
            covered_by_files = record.get("covered_by_files")
            dedup_ok = (
                plain_files is not None
                and isinstance(deduped, list)
                and all(isinstance(p, str) for p in deduped)
                and isinstance(covered_by_files, Mapping)
                and set(deduped) == set(covered_by_files)
                and all(
                    p in plain_files
                    and isinstance(owner, str)
                    and owner in passed_check_ids
                    and passed_files.get(p) == owner
                    for p, owner in covered_by_files.items()
                )
            )
            if dedup_ok and plain_files is not None:
                dedup_set = set(deduped)
                remaining_files = [p for p in plain_files if p not in dedup_set]
                extra_kwargs["test_files_override"] = remaining_files
        expected_argv = list(
            argv_builder(config, scope, junit_path, **extra_kwargs)
            if extra_kwargs
            else argv_builder(config, scope, junit_path)
        )
        expected_cwd = Path(config.get("cwd", ".")).as_posix() or "."
        artifact_records_valid = (
            isinstance(record.get("stdout"), Mapping)
            and isinstance(record.get("stderr"), Mapping)
            and (
                isinstance(record.get("junit"), Mapping)
                if expects_junit
                else "junit" not in record
            )
        )
        exit_code = record.get("exit_code")
        duration_ms = record.get("duration_ms")
        valid_pass = (
            parallel_ok
            and dedup_ok
            and record.get("argv") == expected_argv
            and record.get("cwd") == expected_cwd
            and record.get("description") == config.get("description", "")
            and isinstance(exit_code, int)
            and not isinstance(exit_code, bool)
            and exit_code == 0
            and record.get("timed_out") is False
            and record.get("error") is None
            and isinstance(duration_ms, int)
            and not isinstance(duration_ms, bool)
            and duration_ms >= 0
            and artifact_records_valid
        )
        records_valid = records_valid and valid_pass
        passed_check_ids.add(check_id)
        if valid_pass and plain_files is not None:
            for path in (remaining_files if remaining_files is not None else plain_files):
                passed_files.setdefault(path, check_id)

    return {
        "check_records_complete": complete,
        "check_records_valid": records_valid,
        "coverage_closed_same_run": coverage_closed,
    }
