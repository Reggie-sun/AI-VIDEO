"""Command-line stage selection for the exact-snapshot development Harness."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Sequence


def _add_scope_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--path", action="append", help="Advisory inspect path; repeatable.")
    parser.add_argument("--staged", action="store_true", help="Use the exact staged index delta.")
    parser.add_argument("--base-ref", help="Use merge-base(base-ref, head-ref)..head-ref.")
    parser.add_argument("--head-ref", default="HEAD", help="Commit-range head (default: HEAD).")
    parser.add_argument(
        "--level", choices=("focused", "related", "full"), default="related",
        help="focused: affected modules; related: modules and contracts; full: every suite.",
    )


def main(argv: Sequence[str] | None = None, *, harness) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    inspect_parser = subparsers.add_parser(
        "inspect", help="Show engineering-completion checks, not media-submit readiness."
    )
    verify_parser = subparsers.add_parser(
        "verify", help="Run engineering-completion checks and write a receipt."
    )
    receipt_parser = subparsers.add_parser(
        "verify-receipt", help="Verify receipt integrity and freshness."
    )
    audit_parser = subparsers.add_parser(
        "policy-audit", help="Fail on unmapped owned repository files."
    )
    audit_parser.add_argument(
        "--warn-only",
        action="store_true",
        help="Print audit report and exit 0 even when findings exist.",
    )
    prune_parser = subparsers.add_parser(
        "prune-runs", help="Remove old Harness receipt directories."
    )
    prune_parser.add_argument("--keep-last", type=int, default=100)
    prune_parser.add_argument("--dry-run", action="store_true")
    _add_scope_arguments(inspect_parser)
    _add_scope_arguments(verify_parser)
    verify_parser.add_argument("--run-id")
    verify_parser.add_argument(
        "--no-reuse",
        action="store_true",
        help="Disable reusing passed checks from identical-snapshot receipts.",
    )
    verify_parser.add_argument(
        "--workers",
        help="Override pytest-xdist workers (integer, auto, or 1/off for serial).",
    )
    receipt_parser.add_argument("receipt", type=Path)
    receipt_parser.add_argument("--require-level", choices=("related", "full"))
    for command in ("prepare-assembly-review", "verify-assembly"):
        assembly = subparsers.add_parser(command, help="Bind existing media and per-cut review evidence; no Production acceptance.")
        assembly.add_argument("--video", type=Path, required=True)
        assembly.add_argument("--timeline", type=Path, required=True)
        assembly.add_argument("--render-report", type=Path, required=True)
        if command == "prepare-assembly-review":
            assembly.add_argument("--output", type=Path, required=True)
        else:
            assembly.add_argument("--answers", type=Path)
            assembly.add_argument("--deterministic-plan", type=Path)
            assembly.add_argument("--require-spatial-plan", action="store_true")
            assembly.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    if args.command in {"prepare-assembly-review", "verify-assembly"}:
        from scripts.agent_harness_assembly import prepare_assembly, verify_assembly

        try:
            paths = dict(video=args.video, timeline=args.timeline, render_report=args.render_report)
            if args.command == "prepare-assembly-review":
                template = prepare_assembly(**paths)
                with args.output.open("x", encoding="utf-8") as stream:
                    stream.write(json.dumps(template, ensure_ascii=False, indent=2) + "\n")
                report = dict(verdict="not_evaluated", template=str(args.output),
                    production_acceptance="NOT_EVALUATED")
            else:
                report = verify_assembly(
                    **paths,
                    answers=args.answers,
                    deterministic_plan=args.deterministic_plan,
                    require_spatial_plan=args.require_spatial_plan,
                )
                if args.output is not None:
                    args.output.parent.mkdir(parents=True, exist_ok=True)
                    with args.output.open("x", encoding="utf-8") as stream:
                        stream.write(
                            json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
                        )
        except (OSError, ValueError, KeyError):
            print(json.dumps(dict(verdict="not_evaluated", error="assembly_review_input_invalid",
                production_acceptance="NOT_EVALUATED")))
            return 2
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
        return 0 if args.command == "prepare-assembly-review" or report["verdict"] == "pass" else 1

    if args.command == "verify-receipt":
        receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
        report = harness.receipt_freshness(receipt, receipt_dir=args.receipt.resolve().parent)
        print(json.dumps(report, sort_keys=True))
        sufficient = args.require_level != "full" or report["full_regression_passed"]
        return 0 if report["fresh"] and sufficient else 1

    policy = harness.load_policy()
    if args.command == "prune-runs":
        runs_dir = (harness.PROJECT_ROOT / str(policy["runs_dir"])).resolve()
        keep_last = max(args.keep_last, 0)
        now = time.time()
        entries = []
        if runs_dir.is_dir():
            for child in runs_dir.iterdir():
                if child.name == ".gitignore" or child.is_symlink() or not child.is_dir():
                    continue
                entries.append((child.stat().st_mtime, child))
        entries.sort(key=lambda item: item[0], reverse=True)
        removed: list[str] = []
        kept_active: list[str] = []
        for mtime, child in entries[keep_last:]:
            receipt_file = child / "receipt.json"
            if receipt_file.is_file() and (now - mtime) < 3600:
                try:
                    if json.loads(receipt_file.read_text(encoding="utf-8")).get("status") == "running":
                        kept_active.append(child.name)
                        continue
                except (OSError, json.JSONDecodeError):
                    pass
            if not args.dry_run:
                shutil.rmtree(child)
            removed.append(child.name)
        print(
            json.dumps(
                {
                    "runs_dir": str(runs_dir),
                    "keep_last": keep_last,
                    "dry_run": bool(args.dry_run),
                    "removed_count": len(removed),
                    "kept_active_count": len(kept_active),
                },
                sort_keys=True,
            )
        )
        return 0

    if args.command == "policy-audit":
        report = harness.audit_policy_coverage(policy)
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
        has_findings = any(
            report[key]
            for key in (
                "unmapped_paths",
                "unverified_paths",
                "missing_check_test_paths",
                "unreferenced_test_paths",
                "docs_contract_diagnostics",
            )
        )
        return 0 if args.warn_only or not has_findings else 1

    receipt_path: Path | None = None
    try:
        scope = harness.discover_scope(
            harness.PROJECT_ROOT,
            paths=args.path,
            staged=args.staged,
            base_ref=args.base_ref,
            head_ref=args.head_ref,
        )
    except (ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))

    if args.command == "inspect":
        inspection = harness.inspect_paths(scope["changed_paths"], policy, level=args.level)
        inspection["scope"] = scope
        inspection["verification_purpose"] = "engineering_completion"
        inspection["media_submit_authority"] = False
        inspection["media_acceptance_authority"] = False
        print(json.dumps(inspection, ensure_ascii=False, sort_keys=True, indent=2))
        return 0

    try:
        harness.validate_completion_scope(scope)
        source_snapshot = harness._scope_snapshot(harness.PROJECT_ROOT, scope)
        harness.validate_scope_snapshot(scope, source_snapshot)
        focused_mode = os.environ.get("AI_VIDEO_HARNESS_FOCUSED_WORKTREE", "off").lower()
        working_paths = set(harness._unstaged_or_untracked_paths(harness.PROJECT_ROOT))
        use_in_place = (
            args.level == "focused"
            and scope.get("mode") == "staged"
            and focused_mode != "worktree"
            and not working_paths.intersection(scope["changed_paths"])
        )
        reuse_prior_runs = (not args.no_reuse) and args.level in {"related", "full"}
        if use_in_place:
            execution_root = harness.PROJECT_ROOT
            execution_policy_path = execution_root / ".agent/harness/policy.yaml"
            execution_policy = harness.load_policy(execution_policy_path)
            inspection = harness.inspect_paths(
                scope["changed_paths"], execution_policy, level=args.level
            )
            if inspection["unfocused_paths"]:
                raise ValueError(
                    "focused verification requires a module mapping: "
                    f"{inspection['unfocused_paths']}"
                )
            receipt_path, passed = harness.verify_inspection(
                inspection,
                execution_policy,
                scope=scope,
                source_snapshot=source_snapshot,
                project_root=harness.PROJECT_ROOT,
                execution_root=execution_root,
                run_id=args.run_id,
                policy_sha256=harness._sha256(execution_policy_path.read_bytes()),
                workspace_cleanup_required=False,
                snapshot_after=lambda: harness._scope_snapshot(harness.PROJECT_ROOT, scope),
                reuse_prior_runs=reuse_prior_runs,
                pytest_workers=args.workers,
                fast_staged_drift_check=True,
                workspace_isolated=not working_paths,
            )
        else:
            with harness.isolated_verification_workspace(
                harness.PROJECT_ROOT, scope, source_snapshot=source_snapshot
            ) as execution_root:
                execution_policy_path = execution_root / ".agent/harness/policy.yaml"
                execution_policy = harness.load_policy(execution_policy_path)
                inspection = harness.inspect_paths(
                    scope["changed_paths"], execution_policy, level=args.level
                )
                if inspection["unfocused_paths"]:
                    raise ValueError(
                        "focused verification requires a module mapping: "
                        f"{inspection['unfocused_paths']}"
                    )
                harness.materialize_npm_workspace_dependencies(
                    harness.PROJECT_ROOT,
                    execution_root,
                    execution_policy,
                    inspection["check_ids"],
                )
                receipt_path, passed = harness.verify_inspection(
                    inspection,
                    execution_policy,
                    scope=scope,
                    source_snapshot=source_snapshot,
                    project_root=harness.PROJECT_ROOT,
                    execution_root=execution_root,
                    run_id=args.run_id,
                    policy_sha256=harness._sha256(execution_policy_path.read_bytes()),
                    workspace_cleanup_required=True,
                    snapshot_after=lambda: harness._scope_snapshot(harness.PROJECT_ROOT, scope),
                    reuse_prior_runs=reuse_prior_runs,
                    pytest_workers=args.workers,
                    fast_staged_drift_check=scope.get("mode") == "staged",
                )
            harness.receipt_io.record_workspace_cleanup(receipt_path, status="passed")
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        if receipt_path is not None and receipt_path.is_file():
            try:
                harness.receipt_io.record_workspace_cleanup(
                    receipt_path,
                    status="failed",
                    error=f"isolated workspace cleanup failed: {exc}",
                )
            except (OSError, ValueError, json.JSONDecodeError):
                pass
        print(json.dumps({"status": "failed", "error": str(exc)}, sort_keys=True))
        return 2
    print(
        json.dumps(
            {
                "status": "passed" if passed else "failed",
                "receipt": receipt_path.relative_to(harness.PROJECT_ROOT).as_posix(),
            },
            sort_keys=True,
        )
    )
    return 0 if passed else 1
