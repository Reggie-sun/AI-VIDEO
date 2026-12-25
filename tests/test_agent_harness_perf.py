"""Tests for Harness parallelism, topological coverage, dedup, reuse, and pruning."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from scripts import agent_harness
from scripts import agent_harness_policy
from scripts import agent_harness_reuse


POLICY_PATH = Path(__file__).resolve().parents[1] / ".agent/harness/policy.yaml"


def _git(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )


def _init_repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "harness@example.invalid")
    _git(tmp_path, "config", "user.name", "Harness Test")
    tracked = tmp_path / "tracked.txt"
    tracked.write_text("base\n", encoding="utf-8")
    _git(tmp_path, "add", "tracked.txt")
    _git(tmp_path, "commit", "-qm", "init")
    return tracked


def test_topological_ordering_places_covering_check_before_covered_at_same_priority() -> None:
    policy = agent_harness.load_policy(POLICY_PATH)
    inspection = agent_harness.inspect_paths(
        [
            "src/ai_video/production/visual_quality.py",
            "scripts/creative_goal_binding.py",
            ".agents/skills/open-video/SKILL.md",
        ],
        policy,
    )
    ids = inspection["check_ids"]
    assert ids.index("creative_goal_binding_tests") < ids.index("visual_quality_tests")
    assert ids.index("creative_goal_binding_tests") < ids.index("open_video_skill_tests")

    full_ids = agent_harness.inspect_paths(["README.md"], policy, level="full")["check_ids"]
    assert full_ids.index("product_runtime_skill_boundary_tests") < full_ids.index("full_tests")


def test_pytest_parallel_policy_validation_rejects_bad_config() -> None:
    policy = agent_harness.load_policy(POLICY_PATH)
    bad = yaml.safe_load(POLICY_PATH.read_text(encoding="utf-8"))
    bad["pytest_parallel"]["max_workers"] = 0
    with pytest.raises(ValueError, match="pytest_parallel.max_workers"):
        agent_harness_policy.validate_policy(bad, source="test")
    bad["pytest_parallel"]["max_workers"] = 4
    bad["pytest_parallel"]["dist"] = "invalid"
    with pytest.raises(ValueError, match="pytest_parallel.dist"):
        agent_harness_policy.validate_policy(bad, source="test")
    assert policy["pytest_parallel"]["enabled"] is True


def test_xdist_workers_inherit_network_guard(tmp_path: Path) -> None:
    test_file = tmp_path / "test_worker_guard.py"
    test_file.write_text(
        "import socket, pytest\n"
        "from scripts import harness_pytest_guard\n"
        "@pytest.mark.parametrize('i', [0, 1, 2, 3])\n"
        "def test_guard_active(i):\n"
        "    assert harness_pytest_guard.network_guard_installed() is True\n"
        "    with pytest.raises(RuntimeError, match='DNS lookup rejected'):\n"
        "        socket.getaddrinfo('api.openai.com', 443)\n",
        encoding="utf-8",
    )
    env = agent_harness.build_check_environment()
    repo_root = POLICY_PATH.parents[2]
    env["PYTHONPATH"] = str(repo_root)
    result = agent_harness.run_command(
        (
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-p",
            "xdist",
            "-n",
            "2",
            "--dist",
            "loadscope",
            str(test_file),
            "-q",
        ),
        repo_root,
        30,
        env,
    )
    assert result.status == "passed", f"{result.stdout}\n{result.stderr}"


def test_intrarun_file_deduplication_and_tamper_rejection(tmp_path: Path) -> None:
    tracked = _init_repo(tmp_path)
    (tmp_path / "tests").mkdir()
    for name in ("test_a.py", "test_b.py"):
        (tmp_path / "tests" / name).write_text("def test_ok(): pass\n", encoding="utf-8")
    policy = {
        "version": 2,
        "runs_dir": "runs",
        "default_timeout_seconds": 10,
        "capture_pytest_junit": False,
        "always_check_ids": [],
        "fallback_check_ids": [],
        "ignored_patterns": [],
        "sensitive_patterns": [],
        "audit_patterns": [],
        "audit_exempt_patterns": [],
        "checks": {
            "first": {"argv": ["python", "-m", "pytest", "tests/test_a.py", "-q"]},
            "second": {"argv": ["python", "-m", "pytest", "tests/test_a.py", "tests/test_b.py", "-q"]},
            "third": {"argv": ["python", "-m", "pytest", "tests/test_a.py", "-q"]},
        },
        "categories": {
            "example": {"patterns": ["tracked.txt"], "check_ids": ["first", "second", "third"]}
        },
    }
    policy_path = tmp_path / ".agent/harness/policy.yaml"
    policy_path.parent.mkdir(parents=True)
    policy_path.write_text(yaml.safe_dump(policy, sort_keys=False), encoding="utf-8")
    _git(tmp_path, "add", ".agent/harness/policy.yaml", "tests/test_a.py", "tests/test_b.py")
    _git(tmp_path, "commit", "-qm", "policy")
    tracked.write_text("changed\n", encoding="utf-8")
    _git(tmp_path, "add", "tracked.txt")

    loaded = agent_harness.load_policy(policy_path)
    scope = agent_harness.discover_scope(tmp_path, staged=True)
    snapshot = agent_harness._scope_snapshot(tmp_path, scope)
    inspection = agent_harness.inspect_paths(scope["changed_paths"], loaded)
    executed: list[tuple[str, ...]] = []

    def runner(argv, cwd, timeout, env):
        executed.append(argv)
        return agent_harness.CommandResult("passed", 0, "ok\n", "")

    receipt_path, passed = agent_harness.verify_inspection(
        inspection,
        loaded,
        scope=scope,
        source_snapshot=snapshot,
        project_root=tmp_path,
        execution_root=tmp_path,
        runs_dir=tmp_path / "runs",
        run_id="dedup-run",
        policy_sha256=hashlib.sha256(policy_path.read_bytes()).hexdigest(),
        runner=runner,
    )
    assert passed is True
    assert len(executed) == 2
    assert "tests/test_a.py" not in executed[1]
    assert "tests/test_b.py" in executed[1]
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["checks"][1]["deduplicated_files"] == ["tests/test_a.py"]
    assert receipt["checks"][2]["status"] == "skipped"
    assert receipt["checks"][2]["reason"] == "covered by passed test files"
    assert agent_harness.receipt_freshness(receipt, tmp_path, receipt_path.parent)["fresh"] is True

    # Tamper covered_by_files owner -> must fail freshness
    tampered = json.loads(receipt_path.read_text(encoding="utf-8"))
    tampered["checks"][2]["covered_by_files"]["tests/test_a.py"] = "nonexistent"
    agent_harness.seal_receipt(tampered)
    assert agent_harness.receipt_freshness(tampered, tmp_path, receipt_path.parent)["fresh"] is False


def test_cross_level_receipt_reuse_and_invalidation(tmp_path: Path) -> None:
    tracked = _init_repo(tmp_path)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_a.py").write_text("def test_ok(): pass\n", encoding="utf-8")
    (tmp_path / "tests/test_b.py").write_text("def test_ok(): pass\n", encoding="utf-8")
    policy = {
        "version": 2,
        "runs_dir": "runs",
        "default_timeout_seconds": 10,
        "capture_pytest_junit": False,
        "always_check_ids": [],
        "fallback_check_ids": [],
        "ignored_patterns": [],
        "sensitive_patterns": [],
        "audit_patterns": [],
        "audit_exempt_patterns": [],
        "checks": {
            "fast": {"argv": ["python", "-m", "pytest", "tests/test_a.py", "-q"]},
            "contract": {"argv": ["python", "-m", "pytest", "tests/test_b.py", "-q"]},
        },
        "categories": {
            "example": {
                "patterns": ["tracked.txt"],
                "focused_check_ids": ["fast"],
                "check_ids": ["fast", "contract"],
            }
        },
    }
    policy_path = tmp_path / ".agent/harness/policy.yaml"
    policy_path.parent.mkdir(parents=True)
    policy_path.write_text(yaml.safe_dump(policy, sort_keys=False), encoding="utf-8")
    _git(tmp_path, "add", ".agent/harness/policy.yaml", "tests/test_a.py", "tests/test_b.py")
    _git(tmp_path, "commit", "-qm", "policy")
    tracked.write_text("v1\n", encoding="utf-8")
    _git(tmp_path, "add", "tracked.txt")

    loaded = agent_harness.load_policy(policy_path)
    policy_sha = hashlib.sha256(policy_path.read_bytes()).hexdigest()
    scope = agent_harness.discover_scope(tmp_path, staged=True)
    snapshot = agent_harness._scope_snapshot(tmp_path, scope)
    executed: list[tuple[str, ...]] = []

    def runner(argv, cwd, timeout, env):
        executed.append(argv)
        return agent_harness.CommandResult("passed", 0, "ok\n", "")

    focused_insp = agent_harness.inspect_paths(scope["changed_paths"], loaded, level="focused")
    agent_harness.verify_inspection(
        focused_insp,
        loaded,
        scope=scope,
        source_snapshot=snapshot,
        project_root=tmp_path,
        execution_root=tmp_path,
        runs_dir=tmp_path / "runs",
        run_id="focused-1",
        policy_sha256=policy_sha,
        runner=runner,
    )
    assert len(executed) == 1

    # Related run on EXACT same snapshot reuses `fast` and only runs `contract`.
    related_insp = agent_harness.inspect_paths(scope["changed_paths"], loaded, level="related")
    related_path, passed = agent_harness.verify_inspection(
        related_insp,
        loaded,
        scope=scope,
        source_snapshot=snapshot,
        project_root=tmp_path,
        execution_root=tmp_path,
        runs_dir=tmp_path / "runs",
        run_id="related-1",
        policy_sha256=policy_sha,
        runner=runner,
        reuse_prior_runs=True,
    )
    assert passed is True
    assert len(executed) == 2
    assert "tests/test_b.py" in executed[1]
    rel_receipt = json.loads(related_path.read_text(encoding="utf-8"))
    assert rel_receipt["checks"][0]["reason"] == "reused from verified prior receipt"
    assert agent_harness.receipt_freshness(rel_receipt, tmp_path, related_path.parent)["fresh"] is True

    # Tampered reference SHA must fail freshness.
    forged = json.loads(related_path.read_text(encoding="utf-8"))
    forged["checks"][0]["reused_from_receipt_sha256"] = "0" * 64
    agent_harness.seal_receipt(forged)
    assert agent_harness.receipt_freshness(forged, tmp_path, related_path.parent)["fresh"] is False

    # Changing 1 byte in staged content invalidates reuse.
    tracked.write_text("v2\n", encoding="utf-8")
    _git(tmp_path, "add", "tracked.txt")
    new_scope = agent_harness.discover_scope(tmp_path, staged=True)
    new_snap = agent_harness._scope_snapshot(tmp_path, new_scope)
    reusable, _ = agent_harness_reuse.find_reusable_checks(
        tmp_path / "runs",
        source_snapshot=new_snap,
        policy_sha256=policy_sha,
        environment=rel_receipt["environment"],
        policy=loaded,
    )
    assert reusable == {}


def test_prune_runs_respects_keep_last_and_gitignore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    runs_dir = tmp_path / ".agent/harness/runs"
    runs_dir.mkdir(parents=True)
    (runs_dir / ".gitignore").write_text("*\n", encoding="utf-8")
    for idx in range(5):
        d = runs_dir / f"run-{idx}"
        d.mkdir()
        (d / "receipt.json").write_text(json.dumps({"status": "passed"}), encoding="utf-8")
        os.utime(d, (1000 + idx * 10, 1000 + idx * 10))
    policy = {"version": 2, "runs_dir": ".agent/harness/runs"}
    monkeypatch.setattr(agent_harness, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(agent_harness, "load_policy", lambda: policy)
    assert agent_harness.main(["prune-runs", "--keep-last", "2", "--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["removed_count"] == 3
    assert all((runs_dir / f"run-{i}").is_dir() for i in range(5))

    assert agent_harness.main(["prune-runs", "--keep-last", "2"]) == 0
    assert (runs_dir / ".gitignore").is_file()
    assert sorted(p.name for p in runs_dir.iterdir() if p.is_dir()) == ["run-3", "run-4"]


def test_provider_split_keeps_focused_narrow_and_related_safe() -> None:
    policy = agent_harness.load_policy(POLICY_PATH)
    jimeng_focused = agent_harness.inspect_paths(
        ["src/ai_video/production/jimeng.py"], policy, level="focused"
    )
    assert jimeng_focused["check_ids"] == ["jimeng_provider_tests"]
    jimeng_related = agent_harness.inspect_paths(
        ["src/ai_video/production/jimeng.py"], policy, level="related"
    )
    assert {"jimeng_provider_tests", "paid_provider_safety_tests", "task_architecture_gate"} <= set(
        jimeng_related["check_ids"]
    )
    assert "production_video_provider_tests" not in jimeng_related["check_ids"]


def test_reused_check_covers_dedup_and_unisolated_receipt_cannot_be_reused(tmp_path: Path) -> None:
    tracked = _init_repo(tmp_path)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_a.py").write_text("def test_ok(): pass\n", encoding="utf-8")
    (tmp_path / "tests/test_b.py").write_text("def test_ok(): pass\n", encoding="utf-8")
    policy = {
        "version": 2,
        "runs_dir": "runs",
        "default_timeout_seconds": 10,
        "capture_pytest_junit": False,
        "always_check_ids": [],
        "fallback_check_ids": [],
        "ignored_patterns": [],
        "sensitive_patterns": [],
        "audit_patterns": [],
        "audit_exempt_patterns": [],
        "checks": {
            "fast": {"argv": ["python", "-m", "pytest", "tests/test_a.py", "-q"]},
            "combo": {"argv": ["python", "-m", "pytest", "tests/test_a.py", "tests/test_b.py", "-q"]},
        },
        "categories": {
            "example": {
                "patterns": ["tracked.txt"],
                "focused_check_ids": ["fast"],
                "check_ids": ["fast", "combo"],
            }
        },
    }
    policy_path = tmp_path / ".agent/harness/policy.yaml"
    policy_path.parent.mkdir(parents=True)
    policy_path.write_text(yaml.safe_dump(policy, sort_keys=False), encoding="utf-8")
    _git(tmp_path, "add", ".agent/harness/policy.yaml", "tests/test_a.py", "tests/test_b.py")
    _git(tmp_path, "commit", "-qm", "policy")
    tracked.write_text("v1\n", encoding="utf-8")
    _git(tmp_path, "add", "tracked.txt")

    loaded = agent_harness.load_policy(policy_path)
    policy_sha = hashlib.sha256(policy_path.read_bytes()).hexdigest()
    scope = agent_harness.discover_scope(tmp_path, staged=True)
    snapshot = agent_harness._scope_snapshot(tmp_path, scope)

    def runner(argv, cwd, timeout, env):
        return agent_harness.CommandResult("passed", 0, "ok\n", "")

    # Unisolated in-place receipt must NOT be eligible for reuse.
    focused_insp = agent_harness.inspect_paths(scope["changed_paths"], loaded, level="focused")
    agent_harness.verify_inspection(
        focused_insp, loaded, scope=scope, source_snapshot=snapshot,
        project_root=tmp_path, execution_root=tmp_path, runs_dir=tmp_path / "runs",
        run_id="dirty-focused", policy_sha256=policy_sha, runner=runner,
        workspace_isolated=False,
    )
    env_fp = agent_harness._environment_fingerprint()
    reusable, _ = agent_harness_reuse.find_reusable_checks(
        tmp_path / "runs", source_snapshot=snapshot, policy_sha256=policy_sha,
        environment=env_fp, policy=loaded,
    )
    assert reusable == {}

    # Isolated receipt IS reusable and covers dedup of `combo` in `related`.
    agent_harness.verify_inspection(
        focused_insp, loaded, scope=scope, source_snapshot=snapshot,
        project_root=tmp_path, execution_root=tmp_path, runs_dir=tmp_path / "runs",
        run_id="clean-focused", policy_sha256=policy_sha, runner=runner,
        workspace_isolated=True,
    )
    related_insp = agent_harness.inspect_paths(scope["changed_paths"], loaded, level="related")
    related_path, passed = agent_harness.verify_inspection(
        related_insp, loaded, scope=scope, source_snapshot=snapshot,
        project_root=tmp_path, execution_root=tmp_path, runs_dir=tmp_path / "runs",
        run_id="related-dedup-after-reuse", policy_sha256=policy_sha, runner=runner,
        reuse_prior_runs=True,
    )
    assert passed is True
    rel_receipt = json.loads(related_path.read_text(encoding="utf-8"))
    assert rel_receipt["checks"][0]["reason"] == "reused from verified prior receipt"
    assert rel_receipt["checks"][1]["deduplicated_files"] == ["tests/test_a.py"]
    assert rel_receipt["checks"][1]["covered_by_files"] == {"tests/test_a.py": "fast"}
    assert agent_harness.receipt_freshness(rel_receipt, tmp_path, related_path.parent)["fresh"] is True
