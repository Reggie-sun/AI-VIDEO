#!/usr/bin/env python3
"""Verify engineering completion for an exact Git scope, without media authority."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    from scripts import agent_harness_audit as audit_io
except ModuleNotFoundError:  # Direct ``python scripts/agent_harness.py`` execution.
    import agent_harness_audit as audit_io  # type: ignore[no-redef]

try:
    from scripts import agent_harness_receipt as receipt_io
except ModuleNotFoundError:  # Direct ``python scripts/agent_harness.py`` execution.
    import agent_harness_receipt as receipt_io  # type: ignore[no-redef]

try:
    from scripts import agent_harness_reuse as reuse_io
except ModuleNotFoundError:  # Direct ``python scripts/agent_harness.py`` execution.
    import agent_harness_reuse as reuse_io  # type: ignore[no-redef]

try:
    from scripts.agent_harness_policy import (
        coverage_groups as _coverage_groups,
        inspect_paths,
        load_policy as _load_policy,
        load_policy_bytes as _load_policy_bytes,
        relative_repository_path as _relative_repository_path,
        unique as _unique,
    )
except ModuleNotFoundError:  # Direct ``python scripts/agent_harness.py`` execution.
    from agent_harness_policy import (  # type: ignore[no-redef]
        coverage_groups as _coverage_groups,
        inspect_paths,
        load_policy as _load_policy,
        load_policy_bytes as _load_policy_bytes,
        relative_repository_path as _relative_repository_path,
        unique as _unique,
    )

try:
    from scripts.agent_harness_proof import (
        completion_scope_is_well_formed,
        inspection_matches_receipt,
        validate_execution_records,
    )
except ModuleNotFoundError:  # Direct ``python scripts/agent_harness.py`` execution.
    from agent_harness_proof import (  # type: ignore[no-redef]
        completion_scope_is_well_formed,
        inspection_matches_receipt,
        validate_execution_records,
    )

try:
    from scripts.agent_harness_runtime import (
        CommandResult,
        Runner,
        build_check_environment,
        build_git_environment,
        canonical_bytes as _canonical_bytes,
        environment_fingerprint as _environment_fingerprint,
        run_command,
        sha256 as _sha256,
        verify_receipt_integrity,
    )
except ModuleNotFoundError:  # Direct ``python scripts/agent_harness.py`` execution.
    from agent_harness_runtime import (  # type: ignore[no-redef]
        CommandResult,
        Runner,
        build_check_environment,
        build_git_environment,
        canonical_bytes as _canonical_bytes,
        environment_fingerprint as _environment_fingerprint,
        run_command,
        sha256 as _sha256,
        verify_receipt_integrity,
    )

try:
    from scripts.agent_harness_workspace import (
        materialize_npm_workspace_dependencies,
    )
except ModuleNotFoundError:  # Direct ``python scripts/agent_harness.py`` execution.
    from agent_harness_workspace import (  # type: ignore[no-redef]
        materialize_npm_workspace_dependencies,
    )


PROJECT_ROOT = Path(__file__).resolve().parents[1]
POLICY_PATH = PROJECT_ROOT / ".agent/harness/policy.yaml"
RUN_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
GIT_OID_PATTERN = re.compile(r"[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?")
verify_receipt_artifacts = receipt_io.verify_receipt_artifacts
seal_receipt = receipt_io.seal_receipt


def load_policy(path: Path = POLICY_PATH) -> dict[str, Any]:
    return _load_policy(path)


def parse_name_status_z(payload: bytes) -> list[str]:
    records = [
        part.decode("utf-8", "surrogateescape")
        for part in payload.split(b"\0")
        if part
    ]
    paths: list[str] = []
    index = 0
    while index < len(records):
        status = records[index]
        index += 1
        if index >= len(records):
            raise ValueError("truncated git --name-status -z output")
        paths.append(records[index])
        index += 1
        if status[:1] in {"R", "C"}:
            if index >= len(records):
                raise ValueError("truncated git rename/copy record")
            paths.append(records[index])
            index += 1
    return _unique(paths)


def parse_porcelain_z(payload: bytes) -> list[str]:
    records = payload.split(b"\0")
    paths: list[str] = []
    index = 0
    while index < len(records):
        record = records[index]
        index += 1
        if not record:
            continue
        if len(record) < 4:
            raise ValueError("invalid git porcelain record")
        status = record[:2].decode("ascii", "replace")
        paths.append(record[3:].decode("utf-8", "surrogateescape"))
        if "R" in status or "C" in status:
            if index >= len(records) or not records[index]:
                raise ValueError("truncated git porcelain rename/copy record")
            paths.append(records[index].decode("utf-8", "surrogateescape"))
            index += 1
    return _unique(paths)


def _git_bytes(project_root: Path, argv: Sequence[str]) -> bytes:
    return subprocess.run(
        ["git", *argv],
        cwd=project_root,
        check=True,
        capture_output=True,
        env=build_git_environment(),
    ).stdout


def _git_text(project_root: Path, argv: Sequence[str]) -> str:
    return _git_bytes(project_root, argv).decode("utf-8", "surrogateescape").strip()


def _resolve_commit(project_root: Path, ref: str) -> str:
    if not ref or ref.startswith("-") or "\0" in ref:
        raise ValueError(f"invalid Git ref: {ref!r}")
    return _git_text(
        project_root,
        ["rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"],
    )


def _git_name_status(project_root: Path, diff_args: Sequence[str]) -> list[str]:
    return parse_name_status_z(
        _git_bytes(
            project_root,
            ["diff", "--name-status", "-z", "--find-renames", *diff_args],
        )
    )


def _unstaged_or_untracked_paths(project_root: Path) -> list[str]:
    unstaged = _git_name_status(project_root, [])
    untracked = [
        item.decode("utf-8", "surrogateescape")
        for item in _git_bytes(
            project_root, ["ls-files", "--others", "--exclude-standard", "-z"]
        ).split(b"\0")
        if item
    ]
    return _unique([*unstaged, *untracked])


def discover_scope(
    project_root: Path,
    *,
    paths: Sequence[str] | None = None,
    staged: bool = False,
    base_ref: str | None = None,
    head_ref: str = "HEAD",
) -> dict[str, Any]:
    selected_modes = sum((bool(paths), staged, base_ref is not None))
    if selected_modes > 1:
        raise ValueError("--path, --staged and --base-ref are mutually exclusive")
    if paths:
        changed_paths = sorted(_unique(_relative_repository_path(path) for path in paths))
        return {
            "mode": "explicit",
            "changed_paths": changed_paths,
            "closure_eligible": False,
        }
    if staged:
        head_oid = _git_text(project_root, ["rev-parse", "HEAD"])
        changed_paths = _git_name_status(project_root, ["--cached"])
        return {
            "mode": "staged",
            "changed_paths": changed_paths,
            "head_oid": head_oid,
            "closure_eligible": bool(changed_paths),
        }
    if base_ref is not None:
        head_oid = _resolve_commit(project_root, head_ref)
        current_head_oid = _resolve_commit(project_root, "HEAD")
        requested_base_oid = _resolve_commit(project_root, base_ref)
        base_oid = _git_text(project_root, ["merge-base", requested_base_oid, head_oid])
        changed_paths = _git_name_status(project_root, [f"{base_oid}...{head_oid}"])
        return {
            "mode": "commit_range",
            "changed_paths": changed_paths,
            "base_ref": base_ref,
            "base_oid": base_oid,
            "head_ref": head_ref,
            "head_oid": head_oid,
            "closure_eligible": bool(changed_paths) and head_oid == current_head_oid,
        }
    payload = _git_bytes(
        project_root,
        ["status", "--porcelain=v1", "-z", "--untracked-files=all"],
    )
    return {
        "mode": "working_tree",
        "changed_paths": parse_porcelain_z(payload),
        "closure_eligible": False,
    }


def validate_completion_scope(scope: Mapping[str, Any]) -> None:
    if scope.get("mode") not in {"staged", "commit_range"}:
        raise ValueError("completion scope must use --staged or --base-ref")
    if not scope.get("changed_paths"):
        raise ValueError("completion scope is empty")
    if not scope.get("closure_eligible"):
        raise ValueError("completion scope is not closure eligible")


def capture_scope_snapshot(
    project_root: Path,
    *,
    mode: str,
    base_oid: str | None = None,
    head_oid: str | None = None,
) -> dict[str, Any]:
    git_head = _git_text(project_root, ["rev-parse", "HEAD"])
    if mode == "staged":
        patch = _git_bytes(project_root, ["diff", "--cached", "--binary", "--full-index"])
        snapshot: dict[str, Any] = {
            "mode": mode,
            "git_head": git_head,
            "changed_paths": _git_name_status(project_root, ["--cached"]),
            "index_tree": _git_text(project_root, ["write-tree"]),
            "cached_patch_sha256": _sha256(patch),
        }
    elif mode == "commit_range":
        if not base_oid or not head_oid:
            raise ValueError("commit_range snapshot requires base_oid and head_oid")
        snapshot = {
            "mode": mode,
            "git_head": git_head,
            "base_oid": base_oid,
            "head_oid": head_oid,
            "changed_paths": _git_name_status(
                project_root, [f"{base_oid}...{head_oid}"]
            ),
        }
    else:
        raise ValueError(f"unsupported completion snapshot mode: {mode}")
    snapshot["scope_sha256"] = _sha256(_canonical_bytes(snapshot))
    return snapshot


def validate_scope_snapshot(scope: Mapping[str, Any], snapshot: Mapping[str, Any]) -> None:
    if sorted(scope.get("changed_paths", [])) != sorted(snapshot.get("changed_paths", [])):
        raise ValueError("scope changed before verification")
    if scope.get("mode") in {"staged", "commit_range"} and scope.get(
        "head_oid"
    ) != snapshot.get("git_head"):
        raise ValueError("source HEAD changed before verification")


def _scope_snapshot(project_root: Path, scope: Mapping[str, Any]) -> dict[str, Any]:
    return capture_scope_snapshot(
        project_root,
        mode=str(scope["mode"]),
        base_oid=scope.get("base_oid"),
        head_oid=scope.get("head_oid"),
    )


@contextmanager
def isolated_verification_workspace(
    project_root: Path,
    scope: Mapping[str, Any],
    *,
    source_snapshot: Mapping[str, Any] | None = None,
) -> Iterator[Path]:
    validate_completion_scope(scope)
    if source_snapshot is not None and dict(source_snapshot) != _scope_snapshot(
        project_root, scope
    ):
        raise ValueError("source scope changed before isolated verification")
    if scope["mode"] == "staged":
        working_paths = set(_unstaged_or_untracked_paths(project_root))
        overlap = sorted(working_paths.intersection(scope["changed_paths"]))
        if overlap:
            raise ValueError(f"staged scope also has unstaged edits: {overlap}")
        checkout_oid = str(scope["head_oid"])
        staged_patch = _git_bytes(
            project_root,
            ["diff", "--cached", "--binary", "--full-index"],
        )
        if source_snapshot is not None and source_snapshot.get(
            "cached_patch_sha256"
        ) != _sha256(staged_patch):
            raise ValueError("source scope changed before isolated verification")
    else:
        checkout_oid = str(scope["head_oid"])
        staged_patch = b""

    with tempfile.TemporaryDirectory(prefix="ai-video-harness-") as temporary:
        checkout = Path(temporary) / "checkout"
        added = False
        try:
            subprocess.run(
                ["git", "worktree", "add", "--detach", "--quiet", str(checkout), checkout_oid],
                cwd=project_root,
                check=True,
                capture_output=True,
                env=build_git_environment(),
            )
            added = True
            if staged_patch:
                subprocess.run(
                    ["git", "apply", "--index", "--binary", "--whitespace=nowarn", "-"],
                    cwd=checkout,
                    input=staged_patch,
                    check=True,
                    capture_output=True,
                    env=build_git_environment(),
                )
            yield checkout
        finally:
            if added:
                subprocess.run(
                    ["git", "worktree", "remove", "--force", str(checkout)],
                    cwd=project_root,
                    check=True,
                    capture_output=True,
                    env=build_git_environment(),
                )


def _resolve_pytest_workers(
    config: Mapping[str, Any],
    policy: Mapping[str, Any],
    *,
    explicit_workers: int | str | None = None,
    test_file_count: int | None = None,
) -> tuple[int, str] | None:
    parallel_cfg = policy.get("pytest_parallel")
    if not isinstance(parallel_cfg, Mapping) or not parallel_cfg.get("enabled", False):
        return None
    if config.get("parallel") is False or "pytest" not in config["argv"]:
        return None
    if importlib.util.find_spec("xdist") is None:
        return None
    raw = (
        explicit_workers
        if explicit_workers is not None
        else os.environ.get("AI_VIDEO_HARNESS_WORKERS")
    )
    if raw is not None and str(raw).strip().lower() in {"0", "1", "off", "false", "serial"}:
        return None
    argv = config["argv"]
    min_targets = int(parallel_cfg.get("min_test_targets", 3))
    explicit_files = (
        test_file_count
        if test_file_count is not None
        else sum(1 for a in argv if isinstance(a, str) and a.startswith("tests/") and a.endswith(".py"))
    )
    has_selector = "-k" in argv or "-m" in argv
    eligible = (
        config.get("parallel") is True
        or explicit_files >= min_targets
        or (explicit_files == 0 and (has_selector or test_file_count is None))
    )
    if not eligible:
        return None
    max_workers = int(parallel_cfg.get("max_workers", 12))
    if raw is None or str(raw).strip().lower() == "auto":
        requested = os.cpu_count() or 1
    else:
        try:
            requested = int(str(raw).strip())
        except ValueError:
            return None
    workers = min(max(requested, 1), max_workers)
    if workers <= 1:
        return None
    return workers, str(parallel_cfg.get("dist", "loadscope"))


def _check_argv(
    config: Mapping[str, Any],
    scope: Mapping[str, Any],
    junit_path: Path | None,
    *,
    workers: int | None = None,
    dist: str = "loadscope",
    test_files_override: Sequence[str] | None = None,
) -> tuple[str, ...]:
    argv = tuple(config["argv"])
    if test_files_override is not None:
        argv = reuse_io.replace_pytest_files(argv, test_files_override)
    if argv[0] == "python":
        argv = (sys.executable, *argv[1:])
    if config.get("scope_diff"):
        if scope["mode"] == "staged":
            argv = ("git", "diff", "--cached", "--check")
        else:
            argv = ("git", "diff", "--check", f"{scope['base_oid']}..{scope['head_oid']}")
    if config.get("task_architecture"):
        base_oid = scope["head_oid"] if scope["mode"] == "staged" else scope["base_oid"]
        argv = (*argv, "--base-ref", str(base_oid))
    if config.get("scope_paths"):
        argv = (*argv, *(f"--paths={path}" for path in scope["changed_paths"]))
    if junit_path is not None and "pytest" in argv:
        argv = (*argv, f"--junitxml={junit_path}")
    if workers is not None and workers > 1 and "pytest" in argv:
        argv = (*argv, "-p", "xdist", "-n", str(workers), "--dist", dist)
    return argv


def _staged_index_fingerprint(project_root: Path) -> tuple[str, int, int, str] | None:
    try:
        head = _git_text(project_root, ["rev-parse", "HEAD"])
        index_path = Path(
            _git_text(project_root, ["rev-parse", "--git-path", "index"])
        )
        if not index_path.is_absolute():
            index_path = project_root / index_path
        st = index_path.stat()
        return (head, st.st_mtime_ns, st.st_size, _sha256(index_path.read_bytes()))
    except (OSError, subprocess.CalledProcessError, ValueError):
        return None


def _verification_snapshot(snapshot_after, source_snapshot):
    try:
        return dict(snapshot_after() if snapshot_after else source_snapshot)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def verify_inspection(
    inspection: Mapping[str, Any],
    policy: Mapping[str, Any],
    *,
    scope: Mapping[str, Any],
    source_snapshot: Mapping[str, Any],
    project_root: Path = PROJECT_ROOT,
    execution_root: Path | None = None,
    runs_dir: Path | None = None,
    run_id: str | None = None,
    policy_sha256: str | None = None,
    workspace_cleanup_required: bool = False,
    snapshot_after: Callable[[], Mapping[str, Any]] | None = None,
    runner: Runner = run_command,
    reuse_prior_runs: bool = False,
    pytest_workers: int | str | None = None,
    fast_staged_drift_check: bool = False,
    workspace_isolated: bool = True,
) -> tuple[Path, bool]:
    validate_completion_scope(scope)
    if inspection.get("unfocused_paths"):
        raise ValueError(
            f"focused verification requires a module mapping: {inspection['unfocused_paths']}"
        )
    if inspection.get("sensitive_paths"):
        raise ValueError(
            f"completion scope contains sensitive paths: {inspection['sensitive_paths']}"
        )
    run_id = run_id or datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise ValueError("run_id must contain only letters, digits, dot, underscore or dash")

    resolved_root = project_root.resolve()
    resolved_execution_root = (execution_root or project_root).resolve()
    selected_runs_dir = runs_dir or (resolved_root / str(policy["runs_dir"]))
    resolved_runs_dir = selected_runs_dir.resolve()
    if not resolved_runs_dir.is_relative_to(resolved_root):
        raise ValueError("runs_dir must stay inside repository")
    run_dir = resolved_runs_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    receipt_path = run_dir / "receipt.json"
    receipt: dict[str, Any] = {
        "schema": "ai-video-agent-harness-run/2",
        "run_id": run_id,
        "status": "running",
        "verification_level": inspection.get("verification_level", "related"),
        "closure_eligible": bool(scope["closure_eligible"])
        and inspection.get("verification_level", "related") != "focused",
        "started_at": datetime.now(UTC).isoformat(),
        "finished_at": None,
        "scope": dict(scope),
        "policy_sha256": policy_sha256
        or _sha256(_canonical_bytes(dict(policy))),
        "environment": _environment_fingerprint(),
        "changed_paths": list(inspection["changed_paths"]),
        "ignored_paths": list(inspection["ignored_paths"]),
        "sensitive_paths": list(inspection.get("sensitive_paths", [])),
        "categories": list(inspection["categories"]),
        "fallback_paths": list(inspection["fallback_paths"]),
        "selected_check_ids": list(inspection["check_ids"]),
        "npm_workspace_dependency_paths": list(
            inspection.get("npm_workspace_dependency_paths", [])
        ),
        "source_snapshot_before": dict(source_snapshot),
        "source_snapshot_after": None,
        "workspace_stable": None,
        "workspace_cleanup_status": (
            "pending" if workspace_cleanup_required else "not_required"
        ),
        "checks": [],
    }
    if not workspace_isolated:
        receipt["workspace_isolated"] = False
    receipt_io.write_receipt(receipt_path, receipt)

    env = build_check_environment()
    passed = True
    interrupted = False
    drift_snapshot = None
    passed_check_ids: set[str] = set()
    passed_files: dict[str, str] = {}
    check_ids = list(inspection["check_ids"])
    reusable_checks: dict[str, dict[str, str]] = {}
    if reuse_prior_runs:
        reusable_checks, _ = reuse_io.find_reusable_checks(
            resolved_runs_dir,
            source_snapshot=source_snapshot,
            policy_sha256=receipt["policy_sha256"],
            environment=receipt["environment"],
            policy=policy,
            exclude_run_id=run_id,
        )
    initial_index_stamp = (
        _staged_index_fingerprint(resolved_root)
        if fast_staged_drift_check and scope.get("mode") == "staged"
        else None
    )
    try:
        for check_index, check_id in enumerate(check_ids, start=1):
            if (
                initial_index_stamp is not None
                and _staged_index_fingerprint(resolved_root) == initial_index_stamp
            ):
                checkpoint = dict(source_snapshot)
            else:
                checkpoint = _verification_snapshot(snapshot_after, source_snapshot)
            if checkpoint != dict(source_snapshot):
                passed = False
                drift_snapshot = checkpoint
                for skipped_id in check_ids[check_index - 1:]:
                    receipt["checks"].append({
                        "check_id": skipped_id, "status": "skipped",
                        "reason": "blocked by source scope change",
                    })
                break
            config = policy["checks"][check_id]
            passed_covering_group = next(
                (
                    group
                    for group in _coverage_groups(policy, check_id)
                    if all(
                        covering_check_id in passed_check_ids
                        for covering_check_id in group
                    )
                ),
                None,
            )
            if passed_covering_group is not None:
                receipt["checks"].append(
                    {
                        "check_id": check_id,
                        "status": "skipped",
                        "reason": "covered by passed checks",
                        "covered_by_check_ids": passed_covering_group,
                    }
                )
                receipt_io.write_receipt(receipt_path, receipt)
                continue
            plain_files = reuse_io.extract_plain_pytest_files(
                config["argv"], cwd=config.get("cwd", ".")
            )
            if check_id in reusable_checks:
                ref = reusable_checks[check_id]
                receipt["checks"].append(
                    {
                        "check_id": check_id,
                        "status": "skipped",
                        "reason": "reused from verified prior receipt",
                        "reused_from_run_id": ref["run_id"],
                        "reused_from_receipt_sha256": ref["receipt_sha256"],
                    }
                )
                print(
                    f"[harness] REUSED {check_id} from={ref['run_id']}",
                    flush=True,
                )
                passed_check_ids.add(check_id)
                if plain_files is not None:
                    for test_file in plain_files:
                        passed_files.setdefault(test_file, check_id)
                receipt_io.write_receipt(receipt_path, receipt)
                continue
            deduplicated_files: list[str] = []
            covered_by_files: dict[str, str] = {}
            remaining_files: list[str] | None = None
            if plain_files is not None:
                omitted = [f for f in plain_files if f in passed_files]
                if omitted:
                    covered_by_files = {f: passed_files[f] for f in omitted}
                    deduplicated_files = omitted
                    remaining = [f for f in plain_files if f not in passed_files]
                    if not remaining:
                        receipt["checks"].append(
                            {
                                "check_id": check_id,
                                "status": "skipped",
                                "reason": "covered by passed test files",
                                "covered_by_files": covered_by_files,
                            }
                        )
                        print(
                            f"[harness] SKIP {check_id} (covered by passed test files)",
                            flush=True,
                        )
                        receipt_io.write_receipt(receipt_path, receipt)
                        continue
                    remaining_files = remaining
            junit_path = None
            if policy.get("capture_pytest_junit", False) and "pytest" in config["argv"]:
                junit_path = run_dir / f"{check_index:02d}-{check_id}.junit.xml"
            parallel_choice = _resolve_pytest_workers(
                config,
                policy,
                explicit_workers=pytest_workers,
                test_file_count=(
                    len(remaining_files)
                    if remaining_files is not None
                    else (len(plain_files) if plain_files is not None else None)
                ),
            )
            workers = parallel_choice[0] if parallel_choice else None
            dist = parallel_choice[1] if parallel_choice else "loadscope"
            argv = _check_argv(
                config,
                scope,
                junit_path,
                workers=workers,
                dist=dist,
                test_files_override=remaining_files,
            )
            cwd = (resolved_execution_root / config.get("cwd", ".")).resolve()
            if not cwd.is_relative_to(resolved_execution_root):
                raise ValueError(f"check {check_id!r} cwd escaped execution root")
            timeout_seconds = float(
                config.get("timeout_seconds", policy["default_timeout_seconds"])
            )
            worker_note = f" workers={workers}" if workers else ""
            dedup_note = f" dedup={len(deduplicated_files)}" if deduplicated_files else ""
            print(
                f"[harness] START {check_id} timeout={timeout_seconds:g}s{worker_note}{dedup_note}",
                flush=True,
            )
            started = time.monotonic()
            try:
                result = runner(
                    argv,
                    cwd,
                    timeout_seconds,
                    env,
                )
            except Exception as exc:
                result = CommandResult(
                    status="failed",
                    exit_code=None,
                    stdout="",
                    stderr="",
                    error=f"{type(exc).__name__}: {exc}",
                )
            duration_ms = round((time.monotonic() - started) * 1000)
            stdout_path = run_dir / f"{check_index:02d}-{check_id}.stdout.log"
            stderr_path = run_dir / f"{check_index:02d}-{check_id}.stderr.log"
            check_record: dict[str, Any] = {
                "check_id": check_id,
                "argv": list(argv),
                "cwd": cwd.relative_to(resolved_execution_root).as_posix() or ".",
                "description": config.get("description", ""),
                "exit_code": result.exit_code,
                "duration_ms": duration_ms,
                "status": result.status,
                "timed_out": result.timed_out,
                "error": result.error,
            }
            if workers is not None:
                check_record["pytest_workers"] = workers
                check_record["pytest_dist"] = dist
            if deduplicated_files:
                check_record["deduplicated_files"] = deduplicated_files
                check_record["covered_by_files"] = covered_by_files
            try:
                check_record["stdout"] = receipt_io.write_artifact(
                    run_dir, stdout_path, result.stdout
                )
                check_record["stderr"] = receipt_io.write_artifact(
                    run_dir, stderr_path, result.stderr
                )
                if junit_path is not None and junit_path.is_file():
                    check_record["junit"] = receipt_io.write_artifact(
                        run_dir, junit_path, junit_path.read_bytes()
                    )
            except OSError as exc:
                check_record["status"] = "failed"
                check_record["error"] = f"artifact write failed: {type(exc).__name__}: {exc}"
            receipt["checks"].append(check_record)
            print(
                f"[harness] {check_record['status'].upper()} {check_id} "
                f"duration={duration_ms / 1000:.3f}s",
                flush=True,
            )
            if result.stdout:
                print(result.stdout, end="" if result.stdout.endswith("\n") else "\n")
            if result.stderr:
                print(
                    result.stderr,
                    end="" if result.stderr.endswith("\n") else "\n",
                    file=sys.stderr,
                )
            if check_record["status"] != "passed":
                passed = False
                for skipped_id in check_ids[check_index:]:
                    receipt["checks"].append(
                        {
                            "check_id": skipped_id,
                            "status": "skipped",
                            "reason": f"blocked by failed check {check_id}",
                        }
                    )
                break
            passed_check_ids.add(check_id)
            if plain_files is not None:
                for test_file in (
                    remaining_files if remaining_files is not None else plain_files
                ):
                    passed_files.setdefault(test_file, check_id)
            receipt_io.write_receipt(receipt_path, receipt)
    except BaseException:
        interrupted = True
        receipt["status"] = "interrupted"
        receipt["failure_reason"] = "verification interrupted"
        receipt["finished_at"] = datetime.now(UTC).isoformat()
        receipt_io.write_receipt(receipt_path, receipt)
        raise

    after = drift_snapshot if drift_snapshot is not None else _verification_snapshot(
        snapshot_after, source_snapshot
    )
    receipt["source_snapshot_after"] = after
    receipt["workspace_stable"] = dict(source_snapshot) == after
    if not receipt["workspace_stable"]:
        passed = False
        receipt["failure_reason"] = "source scope changed during verification"
    if not interrupted:
        receipt["status"] = "passed" if passed else "failed"
    receipt["finished_at"] = datetime.now(UTC).isoformat()
    receipt_io.write_receipt(receipt_path, receipt)
    return receipt_path, passed


def audit_policy_coverage(
    policy: Mapping[str, Any], project_root: Path = PROJECT_ROOT
) -> dict[str, Any]:
    tracked = [
        item.decode("utf-8", "surrogateescape")
        for item in _git_bytes(project_root, ["ls-files", "-z"]).split(b"\0")
        if item
    ]
    return audit_io.audit_policy_coverage(policy, project_root, tracked)


def receipt_freshness(
    receipt: Mapping[str, Any],
    project_root: Path = PROJECT_ROOT,
    receipt_dir: Path | None = None,
) -> dict[str, Any]:
    integrity = verify_receipt_integrity(receipt)
    receipt_checks = receipt.get("checks", [])
    has_artifacts = isinstance(receipt_checks, list) and any(
        key in check
        for check in receipt_checks
        if isinstance(check, dict)
        for key in ("stdout", "stderr", "junit")
    )
    artifact_integrity = (
        verify_receipt_artifacts(receipt, receipt_dir)
        if receipt_dir is not None
        else not has_artifacts
    )
    schema_supported = receipt.get("schema") == "ai-video-agent-harness-run/2"
    workspace_cleanup_confirmed = receipt.get(
        "workspace_cleanup_status", "not_required"
    ) in {"passed", "not_required"}
    raw_scope = receipt.get("scope", {})
    scope = dict(raw_scope) if isinstance(raw_scope, Mapping) else {}
    scope_well_formed = completion_scope_is_well_formed(scope)
    policy: dict[str, Any] | None = None
    policy_loaded = False
    policy_matches = False
    scope_paths_match = False
    inspection_matches = False
    try:
        if not scope_well_formed:
            raise ValueError("receipt has malformed completion scope")
        mode = scope.get("mode")
        if mode == "commit_range":
            base_oid = scope.get("base_oid")
            head_oid = scope.get("head_oid")
            if not isinstance(base_oid, str) or not GIT_OID_PATTERN.fullmatch(base_oid):
                raise ValueError("receipt has invalid base_oid")
            if not isinstance(head_oid, str) or not GIT_OID_PATTERN.fullmatch(head_oid):
                raise ValueError("receipt has invalid head_oid")
            policy_bytes = _git_bytes(
                project_root,
                ["show", f"{head_oid}:.agent/harness/policy.yaml"],
            )
            recomputed_scope_paths = _git_name_status(
                project_root, [f"{base_oid}...{head_oid}"]
            )
        elif mode == "staged":
            policy_bytes = _git_bytes(
                project_root, ["show", ":.agent/harness/policy.yaml"]
            )
            recomputed_scope_paths = _git_name_status(project_root, ["--cached"])
        else:
            raise ValueError("receipt has unsupported completion scope")
        policy_matches = receipt.get("policy_sha256") == _sha256(policy_bytes)
        policy = _load_policy_bytes(policy_bytes, source="receipt-bound policy")
        policy_loaded = True
        scope_paths_match = sorted(scope.get("changed_paths", [])) == sorted(
            recomputed_scope_paths
        )
        expected_inspection = inspect_paths(
            recomputed_scope_paths, policy,
            level=receipt.get("verification_level", "related"),
        )
        inspection_matches = (
            scope_paths_match
            and inspection_matches_receipt(receipt, expected_inspection)
        )
    except (KeyError, OSError, subprocess.CalledProcessError, TypeError, ValueError):
        policy = None
        policy_loaded = False
        policy_matches = False
        scope_paths_match = False
        inspection_matches = False
    snapshot_matches = False
    scope_worktree_clean = False
    try:
        if not scope_well_formed:
            raise ValueError("receipt has malformed completion scope")
        working_paths = set(_unstaged_or_untracked_paths(project_root))
        if scope.get("mode") == "commit_range":
            working_paths.update(_git_name_status(project_root, ["--cached"]))
        scope_worktree_clean = not working_paths.intersection(
            scope.get("changed_paths", [])
        )
        current_snapshot = _scope_snapshot(project_root, scope)
        snapshot_matches = (
            dict(receipt.get("source_snapshot_after") or {}) == current_snapshot
            and current_snapshot.get("git_head") == scope.get("head_oid")
        )
        if scope.get("mode") == "commit_range":
            head_oid = scope.get("head_oid")
            head_ref = scope.get("head_ref")
            snapshot_matches = snapshot_matches and (
                isinstance(head_oid, str)
                and GIT_OID_PATTERN.fullmatch(head_oid) is not None
                and isinstance(head_ref, str)
                and _resolve_commit(project_root, "HEAD") == head_oid
                and _resolve_commit(project_root, head_ref) == head_oid
            )
    except (KeyError, OSError, subprocess.CalledProcessError, TypeError, ValueError):
        snapshot_matches = False
        scope_worktree_clean = False
    execution_report = {
        "check_records_complete": False,
        "check_records_valid": False,
        "coverage_closed_same_run": False,
    }
    if policy is not None:
        execution_report = validate_execution_records(
            receipt,
            policy,
            scope,
            receipt_dir=receipt_dir,
            argv_builder=_check_argv,
        )
    passed = receipt.get("status") == "passed"
    closure_eligible = (
        receipt.get("closure_eligible") is True
        and scope.get("closure_eligible") is True
    )
    workspace_stable_confirmed = (
        receipt.get("workspace_stable") is True
        and isinstance(receipt.get("source_snapshot_before"), Mapping)
        and dict(receipt["source_snapshot_before"])
        == dict(receipt.get("source_snapshot_after") or {})
    )
    self_consistent = integrity and artifact_integrity and schema_supported
    fresh_for_snapshot = all(
        (
            scope_well_formed,
            policy_loaded,
            policy_matches,
            scope_paths_match,
            snapshot_matches,
            scope_worktree_clean,
        )
    )
    complete_completion_proof = all(
        (
            workspace_cleanup_confirmed,
            workspace_stable_confirmed,
            passed,
            closure_eligible,
            inspection_matches,
            execution_report["check_records_complete"],
            execution_report["check_records_valid"],
            execution_report["coverage_closed_same_run"],
        )
    )
    fresh = self_consistent and fresh_for_snapshot and complete_completion_proof
    return {
        "integrity": integrity,
        "artifact_integrity": artifact_integrity,
        "schema_supported": schema_supported,
        "workspace_cleanup_confirmed": workspace_cleanup_confirmed,
        "workspace_stable_confirmed": workspace_stable_confirmed,
        "passed": passed,
        "closure_eligible": closure_eligible,
        "scope_well_formed": scope_well_formed,
        "policy_loaded": policy_loaded,
        "policy_matches": policy_matches,
        "scope_paths_match": scope_paths_match,
        "inspection_matches": inspection_matches,
        **execution_report,
        "snapshot_matches": snapshot_matches,
        "scope_worktree_clean": scope_worktree_clean,
        "self_consistent": self_consistent,
        "fresh_for_snapshot": fresh_for_snapshot,
        "complete_completion_proof": complete_completion_proof,
        "fresh": fresh,
        "verification_level": receipt.get("verification_level", "related"),
        "full_regression_passed": fresh
        and receipt.get("verification_level") == "full",
    }


def main(argv: Sequence[str] | None = None) -> int:
    try:
        from scripts.agent_harness_cli import main as cli_main
    except ModuleNotFoundError:  # Direct script execution.
        from agent_harness_cli import main as cli_main
    return cli_main(argv, harness=sys.modules[__name__])

if __name__ == "__main__":
    raise SystemExit(main())
