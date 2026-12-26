---
name: google-flow-authoring
description: "Use only after Google Flow (flow.google.com, 20X Ultra subscription via Antigravity built-in browser) is selected for an approved AI-VIDEO Shot or reference asset: adapt prompts, Ingredients/Frames bindings, live credit checks, and zero-credit read-only UI calibration. Generic T2V or I2V terms do not select this Provider. Not for Seedance, H3, Vidu, new story design, final scene assembly, or single-Shot Gate review."
---

# Google Flow Authoring

面向已选定 **Google Flow**（`https://flow.google.com/`，通过 Antigravity 内置 `browser` subagent 操作 **20X Ultra 订阅额度**）的受控 Agent-side 适配与执行指导。本 Skill 吸收 `WeZZard/antigravity-flow` 的浏览器操作、提示词与只读 UI 校准方法，并严格服从 `AI-VIDEO` 的创作、时间线、授权与验收门禁。

## Scope & Conflict Boundary vs `WeZZard/antigravity-flow`

- `runtime_skill_calls = 0`；`src/ai_video/**` 不得导入或调用本 Skill。Python Runtime 不直接驱动内置浏览器。
- 只消费**已批准**的 AI-VIDEO `Shot Contract`、参考包需求或生图意图；通用 `T2V`/`I2V` 术语不自动选择 Google Flow。
- 若本机同时安装了全局 `WeZZard/antigravity-flow` 插件，在 `AI-VIDEO` 工作区内一律以本仓库规则（`AGENTS.md`）与本 Skill 为准，**严禁**执行以下冲突行为：
  - 用 `flow-director` 另建 `storyboard.md` 替代 `open-video` / `drama-authoring` / `ecommerce-ad-workflow`；
  - 用 `flow-scene-builder` 在 Flow `Scenes` 里拼片导出替代 `ResolvedTimeline` / HyperFrames 唯一时间线与渲染器；
  - 启用 `auto` / `full-auto` 无人值守整批生成、失败自动重抽、或自动软化提示词绕过审核；
  - 跳过付费/提交前的 `preview_approval`（用户预览参考包并认可）或生成后的 Per-Shot `video-analysis` MCP 逐镜 Gate；
  - 在 `UNKNOWN`（超时/断连/结果不明）时盲目重交或重复扣费。

## Browser & Execution Channels (Route A / Route B / Read-Only)

2026-12-25 实盘对照表明：Antigravity 内置 `Chromium 152` 在 `Nano Banana 3` 生成时会触发 `我们发现了一些异常活动`（reCAPTCHA，0 扣点）；同一 ULTRA 账号与代理下，系统真实 Google Chrome 149 首次即通过。因此执行通道严格分层：

