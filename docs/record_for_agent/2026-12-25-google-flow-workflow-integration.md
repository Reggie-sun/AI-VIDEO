---
record_kind: architecture_implementation
topic_id: google-flow-workflow-integration-20261225
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Google Flow Workflow Integration Record

Date: 2026-12-25

## Purpose

用户希望将 [WeZZard/antigravity-flow](https://github.com/WeZZard/antigravity-flow) 融入 `AI-VIDEO`，以充分利用其 Google AI **20X Ultra** 月度订阅额度。完成源码只读分析与 `https://flow.google.com/` 0 积分实盘巡检后，按方案 1 落地受控的 Agent-side 适配与执行工作流，不新增脆弱的 CDP/Python `VideoProvider`。

## Current Runtime Truth

- 主仓 `AI-VIDEO`（`main`）集成提交：`78a96906bb98cf50a53825d5423e8febdb9627af`（基线 `585501711bfb419fd18a6d6117e9549120265935`）。
- 零修改范围：`src/ai_video/**`、`AGENTS.md`（158 行 / 15,967 字节，未触及 16,000 字节上限）、`.env`、Secret Service、既有媒体目录、原 34,110 个暂存文件与 7 个未追踪 `.codex/agents/*.toml` 文件均保持原样。
- **实时浏览器巡检事实（2026-12-25，0 积分，纯只读）**：
  - 账户档位：`ULTRA`；时点观察快照 `25,050 个 Google Flow 点数`（刷新 `1月17日09:10`）；`可见水印` 开关观测为 `OFF`（未改动）；未记录任何邮箱、Cookie 或 Token。
  - 生成/消费/删除次数：**0**。因巡检时账户无既有项目，仅打开 1 个空白工作区（`/project/846e2cdb-9102-4b77-b474-c4eb4f2c076f`）用于只读核验 Surfaces 3–7。
  - 图像模式（`x1` 全部 `0 个点数`，14 比例，`x1–x4`）：`Nano Banana 3`（默认，`1K`/`2K`、真实透明底、思考等级 `低/中/高`）、`Nano Banana 2.1`、`Nano Banana 2 Lite`；`Nano Banana Pro` 已下线。
  - 视频模式（无独立运镜/音频面板）：`Omni 1.2 Flash`（`360p`: `3s=3 / 8s=8 / 15s=20 点`；`720p`: `3s=9 / 8s=24 / 15s=60 点`）、`Veo 3.1 - Lite`（`4/6/8 秒`，`5 点`）、`Veo 3.1 - Lite [Lower Priority]`（`4/6/8 秒`，**`0 点`**）；`Omni 1.1 Flash`、`Veo 3.1 - Fast`、`Veo 3.1 - Quality` 已下线。
  - 素材/角色/工具：`+` 选择器 8 类过滤；角色创建器默认 `Nano Banana 3`（6 预设）；工具市场新增 8 个 `“Nano Banana 3”工具`；`创建工具` 当前提示 0 点数。

## Session Work And Decisions

1. **新增项目 Skill 与双端入口**：
   - `.agents/skills/google-flow-authoring/SKILL.md` 及相对软链 `.claude/skills/google-flow-authoring -> ../../.agents/skills/google-flow-authoring`。
   - `.agents/skills/google-flow-authoring/references/flow-surface-catalog.md`（7 界面实盘清单与 0 积分重审 checklist）。
   - `.agents/skills/google-flow-authoring/references/veo-prompt-guide.md`（针对 `Omni 1.2 Flash` / `Veo 3.1 - Lite` / `Nano Banana 3` 的六段式正文内运镜与声音适配指南）。
2. **新增规范文档并接入项目路由**：
   - `docs/google-flow-workflow.md`：定位、实盘校准摘要、生产分工、对上游 `WeZZard/antigravity-flow` 的覆盖/禁用策略、回流与门禁合同、Phase 2 暂缓条件。
   - `docs/canvas-production-harness.md`：在 `Agent Image Authoring Workflow` 第一优先层级内补充 Flow `Nano Banana 3`（2K/透明底/`x4`/角色库/`Shot Explorer`/`Mask Magic`）可选入口，完整保留既有 Antigravity `image-generator`、`ai-video-lite`、Codex `image_gen.imagegen`、本地 ComfyUI 与即梦最后兜底条款。
   - `.agent/context/control-plane-playbook.md`：`Skill Selection` 新增一行 `google-flow-authoring` 路由（更新后 206 行 / 17,916 字节，严格控制在 210 行 / 18,000 字节预算内）。
3. **对齐元信息、边界与路由测试**：
   - `tests/test_skill_descriptions.py` 将 `google-flow-authoring` 纳入 Provider 选择约束检查。
   - `tests/test_runtime_skill_boundary.py` 将 `google-flow-authoring` / `google_flow_authoring` 纳入 Product Runtime 禁用标识。
   - `tests/fixtures/skill-routing-cases.json` 更新 5 条通用/否定/审查用例并新增 `google-flow-video`、`google-flow-image-ingredients` 两条路由用例。
4. **明确冲突裁决**：严禁引入上游插件的 `flow-director`（另建 `storyboard.md`）、`flow-scene-builder`（第二时间线）、`auto`/`full-auto` 无确认整批与失败重抽；保留 `open-video`、`preview_approval`、`generated_source` + `revise_authoring`、逐镜 `video-analysis` MCP Gate、`UNKNOWN` 停机及 `ResolvedTimeline`/HyperFrames 唯一归属。

## Verification And Evidence

- **提交前直跑检查（离线）**：
  - `agent_rules_gate`：`{"ok": true, "proof": "development_governance_only", "errors": []}`
  - `docs_contract_gate check`：通过
  - `agent_harness policy-audit`：通过（`candidate_count: 1351`，0 diagnostic/unmapped/unverified）
  - 定向 `pytest`（6 个测试文件）：`127 passed in 3.34s`
- **提交范围 Harness `related` 验证（`58550171..78a96906`）**：
  - 首次尝试 `google-flow-workflow-20261225-related` 因传入相对 `PATH=".venv/bin:$PATH"` 导致隔离工作树找不到 `.venv/bin/python` 失败（保留该失败收据）。
  - 改用绝对 `PATH="$PWD/.venv/bin:$PATH"` 重跑成功：
    - Receipt（相对路径）：`.agent/harness/runs/google-flow-workflow-20261225-related-r2/receipt.json`
    - 结果：`passed: true`, `fresh: true`, `closure_eligible: true`, `complete_completion_proof: true`, `verification_level: "related"`
    - 通过项：`scope_diff_check`、`docs_contract_check`、`agent_rules_check`、`policy_audit_check`（`candidate_count: 1352`）、`product_runtime_skill_boundary_tests`（2 passed）、`task_architecture_gate`（PASS, 0/0/0）、`open_video_skill_tests`（51 passed）、`seedance_authoring_skill_tests`（9 passed）、`harness_tests`（341 passed, 2 warnings）、`agent_rule_invariants`（44 passed）、`skill_routing_tests`（45 passed）。
- **Git 隔离核验**：提交后 `git diff --cached --name-only | wc -l` 仍为 `34110`，未夹带任何既有暂存或未追踪文件。

## Assessment

- **已验证**：`google-flow-authoring` Skill、双端软链、工作流文档、路由测试、文档预算门禁及 `related` 级 Harness 收据全部通过；`https://flow.google.com/` Surfaces 1–5、7 完成 0 积分实盘核验。
- **自动学习评估**：`no_candidate`（本次为工作流集成与纯只读 UI 校准，不构成多次独立媒体实验蒸馏的经验声明）。
- **未评估项（`NOT_EVALUATED`）**：
  - Surface 6（`场景`、片段编辑器、卡片 `更多选项 -> 下载` 子菜单及 `1080p`/`4K` 下载点数）因账户巡检时无既有片段而未核验；
  - `Omni 1.2 Flash`、`Veo 3.1 - Lite` 与 `Nano Banana 3` 的真实生成画质、人物一致性及中文对白口型同步；
  - Agent 真实自动触发率与 Token 开销（静态路由用例不等于实测触发率）。

## Remaining Risks Or Next Work

- 首次在 Google Flow 真实出片时，须只读核验 Surface 6 卡片 `更多选项 -> 下载` 子菜单各档位与点数，确认后再更新 `flow-surface-catalog.md`。
- 待完成至少 1 个受控真实 Pilot（例如先用 0 点数 `Veo 3.1 - Lite [Lower Priority]` / `Nano Banana 3` 再测 `Omni 1.2 Flash 720p`）后，再评估是否推进 Phase 2（轻量 `flow_handoff.json` 桥接脚本或正式 Python `VideoProvider`）。
- 巡检时打开的空白项目 `/project/846e2cdb-9102-4b77-b474-c4eb4f2c076f` 未产生费用，用户后续可直接复用为首个 Flow 测试画布或自行删除。
- 本次记录未单独刷新 Agent Memory RAG 索引；后续 `retrieve-ai-video-memory` 检索时将按 CLI 增量机制更新。
