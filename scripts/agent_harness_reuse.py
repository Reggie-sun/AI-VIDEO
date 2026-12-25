"""Verified intra-run deduplication and cross-level receipt reuse for Harness."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

try:
    from scripts import agent_harness_receipt as receipt_io
    from scripts.agent_harness_runtime import verify_receipt_integrity
except ModuleNotFoundError:  # Direct ``python scripts/agent_harness.py`` execution.
    import agent_harness_receipt as receipt_io  # type: ignore[no-redef]
    from agent_harness_runtime import verify_receipt_integrity  # type: ignore[no-redef]


RUN_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
_FILTER_FLAGS = frozenset(
    {
        "-k",
        "-m",
        "--lf",
        "--last-failed",
        "--ff",
        "--failed-first",
        "--sw",
        "--stepwise",
        "--collect-only",
        "--co",
    }
)


def extract_plain_pytest_files(
    argv: Sequence[str], *, cwd: str = "."
) -> list[str] | None:
    """Return explicit ``tests/*.py`` targets only when pytest has no filters."""
    if cwd not in {".", ""} or "pytest" not in argv:
        return None
    pytest_args = argv[list(argv).index("pytest") + 1 :]
    for arg in pytest_args:
        if arg in _FILTER_FLAGS or arg.startswith(("-k=", "-m=", "--lf=", "--ff=")):
            return None
        if "::" in arg:
            return None
    files = [
        arg
        for arg in pytest_args
        if arg.startswith("tests/") and arg.endswith(".py") and ".." not in Path(arg).parts
    ]
    return files if files else None


def replace_pytest_files(
    argv: Sequence[str], remaining_files: Sequence[str]
) -> tuple[str, ...]:
    """Replace plain ``tests/*.py`` positional args while keeping all other flags."""
    result: list[str] = []
    inserted = False
    for arg in argv:
        if arg.startswith("tests/") and arg.endswith(".py") and ".." not in Path(arg).parts:
            if not inserted:
                result.extend(remaining_files)
                inserted = True
            continue
        result.append(arg)
    if not inserted:
        result.extend(remaining_files)
    return tuple(result)


def _prior_receipt_eligible(
    prior: Mapping[str, Any],
    prior_dir: Path,
    *,
    source_snapshot: Mapping[str, Any],
    policy_sha256: str,
    environment: Mapping[str, Any],
) -> bool:
    if prior.get("schema") != "ai-video-agent-harness-run/2":
        return False
    if prior.get("workspace_stable") is not True:
        return False
    if prior.get("workspace_isolated", True) is not True:
        return False
    if prior.get("workspace_cleanup_status", "not_required") not in {
        "passed",
        "not_required",
    }:
        return False
    if prior.get("policy_sha256") != policy_sha256:
        return False
    if dict(prior.get("environment") or {}) != dict(environment):
        return False
    before = prior.get("source_snapshot_before")
    after = prior.get("source_snapshot_after")
    if not isinstance(before, Mapping) or not isinstance(after, Mapping):
        return False
    target = dict(source_snapshot)
    if dict(before) != target or dict(after) != target:
        return False
    if not verify_receipt_integrity(prior):
        return False
    return receipt_io.verify_receipt_artifacts(prior, prior_dir)


def find_reusable_checks(
    runs_dir: Path,
    *,
    source_snapshot: Mapping[str, Any],
    policy_sha256: str,
    environment: Mapping[str, Any],
    policy: Mapping[str, Any],
    exclude_run_id: str | None = None,
    max_scan: int = 30,
) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    """Find directly passed checks/test files from verified identical-snapshot runs."""
    reusable_checks: dict[str, dict[str, str]] = {}
    reusable_files: dict[str, dict[str, str]] = {}
    if not runs_dir.is_dir():
        return reusable_checks, reusable_files

    candidates: list[tuple[float, Path]] = []
    for entry in runs_dir.iterdir():
        if entry.name == exclude_run_id or not RUN_ID_PATTERN.fullmatch(entry.name):
            continue
        if entry.is_symlink() or not entry.is_dir():
            continue
        receipt_path = entry / "receipt.json"
        if receipt_path.is_symlink() or not receipt_path.is_file():
            continue
        try:
            candidates.append((receipt_path.stat().st_mtime, receipt_path))
        except OSError:
            continue

    candidates.sort(key=lambda item: item[0], reverse=True)
    for _mtime, receipt_path in candidates[:max_scan]:
        prior_dir = receipt_path.parent
        try:
            prior = json.loads(receipt_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            continue
        if not isinstance(prior, dict):
            continue
        if not _prior_receipt_eligible(
            prior,
            prior_dir,
            source_snapshot=source_snapshot,
            policy_sha256=policy_sha256,
            environment=environment,
        ):
            continue
        ref = {
            "run_id": str(prior.get("run_id") or prior_dir.name),
            "receipt_sha256": str(prior["receipt_sha256"]),
        }
        checks = prior.get("checks", [])
        if not isinstance(checks, list):
            continue
        for record in checks:
            if not isinstance(record, dict) or record.get("status") != "passed":
                continue
            check_id = record.get("check_id")
            if not isinstance(check_id, str) or check_id not in policy.get("checks", {}):
                continue
            # Only direct full passes (no deduplicated_files) can satisfy a whole check.
            if not record.get("deduplicated_files") and check_id not in reusable_checks:
                reusable_checks[check_id] = ref
            cfg = policy["checks"][check_id]
            files = extract_plain_pytest_files(cfg["argv"], cwd=cfg.get("cwd", "."))
            if files is None:
                continue
            deduped = set(record.get("deduplicated_files") or ())
            for test_file in files:
                if test_file not in deduped and test_file not in reusable_files:
                    reusable_files[test_file] = ref
    return reusable_checks, reusable_files


def verify_reused_check_record(
    record: Mapping[str, Any],
    *,
    runs_dir: Path | None,
    receipt: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> bool:
    """Cryptographically verify a reused-check skip entry against its source receipt."""
    if runs_dir is None:
        return False
    run_id = record.get("reused_from_run_id")
    expected_sha = record.get("reused_from_receipt_sha256")
    check_id = record.get("check_id")
    if (
        not isinstance(run_id, str)
        or not RUN_ID_PATTERN.fullmatch(run_id)
        or not isinstance(expected_sha, str)
        or not isinstance(check_id, str)
        or check_id not in policy.get("checks", {})
    ):
        return False
    resolved_runs_dir = runs_dir.resolve()
    prior_dir = resolved_runs_dir / run_id
    if prior_dir.is_symlink() or not prior_dir.is_dir():
        return False
    if not prior_dir.resolve().is_relative_to(resolved_runs_dir):
        return False
    prior_receipt_path = prior_dir / "receipt.json"
    if prior_receipt_path.is_symlink() or not prior_receipt_path.is_file():
        return False
    try:
        prior = json.loads(prior_receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return False
    if not isinstance(prior, dict) or prior.get("receipt_sha256") != expected_sha:
        return False
    source_snapshot = receipt.get("source_snapshot_before")
    policy_sha256 = receipt.get("policy_sha256")
    environment = receipt.get("environment")
    if (
        not isinstance(source_snapshot, Mapping)
        or not isinstance(policy_sha256, str)
        or not isinstance(environment, Mapping)
    ):
        return False
    if not _prior_receipt_eligible(
        prior,
        prior_dir,
        source_snapshot=source_snapshot,
        policy_sha256=policy_sha256,
        environment=environment,
    ):
        return False
    for prior_check in prior.get("checks", []):
        if (
            isinstance(prior_check, dict)
            and prior_check.get("check_id") == check_id
            and prior_check.get("status") == "passed"
            and not prior_check.get("deduplicated_files")
        ):
            return True
    return False