1. **Primary Route A — `gflow-cli` / `gflow` MCP（首选生成通道）**
   - 二进制：`/home/reggie/.local/bin/gflow`（`v0.123.0`），独立配置目录 `/home/reggie/.local/share/gflow-cli` 与 `GFLOW_CLI_ENV_FILE=/home/reggie/.local/share/gflow-cli/.env`（**隔离**仓库根 `.env`，防止误读项目凭据）。
   - **硬锁定安全参数**：`CHROME_BINARY=/usr/bin/google-chrome`（仅进程环境变量，不进 `.env`）、`GFLOW_CLI_BROWSER_VISIBILITY=headed`、`GFLOW_CLI_TRANSPORT=ui_automation`、`GFLOW_CLI_BROWSER_PROXY=http://127.0.0.1:17987`、`GFLOW_CLI_MAX_CREDITS=30`、`GFLOW_CLI_WIRE_READS=0`、`GFLOW_CLI_TELEMETRY=0`、`GFLOW_CLI_AGENT_CENTRIC_COMPOSER=1`（本 ULTRA 账号使用 Flow `2026-12-15` agent-centric `direct_command` `/` 菜单布局 `#2109`；`--max-credits` 仍经实时 UI 读取报价并硬拦截）。禁止切回 headless token-minting 或绕过 reCAPTCHA。
   - **关键退出码与恢复**：
     - `exit 45`（`CreditCapExceededError`）：单次估算超 `GFLOW_CLI_MAX_CREDITS` 上限，立即停止并核对是否需要显式授权；
     - `exit 46`（`UploadConsentRequiredError`）：本地文件首次上传触发一次性素材权利同意弹窗；`gflow` 不会代点，须账号所有者执行一次 `gflow auth accept-upload-terms` 或在 Flow 网页手动上传同意（项目内已有媒体 UUID 无需上传即可绑定）；
     - `exit 23`（`UiSelectorDriftError`）：新 Chrome profile 首次进入项目可能弹出一次性 `320×180` 引导模态框遮挡聚焦（0 扣点，关闭/按 `Escape` 后恢复）；持续出现再停止排查；
     - `exit 11`（`ConfigurationError`）：如 `veo-lite-lp` 面板未渲染 `--duration` 控件，应省略 `--duration` 使用 Flow 默认时长；
     - `exit 10`（`WafRejectionError` / `PUBLIC_ERROR_UNUSUAL_ACTIVITY`）：风控拒绝，冷却可能长达数小时，**严禁快速重试**；
     - `exit 4`（`RateLimitError`）：触发限流，停止当前批次并报告；
     - `OUTCOME_UNKNOWN`：一律先执行 `gflow reconcile <id>`（及只读查 `所有媒体`），严禁盲目重交。
   - **当前状态**：`gflow` CLI **与 `gflow mcp run` stdio JSON-RPC（41 个工具，实测 `~/.gemini/config/mcp_config.json` 17 项环境变量）** 均已完成鉴权态 **0 积分端到端实测通过**（`nano3` `2k` T2I `2720×1530` JPEG + `veo-lite-lp` I2V `--max-credits 0` `1280×720` `8s` MP4，`route: "ui"`，`visibility: "headed"`，`25,026 -> 25,026` 实扣 `0` 点）。MCP 图片返回键名为 `flow_media_id`（用于免上传绑定项目内视频首帧）。Antigravity 桌面端重启后既有内建 MCP 会话也会载入新配置；本地图片上传同意（视频上传同意已记录）、付费 `omni-1.2-flash`（经 `gflow`）、`gflow_reconcile_task` 仍为 `NOT_EVALUATED`。
2. **Fallback Route B — 真实 Google Chrome 149 via `chrome-devtools` MCP**
   - 当 `gflow` 尚未鉴权或需人工接管 UI 核验时使用；必须使用真实键盘事件 **`type_text`** 输入提示词，**禁止**使用 `.fill()`。遇到弹窗遮挡先按 `Escape`。本机中文系统 Chrome 默认下载目录为 `/home/reggie/下载/`。
   - 注意：`生成动画` 入口默认视频输出数量为 **`x2`（`48 个点数`）**，提交前必须显式切回 `x1`。
3. **Read-Only Calibration — Antigravity 内置 `browser` subagent（`Chromium 152`）**
   - 仅限 **0 积分纯只读 UI 校准**（`flow-sync`）；**严禁**用内置 `Chromium 152` 提交图片或视频生成。同一校准会话复用已有 `conversationId`。

## Auth, Safety & File Staging Contract

