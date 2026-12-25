---
record_kind: architecture_implementation
topic_id: harness-perf-overhaul-20261225
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Harness Performance Overhaul Record

Date: 2026-12-25

## Purpose

响应用户对开发 Harness 验证过慢的反馈，先通过 110-Agent 三阶段只读蜂群（80 专家审计 + 20 角色辩论投票 + 10 共识席位）定位根因，再按用户选择的完整方案（P0–P5）在不削弱任何安全不变量的前提下消除单核串行、O(N²) 重复 YAML/依赖加载、覆盖逆序漏跳、跨级从头重跑与巨型 Provider 路由。

## Current Runtime Truth

- 实施提交：`37d828ab14688dad1b08289be07c9edc3341c000`（21 个任务文件，未触碰仓库原有 34,110 个暂存文件）。
- 全部安全护栏保持不变：`harness_pytest_guard` 禁网沙箱（已实测在 `pytest-xdist` 每个 worker 生效）、敏感环境变量剥离、SHA-256 receipt 与 artifact 完整性封存、付费 permit / unknown-stop / exact replay、唯一 `ProductionStateCommitter`、`Legacy 0.1.x` 隔离及 `architecture_gate check`。
- `.venv/bin/python` 已安装 `pytest-xdist 3.9.0` 且确认具备 `LibYAML`（`yaml.__with_libyaml__ == True`）。
- 尚未触发任何 live/付费 Provider 调用或媒体生成。

## Session Work And Decisions

1. **O(N²) 项目读取根因修复**：`cProfile` 实测单次 `approved_repair()` 触发 `9,654` 次 `yaml.safe_load`。在 [src/ai_video/config.py](../../src/ai_video/config.py) 启用 `CSafeLoader`（不可用时回退 `SafeLoader`）；在 [src/ai_video/production/_project_dependency_evidence.py](../../src/ai_video/production/_project_dependency_evidence.py) 新增仅限单次读取生命周期的 `DependencyVerificationCache`，接入 [src/ai_video/production/project.py](../../src/ai_video/production/project.py)（`project.py` 有效行净减 26 行，未突破 1781 baseline）。
2. **Harness 并行、去重、跨级复用与中断清理**：
   - 新增 [scripts/agent_harness_reuse.py](../../scripts/agent_harness_reuse.py)，实现同 run 测试文件去重（修复 `python -m pytest` 的 `-m` 判定边界）与同 `source_snapshot`/`policy_sha256`/`environment` 下的已验签跨级 receipt 复用；拒绝 `workspace_isolated=False` 的未隔离收据被复用。
   - 更新 [scripts/agent_harness_policy.py](../../scripts/agent_harness_policy.py)：用优先级感知 Kahn 拓扑序修复同优先级 `covered_by` / `covers` 逆序漏跳，并校验 `pytest_parallel` 配置（`max_workers: 12`、`dist: worksteal`）。
   - 更新 [scripts/agent_harness.py](../../scripts/agent_harness.py)、[scripts/agent_harness_proof.py](../../scripts/agent_harness_proof.py)、[scripts/agent_harness_runtime.py](../../scripts/agent_harness_runtime.py)、[scripts/agent_harness_cli.py](../../scripts/agent_harness_cli.py) 与 [Makefile](../../Makefile)：接入受控 `pytest-xdist`、快速 staged index 指纹检查、`focused` 就地模式（仅限 `staged` 且可控开关）、中断进程组 `SIGKILL` 清理与 `interrupted` receipt 落盘、`policy-audit --warn-only`、`prune-runs`。
   - 评审阶段补修：`reused` check 正确加入 `passed_check_ids`（两处对称：执行器与证明校验器）；`use_in_place` 在存在无关脏文件时标记 `workspace_isolated=False` 防止被高一级复用。
3. **测试分层与 Provider 路由拆分**：为 5 个重型多镜 E2E 模块打上 `slow_e2e` marker（未删除任何用例）；在 [.agent/harness/policy.yaml](../../.agent/harness/policy.yaml) 将巨型 `production_video_provider` 中的单 Provider 文件拆分为 `jimeng_video_provider`、`vidu_video_provider`、`seedance_video_provider`、`minimax_h3_video_provider`、`comfy_video_provider`，并新增 `ecommerce_production_job_fast_tests` 与 `production_image_fast_tests`。
4. **控制面规则与测试**：按预算规范更新 [AGENTS.md](../../AGENTS.md)（157 行 / 15,804 字节）与 [.agent/context/control-plane-playbook.md](../../.agent/context/control-plane-playbook.md)（205 行 / 17,717 字节）；新增 [tests/test_agent_harness_perf.py](../../tests/test_agent_harness_perf.py) 覆盖拓扑序、`xdist` worker 禁网守卫、同 run 去重与防篡改、跨级复用与失效、未隔离收据禁复用及 `prune-runs`。

## Verification And Evidence

| 场景 | 改造前 | 改造后 | 证据 |
| --- | --- | --- | --- |
| `test_production_final_output.py` + `test_production_state_recovery.py` | `546.9s`（9m 07s，串行单核） | `49.89s`（12w `worksteal` + O(N²) 修复，**11.0×**） | 310 passed |
| `full_tests` 全量（8,811 用例，隔离 worktree + 禁网） | `4,044.7s`（67.4m，max 86.2m） | **`255.13s`（4m 15s）**，**15.9×** | `8,765 passed, 46 skipped, 0 failed` |
| `related` → `full` 同快照跨级复用 | 从头再跑 67–86m | **`23.895s`**（7 项检查直接验签复用） | `full_regression_passed: true` |
| 快门禁（rules / docs / policy-audit / architecture） | — | 全部通过（0 error） | 317 Harness tests in `4.11s` |

Receipts（相对路径）：
- `.agent/harness/runs/harness-perf-overhaul-20261225-related/receipt.json`（`fresh: true`, `verification_level: "related"`）
- `.agent/harness/runs/harness-perf-overhaul-20261225-full/receipt.json`（`fresh: true`, `full_regression_passed: true`, `verification_level: "full"`）

## Assessment

- **已验证**：全部 8,765 个可执行离线用例、前端构建/node 测试、`policy-audit`、`agent_rules_gate`、`docs_contract_gate` 与 `architecture_gate` 在 `.venv` 下全部通过且 receipt 验签新鲜。
- **自动学习评估**：`no_candidate`（本次为单次确定性工程优化，不构成跨多次独立媒体实验的 Learning Claim）。
- **未涉及**：原有 34,110 个暂存文件保持原样；未执行任何 live/付费 Provider 调用；未修改或重建 RAG 索引。

## Remaining Risks Or Next Work

- GitHub Actions 4-vCPU `ubuntu-latest` 上的 `full_tests` 实际耗时仍需下一次真实 PR 实测确认（按本机 12w CPU 耗时推算约 10–15m，低于 `45m` 超时红线；若未来增长接近红线再引入 Matrix 分片）。
- 若后续还需把 `full_tests` 进一步压至 `<2m`，可针对 Top 15 慢测试模块（如 `test_production_ecommerce_job_e2e.py`、`test_production_base_ai_comic_e2e.py`）将重复 `project/manifest` bootstrap 提升为只读 `module` 级 fixture。
- 旧历史收据目录（`.agent/harness/runs/` 约 410MB / 1,668 目录）未自动删除；用户可按需执行 `make harness-prune KEEP_LAST=100` 清理。
