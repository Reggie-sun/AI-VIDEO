---
record_kind: architecture_implementation
topic_id: image-authoring-priority-workflow-20261225
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Image Authoring Priority Workflow Integration Record

Date: 2026-12-25

## Purpose

用户核查 Antigravity 会话 `a7233dec-6686-498a-9ba6-51a0d0a53e80` 时发现其在 GPT 额度耗尽、转用 Gemini/Antigravity 后仍调用即梦（`seedream_5.5`）积分生图，要求在不影响既有工作与进行中实验的前提下，将零浪费生图优先级融入日常工作流。

## Current Runtime Truth

- 主仓 `AI-VIDEO`（`main`）工作流修订提交：`81161f09ce140a3d6f5b577ca20ba237c2d88d71`（初始三级路由）；后续细化为默认显式走反重力内置 `image-generator` 订阅额度（见本记录当前提交）。
- 独立精简内核与重构工作树已对齐代码（均未 push，保持与进行中实验兼容）：
  - `ai-video-lite`（`main`）：`120e806` → `8ece84a`（默认 `--image-provider antigravity`，`34/34` pytest，`1,988 / 2,000` eff LOC）
  - `AI-VIDEO-rebirth`（`refactor/ai-video-rebirth`）：`a382662d` → `b40e093f`（`34/34` pytest）
- 零修改范围：`AI-VIDEO` Python 运行时代码、`.env`、Secret Service、全局 `~/.agents/skills/dreamina-canvas-cli/SKILL.md`、历史媒体目录及仓库原有 34,110 个暂存文件均保持原样；未触发任何 live/付费 Provider 调用。
- 会话 `a7233dec` 进行中的 `projects/breakthrough_stairwell_light` 实验未受影响（`DreaminaCanvasAdapter.create_image(...)` 直接调用兼容保留）。

## Session Work And Decisions

1. **确立 `AI-VIDEO` 三级生图优先级（2026-12-25 修订）**：
   - **默认第一优先（反重力订阅额度 / 0 额外 API 费 / 0 即梦积分）**：复用已有合格本地图，或直接调用 **Antigravity 内置 `image-generator`（Nano Banana，不依赖 Google Cloud `$30` 预付款或 `GEMINI_API_KEY`）**；GPT/Codex 恢复额度时照常可用 `image_gen.imagegen`；需要无云端本地像素保护时可选已封存本地 ComfyUI（`FLUX.2-klein-4B` / `Qwen-Image-Edit-2511` / Masked Image Workflow）。`ai-video-lite compose-frames` 默认 `--image-provider antigravity`（自动复用本地 `board/<shot_id>_start.*`，缺失则输出交接参数由反重力 `image-generator` 生成）。
   - **可选备选（仅显式指定时）**：若日后已激活 Google Cloud 结算与 `GEMINI_API_KEY`，可显式传 `--image-provider gemini` 走 **Gemini API（`gemini-nano-banana-3`，`store=false`）**，默认不自动调用（凭据仅经注入 supplier，不读 `.env`/不回显密钥）。
   - **最后兜底**：**即梦 / Dreamina（`dreamina-canvas` / `Seedream`）生图**仅在其余可用生图模型均无额度且用户明确确认（或在 `ai-video-lite` 显式传 `--allow-dreamina-image-fallback`）时使用；`UNKNOWN` 或非额度失败不得静默回退重试。
2. **明确边界覆盖**：上述优先级在 `AI-VIDEO` 内高于通用 `dreamina-canvas-cli` Skill 的“图片优先即梦”默认条款，但不改变即梦作为视频生成主力的地位，也不削弱任何既有准入、预算、permit 与人工验收门禁。
3. **主仓文档落地**：
   - [AGENTS.md](../../AGENTS.md)：`Task Routing` 表新增一行指向生图工作流（`158` 行 / `15,965` 字节，严格控制在 `180` 行 / `16,000` 字节预算内）。
   - [docs/canvas-production-harness.md](../canvas-production-harness.md)：更新 `Agent Image Authoring Workflow` 首段、`Adapt supported inputs`（补充 Antigravity `image-generator` 并完整保留 Codex `image_gen.imagegen` 细节）以及 `Portrait Input Admission` 尾段兜底约束。

## Verification And Evidence

- 文档预算与门禁：`AGENTS.md` `158` 行 / `15,965` 字节；`agent_rules_gate`、`docs_contract_gate`、`policy-audit` 全部通过（0 error）。
- Harness `related` 验证（`390ac270..81161f09`）：
  - Receipt（相对路径）：`.agent/harness/runs/image-authoring-priority-20261225-related/receipt.json`
  - 结果：`passed: true`, `fresh: true`, `closure_eligible: true`, `verification_level: "related"`（`product_runtime_skill_boundary_tests` 2 passed、`harness_tests` 341 passed、`agent_rule_invariants` 44 passed、`skill_routing_tests` 44 passed）。
- 独立仓库离线测试：`ai-video-lite` 与 `AI-VIDEO-rebirth` 均 `34 passed`，有效行数 `1,988 / 2,000`。

## Assessment

- **已验证**：`AI-VIDEO` 工作流路由与规则门禁、`related` 级 Harness 收据及 `ai-video-lite` / `AI-VIDEO-rebirth` 离线单测全部通过；原有 34,110 个暂存文件保持完整。
- **自动学习评估**：`no_candidate`（本次为用户明确要求的成本与工作流优先级策略更新，非多次独立媒体实验蒸馏的经验声明）。
- **未验证风险**：`GeminiImageAdapter` 针对真实 `GEMINI_API_KEY` 的线上 API 调用尚未执行 live 烟雾测试（`NOT_EVALUATED` live），当前仅完成官方 Interactions API 契约离线校验与单测。

## Remaining Risks Or Next Work

- 后续若需脱离 Antigravity 宿主用 CLI 批量跑 `gemini-nano-banana-3` 自动生图，需在 Secret Service 配置 `GEMINI_API_KEY` 后完成一次有界 live 验证。
- 若后续要把 `ai-video-lite` 独立精简内核正式并入 `AI-VIDEO` 或推送至远端，需按用户明确指令另行推进。
