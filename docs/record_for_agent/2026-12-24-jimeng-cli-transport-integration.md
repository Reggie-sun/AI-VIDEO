---
record_kind: architecture_implementation
topic_id: jimeng-cli-transport-integration
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Jimeng CLI Transport Integration Record

Date: 2026-12-24

## Purpose

响应用户将即梦接入由 Chrome/Playwright CDP 替换为官方 `dreamina-canvas` CLI 的明确要求，在保留全部历史 CDP 证据与测试 100% 兼容的前提下，将 `JimengCliTransport` 作为一等传输层接入现有 `JimengVideoProvider`、`VideoGenerationService`、`ProductionStateCommitter` 与严格项目 reader 链。

## Current Runtime Truth

- 代码提交：`68858c1b8cc05e05810cd18204d1236f27718178`（仅改动 14 个 Jimeng 相关文件，未触碰仓库内 34,111 个无关暂存文件、`.codex/config.toml` 或 `AGENTS.md` / `control-plane-playbook.md`）。
- 新增模块：[jimeng_cli.py](../../src/ai_video/production/jimeng_cli.py) 实现 `JimengCliTransport`、`sanitize_cli_node_show`、`translate_prompt_to_cli`、`cli_video_params`。
- 模型注册：[jimeng_models.py](../../src/ai_video/production/jimeng_models.py) 依据 `dreamina-canvas 1.6.1` 实时只读能力新增 `seedance_2.6`、`seedance_2.6_flash`、`seedance_2.5_draft`（`browser_supported=False`，`production_qualification="UNQUALIFIED"`，`ratios` 含 `21:9`），保留 4 个历史浏览器模型不变；导出 `BROWSER_JIMENG_MODELS` 与 `CLI_JIMENG_MODELS`。
- 契约与状态机：
  - [jimeng_contracts.py](../../src/ai_video/production/jimeng_contracts.py)：新增 `JIMENG_BROWSER_SECRET_ID` / `JIMENG_CLI_SECRET_ID`、`21:9` 比例、`transport_kind: Literal["browser", "cli"] = "browser"`（`browser` 序列化省略字段以保持历史 hash 零漂移）、可空 `resource_id`、`effect_anchor` 属性与 CLI `node show` 脱敏快照校验。
  - [paid_provider.py](../../src/ai_video/production/paid_provider.py)（0 net line delta）、[video_generation.py](../../src/ai_video/production/video_generation.py)（0 net line delta）、[_state_commit_paid_provider.py](../../src/ai_video/production/_state_commit_paid_provider.py)（0 net line delta）：兼容 CLI 锚点 `<submit_id>:cli` 与 `task_id="cli"` / 字符串运行状态。
  - [_state_commit_jimeng.py](../../src/ai_video/production/_state_commit_jimeng.py)、[_jimeng_project_reader.py](../../src/ai_video/production/_jimeng_project_reader.py)：分别校验 `browser` 与 `cli` 的 `transport_kind`、`effect_anchor` 与快照绑定。
  - [jimeng.py](../../src/ai_video/production/jimeng.py)：接入 `submit_cli`、`_cli_operation`、`get_status`、`fetch`、`recover_unknown`（含传输类型不匹配 fail-closed）与 `promote_sample`。
  - [jimeng_feedback_driver.py](../../scripts/jimeng_feedback_driver.py)：新增 `create_cli_transport(...)` 工厂函数。
- 安全边界：上传、`submit_cli` 与 `promote_sample` 前均校验 `auth account` 的 `sha256(str(userId)) == profile.account_sha256`；`node create video` 不带 `--run`，`node quote` 超 `credit_upper_bound` 或失败在 `admit` 前抛 `JimengSubmitNotDispatched`；`node confirm` 返还的 `creditConfirmationToken` 仅在进程内存传递，绝不落盘或进错误信息；`admit` 后仅发一次 `node run`，超时、非零退出、`items[0].error` 或异常响应一律保持 `OUTCOME_UNKNOWN` 且零重试；`absent` 与 `awaiting_confirmation` 恢复时继续 fail closed。

## Verification And Evidence

