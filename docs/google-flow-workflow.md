# Google Flow Workflow (20X Ultra Browser Execution)

Date: 2026-12-25

## Positioning & Status

Google Flow（`https://flow.google.com/`）以 **Agent-side 受控浏览器执行工作流**融入 `AI-VIDEO`，消耗用户的 **Google AI Ultra（20X）月度订阅额度**，配套项目 Skill [`google-flow-authoring`](../.agents/skills/google-flow-authoring/SKILL.md)。

- **分层执行通道（2026-12-25 实盘修订）**：
  - **Primary Route A（`gflow-cli` `v0.123.0` / `gflow` MCP）**：已完成鉴权及 **CLI 与 stdio MCP（41 工具）双通道 0 积分端到端实测通过**（真实 `/usr/bin/google-chrome` 可见窗口、`ui_automation`、`GFLOW_CLI_AGENT_CENTRIC_COMPOSER=1`，实扣 `0` 点：`25,026 -> 25,026`）。三端 MCP 配置（`.codex/config.toml`、`.mcp.json`、`~/.gemini/config/mcp_config.json`）已对齐（均在 `tests/test_claude_code_adapter.py` 中列为付费工具前缀 `mcp__gflow`，不暴露给只读子代理）；Antigravity 桌面端重启后其内建 MCP 进程即自动加载新配置。
  - **Fallback Route B（真实 Google Chrome 149 via `chrome-devtools` MCP + `type_text`）**：**已实盘验证通过**（1 图 + 1 视频 + `1080p` 重塑下载，实扣 `24` 点）。
  - **Read-Only Calibration（Antigravity 内置 `browser` subagent / `Chromium 152`）**：**仅限 0 积分只读 UI 校准**；实测该浏览器提交 `Nano Banana 3` 生图会在 13% 被拦截（`我们发现了一些异常活动`，0 扣点）。
- **非 Python `VideoProvider`**：当前**不**新增 `src/ai_video/production/` 下的 CDP/Playwright 适配器，`runtime_skill_calls = 0`，不导出浏览器 Cookie/Token，也不改造 `paid_provider.py` 的 `remote_subscription` 契约。
- **阶段定位**：先用受控 Route A/B 把 20X Ultra 额度稳定投入生图、0 积分动态草稿与正片候选；待积累更多真实 Pilot 成片证据后，再按 `Empirical Validation Priority` 评估是否推进 Phase 2。

## 2026-12-25 Live Zero-Credit Calibration Summary

基于已登录 `https://flow.google.com/`（`ULTRA` 档位）的纯只读、0 积分巡检（完整清单见 [flow-surface-catalog.md](../.agents/skills/google-flow-authoring/references/flow-surface-catalog.md)）：

- **图像模式（Ultra `x1` 全部 `0 个点数`）**：14 种宽高比、`x1–x4` 输出；可用 `Nano Banana 3`（默认，原生 `1K`/`2K`、真实透明背景、思考等级 `低/中/高`）、`Nano Banana 2.1`、`Nano Banana 2 Lite`。旧版 `Nano Banana Pro` 已下线。
- **视频模式（无独立运镜/音频控制面板，运镜与声音须写入正文）**：
  - `Veo 3.1 - Lite [Lower Priority]`：`4/6/8 秒`，**`0 个点数`**（`素材`/`帧` 读数一致）。
  - `Veo 3.1 - Lite`：`4/6/8 秒`，**`5 个点数`**。
  - `Omni 1.2 Flash`：`3–15 秒`（滑块步长 `1 秒`）；`360p` 为 `3s=3 / 8s=8 / 15s=20 点`，`720p` 为 `3s=9 / 8s=24 / 15s=60 点`。
  - 已下线：`Omni 1.1 Flash`、`Veo 3.1 - Fast`、`Veo 3.1 - Quality`。