- **直达入口**：始终直接打开 `https://flow.google.com/`，避免 `labs.google/fx/tools/flow` 旧重定向触发多余的 `accounts.google.com` SSO 跳转。
- **快速登录核验（Fast-Path Auth Check）**：先检查当前标签页视觉与 DOM 信号（`账号详情`/`Account details` 与 `ULTRA` 标识、`+ 新建项目`/`+ New project`、已有项目卡片、无 `Sign in` 按钮），确认已登录则直接继续；禁止通过脚本读取 `document.cookie`、`localStorage` 或 `sessionStorage`。
- **硬安全暂停**：遇到 Google 登录页（`accounts.google.com`）、CAPTCHA / 人机验证、或点数耗尽/付费页（`PAYMENT_REQUIRED`）时立即停止并请用户手动处理，严禁尝试求解或绕过。
- **本地文件中转**：
  - Route A（`gflow` MCP）：受 `GFLOW_CLI_MCP_INPUT_DIRS=/home/reggie/vscode_folder/AI-VIDEO` 与 `GFLOW_CLI_OUTPUT_DIR=/home/reggie/vscode_folder/AI-VIDEO/runs/gflow-outputs` 约束。
  - Route B（`chrome-devtools` MCP）：从 `/home/reggie/下载/` 以 exact copy 转入工作区目录并实测 SHA-256 / 尺寸 / `ffprobe`。
  - 只读 `browser` subagent：沿用 `<Artifact Directory Path>/browser_sandbox/{uploads,references}/`。

## Calibrated Model & Credit Strategy (2026-12-25)

完整 7 个界面的实盘校准标签、14 种图片宽高比、全部视频积分表、工具清单与 `NOT_EVALUATED` 边界见 [flow-surface-catalog.md](./references/flow-surface-catalog.md)。

| 用途 | 推荐模型 / 入口（手动模式） | 2026-12-25 实盘单次（`x1`）点数（Ultra） |
| --- | --- | --- |
| 日常生图 / 透明底 / 原生 2K 参考 | `Nano Banana 3`（`1K`/`2K`，14 比例，`x1–x4`） | **`0 个点数`** |
| 快速草图 / 备选生图 | `Nano Banana 2.1` / `Nano Banana 2 Lite` | **`0 个点数`** |
| 角色定妆库 / 多角度 / 遮罩修图 | `创建角色`（默认 `Nano Banana 3`）/ `Shot Explorer` / `Mask Magic` / 8 个 `“Nano Banana 3”工具` | 生成/工具构建按界面实时读数确认（创建工具目前 0 点数） |
| 0 积分动态草稿 / 走位节奏预演 | `Veo 3.1 - Lite [Lower Priority]`（`4/6/8 秒`） | **`0 个点数`** |
| 低成本动态草稿（更长时长/可控画幅） | `Omni 1.2 Flash`（`360p`，`3–15 秒`） | `3s=3 点`、`8s=8 点`、`15s=20 点` |
| 正片候选（多参考/首尾帧） | `Omni 1.2 Flash`（`720p`，`3–15 秒`） | `3s=9 点`、`8s=24 点`、`15s=60 点` |
| 固定 4/6/8 秒低价候选 | `Veo 3.1 - Lite`（`4/6/8 秒`） | **`5 个点数`** |

- 旧模型 `Omni 1.1 Flash`、`Veo 3.1 - Fast`、`Veo 3.1 - Quality`、`Nano Banana Pro` 已于 2026-12-25 实盘下线，禁止再指定。
- **Surface 6 核验状态（2026-12-25 更新）**：视频卡片 `更多选项`（12 项）、`下载` 子菜单（`270p GIF` / `720p 原始尺寸` / **`1080p 已高清重塑` = `0` 点已实测** / `4K 已高清重塑 · 50 点` 未点击）、图片 `2K` 直接下载（`0` 点、`2720×1530`）与 `/` 斜杠命令已实盘核验。`4K` 实际导出与 `/project/<id>/edit/<clipId>` 编辑器仍为 **`NOT_EVALUATED`**；未经明确确认不得点击付费 `4K` 导出。

## Controlled Checkpoint Execution Loop