- 单元测试与端到端离线测试：[test_jimeng_cli_transport.py](../../tests/test_jimeng_cli_transport.py)（涵盖提示词转换、快照脱敏、账号不匹配阻断、报价超上限阻断、超时零重试、`items[0].error` 保持 `UNKNOWN`、`promote_sample` 账号与分辨率校验、下载 SHA-256 校验、驱动工厂、浏览器恢复 CLI dispatch 阻断，以及经真实 `ProductionStateCommitter` + `VideoGenerationService` + `load_production_project` 的 happy path、`UNKNOWN` 恢复与 `absent`/`awaiting_confirmation` fail-closed）全部通过。
- 历史回归：`tests/test_production_jimeng.py`、`tests/test_jimeng_shot_modes.py`、`tests/test_jimeng_feedback_driver.py` 共 **286 passed**；`tests/test_agent_harness.py` **183 passed**；`ruff check` 全绿；`scripts.docs_contract_gate check`、`scripts.agent_rules_gate`、`scripts.agent_harness policy-audit` 全绿。
- Canonical `.venv` Harness 回执（范围 `ab90b2b83e3a5a2d0f9f8322968c824095c3e041..68858c1b8cc05e05810cd18204d1236f27718178`）：
  - `focused`：`.agent/harness/runs/jimeng-cli-transport-20261224-focused/receipt.json`（`passed: true`, `check_records_valid: true`, `fresh_for_snapshot: true`, `closure_eligible: false`；`production_video_provider_tests` 1,355 项、`production_state_tests` 962 项、`production_reader_tests` 574 项、`harness_tests` 332 项、`vidu_ad_tests` 54 项、`voice_source_routing_tests` 47 项、`existing_tool_contract_tests` 28 项全过）。
  - `related`：`.agent/harness/runs/jimeng-cli-transport-20261224-related/receipt.json`（`passed: true`, `check_records_valid: true`, `closure_eligible: true`, `complete_completion_proof: true`, `fresh: true`, `full_regression_passed: false`；`task_architecture_gate` 在干净快照下 **0 error, 0 warning, 0 info**，另加 `provider_neutral_video_requirement_tests` 529 项、`production_vidu_tests` 191 项、`agent_rule_invariants` 44 项、`product_runtime_skill_boundary_tests` 2 项全过）。
- 0 积分真实 CLI 只读核验：对既有画布 `3980b3ae-8fe6-4926-a6d8-53330e300896` / `node_k0dbjvfczq` / `submitId=6ef0dcd7-cfb5-49b6-941b-d1f8a2290b92` / `resourceId=a6f82f10-bbe0-4a61-b54e-5e8e1acb6edf` 实测 `JimengCliTransport`：`operation status` 返回 `succeeded`、`submissionOutcome: "accepted"`；`node show` 脱敏输出 3,659 字节且不含 `creditConfirmationToken` / `userId` / `displayName` / `requestId` / `consumptionSubject` / `downloadUrl` / `http(s)://`；`resource download` 得 8,357,394 字节，SHA-256 精确匹配 `5c7a4162b9fe34dd5c9c2077864783307a8af9b837ddcac2c9110dfc637c742e`。本次改动 **0 积分消耗**。

## Learning Evaluation

`distill-ai-video-learning` 自动评估结论：`no_candidate`。本记录为传输层架构实现与单次 0 积分只读核验，未新增跨实验重复媒体实测证据，不产生待确认 Learning Claim，也不修改 Skill / Policy / Gate。

## Remaining Risks Or Next Work

- 尚未执行 `full` 级别全仓回归（`related` 回执显式记录 `full_regression_passed: false`）。
- 尚未经由 `JimengCliTransport` 发起真实付费 `submit_once`、`node confirm` 或 `promote_sample` 端到端出片验证；本轮未消耗积分，全部模型维持 `production_qualification="UNQUALIFIED"`。
- 代理链路下 `auth account` 偶发接近 CLI 10 秒超时；纯保存 `node create video` 失败后须先查 `node ls` 再决定是否重试，`node run` 一旦进入 `admit` 绝不重试。
- 本次记录仅写入仓库文档，未触发 RAG 索引重建。

## Agent Guardrails

- 离线单测、`related` Harness 或 0 积分只读下载均不等于真实付费生成成功、模型生产资格获批或成片人工验收。
- 不得回写或删除历史 `JimengBrowserTransport` / CDP 证据文件；新任务优先使用 `create_cli_transport()`。