- **素材与工具**：`+` 选择器含 8 类过滤（`全部`/`样式`/`图片`/`视频`/`语音`/`角色`/`虚拟形象`/`上传的内容`）；角色创建器默认 `Nano Banana 3`（6 预设）；工具市场新增 8 个 `“Nano Banana 3”工具`（`SVG Editor`、`Image Extract`、`Parallax Poster`、`Blueprint Editor`、`Image Brush`、`Collage`、`Sticker Maker`、`Form Fill`），`创建工具` 当前提示 0 点数。
- **2026-12-25 Route B 实盘出片与 Surface 6 回填（真实 Google Chrome 149）**：
  - **图片**：`Nano Banana 3` `2K` 直接下载为 JPEG `2720×1530`（`2.7M` / `2,772,046` bytes，SHA-256 `9185480fe0cd37f7debce97a1feef990c76aee79a1bb494a3873be8e1e277443`，**`0` 点**）。
  - **视频**：`Omni 1.2 Flash` `720p` `8s` 首帧图生视频（**`24` 点**，余额快照 `25,050 -> 25,026`），经 `更多选项 -> 下载 -> 1080p 已高清重塑` 下载（**`0` 点**）：H.264 High `1920×1080` `24 fps` `8.000s` + AAC-LC `48 kHz` stereo（`7.9M` / `8,278,658` bytes，SHA-256 `8bac54b8bbd02ffd41954ed49d0c099fb3dc5a2cfcc68c0855d11dd80bda3c8c`）。
  - **实盘踩坑**：`生成动画` 进入视频模式后默认输出数量为 **`x2`（`48` 点）**，提交前必须切回 `x1`；本机中文系统 Chrome 下载目录为 `/home/reggie/下载/`。
- **2026-12-25 Route A 0 积分 CLI 端到端实测（`gflow-cli` `v0.123.0`，`direct_command` `#2109`）**：
  - **图片**：`gflow image t2i --model nano3 --aspect 16:9 --resolution 2k -n 1 --browser-visibility headed --transport ui_automation` → `route: "ui"`、`visibility: "headed"`、`retried: false`；JPEG `2720×1530`（`751K`，SHA-256 `93b681c73a4cde81c090b045be878aca97599fcfdc3efdae21efc2033c441919`，`media_name`: `97ebb758-4c26-4988-879f-671f6c1eeeac`，**`0` 点**）。
  - **视频**：`gflow video i2v --initial-frame 97ebb758-4c26-4988-879f-671f6c1eeeac --model veo-lite-lp --aspect 16:9 --count 1 --max-credits 0 --browser-visibility headed` → `route: "ui"`、`visibility: "headed"`、`retried: false`、`quoted_credits: 0`；H.264 High `1280×720` `24 fps` `8.000s` + AAC-LC `48 kHz` stereo（`2.8M` / `2,860,273` bytes，SHA-256 `cb18e9e25140c6e7025802a2599b4b242a24f51e3fe48b81ea2a877bd595b992`，**`0` 点**）。
  - **余额核验**：`gflow_get_credits` 实测前后均为 `25,026`（实扣 **`0` 点**）。
  - **3 项实测注意点**：(a) 新 profile 首次进入项目弹出一次性 `320×180` 引导模态框会遮挡聚焦导致 `exit 23`（0 扣点，关闭/按 `Escape` 后恢复）；(b) 该账号 `veo-lite-lp` 面板不渲染 `--duration` 控件，传 `--duration 4` 会以 `exit 11` 预检拒单，省略后使用默认时长（实测 `8.000s`）；(c) 本地文件首次上传触发 Flow 一次性权利同意弹窗（`exit 46`，`gflow` 不代点），须账号所有者运行 `gflow auth accept-upload-terms` 或在 Flow 网页手动上传同意一次（项目内已有媒体 UUID 无需上传即可绑定）。