1. **前置核对**：确认已批准的 Shot/资产需求、对应参考包已通过用户 `preview_approval`（剧情类新生成），并确认当前任务授权与本次有限次数/点数上限。
2. **锁定手动模式与确认开关**：进入目标项目后，确认未误触发自由 Agent 聊天编排（或用 `/` 直接撰写提示词），并在 `智能体设置` 中保持 `生成前先确认 = 始终`。
3. **适配提示词**：阅读 [veo-prompt-guide.md](./references/veo-prompt-guide.md)。Flow **无独立运镜/音频控制面板**，须在保留原创作意图前提下，把景别、单一主运镜、环境音/拟音与短对白明确写入正文，并记录与原稿的技术适配差异。
4. **暂存与绑定素材**：按 `素材`（Ingredients，`+` 选择器 8 类：`全部`/`样式`/`图片`/`视频`/`语音`/`角色`/`虚拟形象`/`上传的内容`）或 `帧`（Frames：`开始`、`交换第一帧和最后一帧`、`结束`）上传并核对绑定。
5. **配置参数并读取实时读数**：选定模型、比例、分辨率、时长与输出数量（默认 `x1`，生图可按需 `x1–x4`），**实时读取**界面显示的点数消耗（`生成将消耗 <N> 个点数` / `Generating will use <N> credits`）。
6. **Checkpoint 确认**：默认向用户展示单次预检表（Shot/资产 ID、模式、模型、分辨率/时长、数量、实时点数、绑定素材与提示词摘要），取得明确确认（或本单元已被明确授权且在点数上限内）后再点击 `开始生成`（`Start generation`）。
7. **单次提交与 UNKNOWN 停机**：只提交一次并等待完成。若超时、断连、页面崩溃或结果不确定，一律按 **`UNKNOWN`** 处理——先只读检查 `所有媒体` 确认服务端是否已出片或扣点，**严禁盲目重试或改写重试**。
8. **落盘校验与回交 Canonical Owners**：
   - 将下载的原始文件 exact copy 落盘至工作区，实测 SHA-256、字节数、分辨率/`ffprobe`。
   - **图片/参考资产**：按 [Agent Image Authoring Workflow](../../../docs/canvas-production-harness.md#agent-image-authoring-workflow) 经 `generated_source` + `revise_authoring` 导入 Registry；登记不等于视觉验收。
   - **视频原片**：逐镜显式调用 project-local `video-analysis` MCP 执行 Per-Shot Post-Media Gate；仅全 `PASS` 才推进下一镜。最终排序、裁切、混音、字幕与导出仍归 `ResolvedTimeline` / HyperFrames；草稿预览可配合 `scripts/draft_preview_assemble.py`。

## Manual Read-Only UI Sync (`flow-sync` mode)

仅在用户明确要求校准（如 `/flow-sync`）或检测到 UI 漂移时执行：
- 严格 **0 积分、纯只读**：禁止点击 `开始生成`、删除、移至回收站或付费 `4K` 导出；不修改任何账户开关（如 `可见水印`）。
- 对照 [flow-surface-catalog.md](./references/flow-surface-catalog.md) 的 7 个界面核对新增、变更、退役与移除项，更新本 Skill 与参考文档并标明新校准日期及仍为 `NOT_EVALUATED` 的界面。
- 文档内不得写入邮箱、token、cookie 或其他隐私账户标识；实时点数余额仅作校准时点快照，不作为静态事实或预算上限。

## Authority Boundary

- `runtime_skill_calls = 0`；不写 Production `Manifest`/`Registry`/`P6`/收据，不签署 `Final Acceptance`。
- 不替代 `open-video`、`drama-authoring`、`ecommerce-ad-workflow`、`ResolvedTimeline`、`HyperFrames`、`video-analysis` MCP Gate 或人类 1.0x 听看验收。
- 不自动选择 active Provider；与 `seedance-authoring`、`vidu-authoring`、`h3-video` 互斥，仅在明确选定 Google Flow 后读取。
- 实盘 UI 校准与静态提示词适配**不证明**真实成片质量、中文对白口型或生产资格（均保持 `NOT_EVALUATED` 直至有真实媒体证据）。
