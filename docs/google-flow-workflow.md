# Google Flow Workflow (20X Ultra Browser Execution)

Date: 2026-12-25

## Positioning & Status

Google Flow（`https://flow.google.com/`）以 **Agent-side 受控浏览器执行工作流**（方案 1）融入 `AI-VIDEO`，通过 Antigravity 内置 `browser` subagent（`Model: "flash"`）消耗用户的 **Google AI Ultra（20X）月度订阅额度**，配套项目 Skill [`google-flow-authoring`](../.agents/skills/google-flow-authoring/SKILL.md)。

- **非 Python `VideoProvider`**：当前**不**新增 `src/ai_video/production/` 下的 CDP/Playwright 适配器，`runtime_skill_calls = 0`，不导出浏览器 Cookie/Token，也不改造 `paid_provider.py` 的 `remote_subscription` 契约。
- **阶段定位**：先用零代码逆向成本把 20X Ultra 额度稳定投入生图、0 积分动态草稿与正片候选；待积累真实 Pilot 成片证据后，再按 `Empirical Validation Priority` 评估是否推进 Phase 2（轻量 Handoff/Ingest Bridge 或正式 Python `VideoProvider`）。

## 2026-12-25 Live Zero-Credit Calibration Summary

基于已登录 `https://flow.google.com/`（`ULTRA` 档位）的纯只读、0 积分巡检（完整清单见 [flow-surface-catalog.md](../.agents/skills/google-flow-authoring/references/flow-surface-catalog.md)）：

- **图像模式（Ultra `x1` 全部 `0 个点数`）**：14 种宽高比、`x1–x4` 输出；可用 `Nano Banana 3`（默认，原生 `1K`/`2K`、真实透明背景、思考等级 `低/中/高`）、`Nano Banana 2.1`、`Nano Banana 2 Lite`。旧版 `Nano Banana Pro` 已下线。
- **视频模式（无独立运镜/音频控制面板，运镜与声音须写入正文）**：
  - `Veo 3.1 - Lite [Lower Priority]`：`4/6/8 秒`，**`0 个点数`**（`素材`/`帧` 读数一致）。
  - `Veo 3.1 - Lite`：`4/6/8 秒`，**`5 个点数`**。
  - `Omni 1.2 Flash`：`3–15 秒`（滑块步长 `1 秒`）；`360p` 为 `3s=3 / 8s=8 / 15s=20 点`，`720p` 为 `3s=9 / 8s=24 / 15s=60 点`。
  - 已下线：`Omni 1.1 Flash`、`Veo 3.1 - Fast`、`Veo 3.1 - Quality`。
- **素材与工具**：`+` 选择器含 8 类过滤（`全部`/`样式`/`图片`/`视频`/`语音`/`角色`/`虚拟形象`/`上传的内容`）；角色创建器默认 `Nano Banana 3`（6 预设）；工具市场新增 8 个 `“Nano Banana 3”工具`（`SVG Editor`、`Image Extract`、`Parallax Poster`、`Blueprint Editor`、`Image Brush`、`Collage`、`Sticker Maker`、`Form Fill`），`创建工具` 当前提示 0 点数。
- **当前 `NOT_EVALUATED` 边界**：
  - **Surface 6（`场景`、片段编辑器、卡片 `更多选项 -> 下载` 子菜单及 `1080p`/`4K` 下载点数）**：巡检时账户无既有视频卡片，**未实盘核验**；首次真实出片后必须先只读查清下载档位与点数，禁止预设 `1080p` 免费或点击付费 `4K`。
  - **真实媒体质量**：`Omni 1.2 Flash` / `Veo 3.1 - Lite` 的画质、人物一致性及中文对白口型同步均为 `NOT_EVALUATED`。

## Production Division of Labor

1. **生图与参考资产（融入 Tier 1，0 即梦积分 / 0 额外 API 费）**
   - 简单单张首帧/修图继续优先 Antigravity 内置 `image-generator`（最快，无需浏览器往返）。
   - 需要 **原生 2K、真实透明底、`x4` 多图择优、`创建角色` 定妆库、`Shot Explorer` 多机位衍生、`Mask Magic` 局部遮罩或 8 个 `“Nano Banana 3”工具`** 时，显式走 Google Flow（`Nano Banana 3`，Ultra 0 点数），产物须按 [Agent Image Authoring Workflow](canvas-production-harness.md#agent-image-authoring-workflow) 实测 SHA/尺寸并经 `generated_source` + `revise_authoring` 导入 Registry。
2. **动态草稿与走位预演（省即梦积分）**
   - 优先用 Flow `Veo 3.1 - Lite [Lower Priority]`（0 点数）或 `Omni 1.2 Flash 360p` 做动作节奏与构图预演，下载后可交 `scripts/draft_preview_assemble.py` 组装审看。
3. **视频正片候选分工**
   - **Google Flow（`Omni 1.2 Flash 720p` / `Veo 3.1 - Lite`）**：作为无台词动作/空镜/B-roll、国际/英文广告视觉、或即梦积分紧张/审核误杀时的显式候选渠道。
   - **即梦 Seedance CLI**：继续保留中文短剧对白、中式表演与多模态视频+音频+多图参考的主力地位，直至有真实 A/B 对比证据改变分工。

## Upstream `WeZZard/antigravity-flow` Override Policy

| 上游模块 | 在 `AI-VIDEO` 内的处置 | 原因 |
| --- | --- | --- |
| 浏览器直达、Fast-Path Auth、`browser_sandbox/` 中转、语义指令 | **采纳** | 与本仓零凭据导出、安全暂停与内置浏览器沙盒一致 |
| `flow-ingredients` / `flow-generate` / `flow-tools` / `flow-sync` | **吸收并受控改造** | 纳入 `google-flow-authoring`，强制手动模式与实时点数 Checkpoint |
| `flow-director`（独立 `storyboard.md`） | **禁用** | 创作意图唯一归 `open-video` / `drama-authoring` / `ecommerce-ad-workflow` |
| `flow-scene-builder`（Flow 内拼片导出终片） | **禁用** | 唯一时间线与渲染器归 `ResolvedTimeline` / HyperFrames |
| `auto` / `full-auto` 自动整批与失败重抽 / 软化 prompt | **禁用** | 违反 `preview_approval`、逐镜 `video-analysis` MCP Gate 与 `UNKNOWN` 停机不变量 |

若用户同时在全局安装了 `WeZZard/antigravity-flow` 插件，在 `AI-VIDEO` 工作区内以 `AGENTS.md`、本文档及 `google-flow-authoring` 为准。

## Ingest, Gate & Recovery Contract

- **提交前**：剧情类新生成必须先完成参考包 `preview_approval`；确认 `智能体设置 -> 生成前先确认 = 始终` 并读取实时点数读数。
- **UNKNOWN 恢复**：超时、断连或未明确返回结果时，停止提交并先只读检查 Flow `所有媒体`，禁止盲目重试或改写提示词重发。
- **逐镜验收**：每段下载到本地工作区的原始 MP4 必须经实测 SHA-256/`ffprobe` 与 project-local `video-analysis` MCP 逐镜 Gate；仅全 `PASS` 推进下一镜。
- **成片导出**：最终剪辑、裁切、混音、字幕与交付一律回到 `ResolvedTimeline` + HyperFrames。
- **后续演进（Phase 2 暂缓）**：仅当至少完成 1 个真实 Google Flow Pilot 并记录质量/稳定性/下载档位实测数据后，再决定是否补轻量 `flow_handoff.json` 导出/回流校验脚本（或进一步评估正式 Python `VideoProvider`）。