- **2026-12-25 Route A 0 积分 stdio MCP 端到端实测（`gflow mcp run`，41 工具，直读 `~/.gemini/config/mcp_config.json` 17 项环境变量）**：
  - **图片（`gflow_generate_image`）**：`nano3` `16:9` `2k` `count=1` `browser_visibility="headed"` → `status: "completed"`、`route: "ui"`、`visibility: "headed"`、`retried: false`、`flow_media_id`: `660f7fbf-3fb7-4e03-9871-d4d66cfbef7e`；JPEG `2720×1530`（`655K`，SHA-256 `ae37c29823e778239627c358c2dd6a4d9c328307ad492195b73bf09b50e1bccf`，**`0` 点**）。
  - **视频（`gflow_generate_video`）**：`mode="i2v"` `model="veo-lite-lp"` `initial_frame="660f7fbf-3fb7-4e03-9871-d4d66cfbef7e"` `aspect="16:9"` `count=1` `max_credits=0` `browser_visibility="headed"` → `status: "completed"`、`route: "ui"`、`visibility: "headed"`、`retried: false`、`flow_media_id`: `34e8e48f-6afe-4932-9adb-7996a5217a8b`；H.264 High `1280×720` `24 fps` `8.000s` + AAC-LC `48 kHz` stereo（`1.6M` / `1,671,408` bytes，SHA-256 `d7c82db1140b5819a4af053f5a9735a93e44bd666f754fa1e4141b6b242a2d9f`，**`0` 点**）。
  - **余额核验**：`gflow_get_credits` 实测前后均为 `25,026`（`DELTA=0`）。
- **当前 `NOT_EVALUATED` 边界**：
  - **Antigravity 宿主内建旧 `gflow` MCP 进程重启后的直接调用**（配置本身已通过独立 stdio JSON-RPC 客户端完整验证；Codex / Claude Code 新会话即刻生效）。
  - **本地图片上传同意后的文件上传**（视频上传同意 `gflow auth accept-upload-terms` 已记录；本地图片首次上传如再弹权利框可经 `gflow auth open` 手动确认）、**经 `gflow` 的付费 `omni-1.2-flash` 及 `gflow_reconcile_task` 恢复**。
  - **Surface 6 剩余子项**：`4K 已高清重塑 · 消耗 50 个点数` 未点击，`/project/<id>/edit/<clipId>` 剪辑编辑器与延展定价未核验。
  - **中文对白口型同步与多镜头连续性**：本次样片均无台词且仅单镜头，相关质量维度保持 `NOT_EVALUATED`。

## Hardened `gflow-cli` Configuration (Route A)

为防止 headless reCAPTCHA 风控、仓库 `.env` 泄漏与超额扣点，`gflow` 配置独立存放在仓库外 `/home/reggie/.local/share/gflow-cli/.env`（目录 `0700`、文件 `0600`）：

- 进程环境固定：`CHROME_BINARY=/usr/bin/google-chrome`（`gflow` 仅从进程环境读取此项，不放 `.env`）、`GFLOW_CLI_HOME=/home/reggie/.local/share/gflow-cli`、`GFLOW_CLI_ENV_FILE=/home/reggie/.local/share/gflow-cli/.env`、`HTTPS_PROXY` / `HTTP_PROXY=http://127.0.0.1:17987`、以及 GUI 显示变量 `DISPLAY` / `XAUTHORITY` / `XDG_RUNTIME_DIR`。
- `.env` 硬锁定：`GFLOW_CLI_BROWSER_VISIBILITY=headed`、`GFLOW_CLI_TRANSPORT=ui_automation`、`GFLOW_CLI_BROWSER_PROXY=http://127.0.0.1:17987`、`GFLOW_CLI_MAX_CREDITS=30`、`GFLOW_CLI_WIRE_READS=0`、`GFLOW_CLI_TELEMETRY=0`、`GFLOW_CLI_AGENT_CENTRIC_COMPOSER=1`、`GFLOW_CLI_MCP_INPUT_DIRS=/home/reggie/vscode_folder/AI-VIDEO`、`GFLOW_CLI_OUTPUT_DIR=/home/reggie/vscode_folder/AI-VIDEO/runs/gflow-outputs`。
- 不得把 `GFLOW_CLI_HOME` 写进 `$GFLOW_CLI_HOME/.env`（`gflow doctor` 会以 `env.unknown_keys` 报 exit 33）。
- 首次一次性登录命令（在用户可见桌面终端执行，完成后再通过 `gflow` MCP/CLI 调用）：

```bash
GFLOW_CLI_HOME=/home/reggie/.local/share/gflow-cli \
GFLOW_CLI_ENV_FILE=/home/reggie/.local/share/gflow-cli/.env \
CHROME_BINARY=/usr/bin/google-chrome \
HTTPS_PROXY=http://127.0.0.1:17987 \
HTTP_PROXY=http://127.0.0.1:17987 \
/home/reggie/.local/bin/gflow auth login --browser chrome
```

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
