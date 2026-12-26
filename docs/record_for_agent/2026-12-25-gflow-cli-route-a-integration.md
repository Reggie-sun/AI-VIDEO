---
record_kind: architecture_implementation
topic_id: gflow-cli-route-a-integration-20261225
learning_eligibility: ineligible
evidence_index_version: "1"
---

# gflow-cli Route A Integration Record

Date: 2026-12-25

## Purpose

在 `78a96906` 完成 Google Flow 0 积分只读巡检与工作流集成后，内置 `Chromium 152` 浏览器子代理在 `Nano Banana 3` 生图 13% 时触发风控拦截（`我们发现了一些异常活动`，0 扣点）。同账号、同出口代理下，切换至真实系统 Google Chrome 149（Route B，`chrome-devtools` MCP + 真实键盘 `type_text`）首次即出片并下载 `1080p` 重塑视频。随后按用户确认推进 **Route A**：安装并加固 [`ffroliva/gflow-cli`](https://github.com/ffroliva/gflow-cli)（`v0.123.0`）接入三端 MCP，同时把实盘核验的 Surface 6 数据与执行分层回填到仓库规范。

## Current Runtime Truth

- 主仓 `AI-VIDEO`（`main`）代码与规范提交：`0d0e14255fef7e843c538e7caea3bbb8847a1d28`（安装加固，基线 `8bacc19d084ed6072cfa039618b1dadf1e497001`）、`8d4fac640d23de9e826eb7a2341422382145a7f2`（`GFLOW_CLI_AGENT_CENTRIC_COMPOSER=1` 与 0 积分 CLI 端到端实测回填，基线 `53c6bcb5f8d38d804c6a31fef057950caba36953`）与 `8349d0b500cb93d9f311296ea5e1a5210daa9e97`（0 积分 stdio MCP 端到端验证回填，基线 `691bb9140fab20a5adede76274a06eabd6239c97`）。
- 零修改范围：`src/ai_video/**`、`AGENTS.md`、仓库根 `.env`、Secret Service、既有媒体目录、原 `34,110` 个暂存文件与 `7` 个未追踪 `.codex/agents/*.toml` 文件均保持原样。
- **本机用户级安装与加固配置（仓库外）**：
  - 二进制：`/home/reggie/.local/bin/gflow`（`gflow-cli==0.123.0`，经 `uv tool install gflow-cli` 安装，telemetry 已执行 `gflow telemetry off` 关闭）。
  - 独立目录与配置文件：`/home/reggie/.local/share/gflow-cli`（`0700`）与 `.env`（`0600`），通过 `GFLOW_CLI_ENV_FILE` 隔离仓库根 `.env`，未把 `GFLOW_CLI_HOME` 写入 `$GFLOW_CLI_HOME/.env`。
  - `.env` 锁定项：`GFLOW_CLI_BROWSER_VISIBILITY=headed`、`GFLOW_CLI_TRANSPORT=ui_automation`、`GFLOW_CLI_BROWSER_PROXY=http://127.0.0.1:17987`、`GFLOW_CLI_MAX_CREDITS=30`、`GFLOW_CLI_WIRE_READS=0`、`GFLOW_CLI_TELEMETRY=0`、`GFLOW_CLI_AGENT_CENTRIC_COMPOSER=1`、`GFLOW_CLI_MCP_INPUT_DIRS=/home/reggie/vscode_folder/AI-VIDEO`、`GFLOW_CLI_OUTPUT_DIR=/home/reggie/vscode_folder/AI-VIDEO/runs/gflow-outputs`。
  - `CHROME_BINARY=/usr/bin/google-chrome` 按 `gflow` 要求仅通过进程环境传入（不写入 `.env`），已由 `gflow doctor --json` 确认识别。
  - Antigravity 全局配置 `~/.gemini/config/mcp_config.json` 已先备份至 `/home/reggie/.local/share/gflow-cli/mcp_config.json.bak-20261225`（`0600`）后再追加 `gflow`。
- **Route B 实盘基线事实（真实 Google Chrome 149，gitignored 演示产物）**：
  - 图片：`/home/reggie/vscode_folder/AI-VIDEO/runs/google-flow-demo-20261225/nano-banana-3-cafe.jpg`（`Nano Banana 3` `2K` 直接下载，JPEG `2720×1530`，`2,772,046` bytes，SHA-256 `9185480fe0cd37f7debce97a1feef990c76aee79a1bb494a3873be8e1e277443`，`0` 点）。
  - 视频：`/home/reggie/vscode_folder/AI-VIDEO/runs/google-flow-demo-20261225/omni-1.2-flash-cafe-8s-1080p.mp4`（`Omni 1.2 Flash` `720p` `8s` 首帧图生视频，`24` 点 + `1080p 已高清重塑` 下载 `0` 点，H.264 High `1920×1080` `24 fps` `8.000s` + AAC-LC `48 kHz` stereo，`8,278,658` bytes，SHA-256 `8bac54b8bbd02ffd41954ed49d0c099fb3dc5a2cfcc68c0855d11dd80bda3c8c`）。
  - 点数快照：`25,050 -> 25,026`（实扣 `24` 点）。未记录任何邮箱、Cookie 或 Token。

- **Route A 0 积分 CLI 端到端实测事实（`gflow-cli==0.123.0`，`direct_command` `#2109`，gitignored 演示产物）**：
  - `gflow doctor --json` 鉴权后：`overall_status: ok`，`auth.files_present: pass`。
  - 图片：`/home/reggie/vscode_folder/AI-VIDEO/runs/gflow-outputs/route-a-smoke-20261225/nano3-smoke-2k.jpg`（`gflow image t2i --model nano3 --aspect 16:9 --resolution 2k -n 1 --browser-visibility headed --transport ui_automation`；`route: "ui"`、`visibility: "headed"`、`retried: false`；`media_name`: `97ebb758-4c26-4988-879f-671f6c1eeeac`；JPEG `2720×1530`，`751K`，`yuvj420p`，SHA-256 `93b681c73a4cde81c090b045be878aca97599fcfdc3efdae21efc2033c441919`；高分人工视觉检查：茶壶/竹柄/双手/茶汤/雨窗自然清晰，无文字或畸变）。
  - 视频：`/home/reggie/vscode_folder/AI-VIDEO/runs/gflow-outputs/route-a-smoke-20261225/veo-lite-lp-i2v.mp4`（`gflow video i2v --initial-frame 97ebb758-4c26-4988-879f-671f6c1eeeac --model veo-lite-lp --aspect 16:9 --count 1 --max-credits 0 --browser-visibility headed`；`route: "ui"`、`visibility: "headed"`、`retried: false`、`quoted_credits: 0`；`media_id`: `1617aadf-dea1-4f88-98a5-73f16221bb2b`；H.264 High `1280×720` `24 fps` `8.000s`（`192 frames`）`2.69 Mbps` `yuv420p` + AAC-LC `48 kHz` stereo `140 kbps`，`2.8M` / `2,860,273` bytes，SHA-256 `cb18e9e25140c6e7025802a2599b4b242a24f51e3fe48b81ea2a877bd595b992`；音画检查：首帧锁定准确，茶水流与金色热气自然，末尾平稳收壶，窗外雨水与车流动态自然，倒茶水声与远雨声干净，无背景乐/无对白；细微偏差：机位基本固定，推镜不明显）。
  - 点数核验：`gflow_get_credits` 实测前后均为 `25,026`（本次 Route A 实测实扣 **`0` 点**）。未记录任何邮箱、profile 名、Cookie 或 Token。
- **Route A 0 积分 stdio MCP 端到端实测事实（`gflow mcp run`，41 工具，直读 `~/.gemini/config/mcp_config.json` 17 项环境变量）**：
  - 未触碰/未杀 Antigravity 宿主旧 MCP 进程（`PID 1927208`，启动于 `15:55:30`）；另起独立 `mcp.client.stdio` 客户端实测：`initialize` → `list_tools`（`41` 个工具，`gflow_generate_image`、`gflow_generate_video`、`gflow_get_credits`、`gflow_reconcile_task` 均就绪）→ `gflow_get_credits`（`25,026`）→ `gflow_generate_image` → `gflow_generate_video` → `gflow_get_credits`（`25,026`，`DELTA=0`）。
  - 图片：`/home/reggie/vscode_folder/AI-VIDEO/runs/gflow-outputs/route-a-mcp-smoke-20261225/mcp-nano3-2k.jpg`（`nano3` `16:9` `2k` `count=1` `browser_visibility="headed"`；`status: "completed"`、`route: "ui"`、`visibility: "headed"`、`retried: false`、`flow_media_id`: `660f7fbf-3fb7-4e03-9871-d4d66cfbef7e`；JPEG `2720×1530`，`655K`，`yuvj420p`，SHA-256 `ae37c29823e778239627c358c2dd6a4d9c328307ad492195b73bf09b50e1bccf`；视觉检查：哑光黑浓缩咖啡杯、油脂、热气、核桃木台面与雨窗自然清晰，无文字或畸变）。
  - 视频：`/home/reggie/vscode_folder/AI-VIDEO/runs/gflow-outputs/route-a-mcp-smoke-20261225/mcp-veo-lite-lp-i2v.mp4`（`mode="i2v"` `model="veo-lite-lp"` `initial_frame="660f7fbf-3fb7-4e03-9871-d4d66cfbef7e"` `aspect="16:9"` `count=1` `max_credits=0` `browser_visibility="headed"`；`status: "completed"`、`route: "ui"`、`visibility: "headed"`、`retried: false`、`flow_media_id`: `34e8e48f-6afe-4932-9adb-7996a5217a8b`；H.264 High `1280×720` `24 fps` `8.000s`（`192 frames`）`1.50 Mbps` `yuv420p` + AAC-LC `48 kHz` stereo `140 kbps`，`1.6M` / `1,671,408` bytes，SHA-256 `d7c82db1140b5819a4af053f5a9735a93e44bd666f754fa1e4141b6b242a2d9f`；音画检查：首帧全程锁定稳定，杯口细微热气缓慢上升，窗面雨珠自然，安静雨声/咖啡馆环境声干净，无背景乐/无对白）。
  - 用户已完成 `gflow auth accept-upload-terms`（记录视频上传一次性同意标记 `flow-video-upload-consent-dismissed`）。
- **Route A 鉴权实测期间发现并验证的 3 项 Flow/CLI 行为**：
  1. 账号采用 Flow `2026-12-15` agent-centric `direct_command`（`/` 斜杠菜单，`#2109`），`gflow` 默认 `GFLOW_CLI_AGENT_CENTRIC_COMPOSER=0` 预检拒单（`exit 11`，0 扣点）；设 `=1` 后走 `/` 命令芯片，且 `--max-credits` 仍经实时 UI 读取报价硬拦截。
  2. 新 Chrome profile 首次进入项目弹出一次性 `320×180` 引导模态框遮挡聚焦，引发 `exit 23`（`UiSelectorDriftError`，0 扣点）；关闭/按 `Escape` 后只读探针与后续生成均正常。
  3. 该账号 `veo-lite-lp` 面板不渲染 `--duration` 控件（传 `--duration 4` 会 `exit 11`，0 扣点；省略后使用 Flow 默认 `8.000s`）；本地文件首次上传会触发一次性权利同意弹窗（`exit 46`，`UploadConsentRequiredError`，0 扣点，`gflow` 不代点），须账号所有者运行 `gflow auth accept-upload-terms` 或在 Flow 网页手动上传同意一次（项目内已有媒体 UUID 无需上传即可绑定）。

## Session Work And Decisions

1. **三端 MCP 对齐接入（含付费工具隔离）**：
   - `.codex/config.toml` 新增 `[mcp_servers.gflow]`（`enabled = true`，`startup_timeout_sec = 30.0`，`tool_timeout_sec = 600.0`）及 16 项显式环境变量。
   - `.mcp.json` 新增完全等价的 `"gflow"` 条目（省略 `cwd`）。
   - `~/.gemini/config/mcp_config.json` 追加等价的 `"gflow"` 条目（`timeoutSeconds: 600`）。
   - `tests/test_claude_code_adapter.py` 将 `"mcp__gflow"` 加入 `PAID_GENERATION_TOOL_PREFIXES`，禁止只读子代理接触。
2. **执行分层与 Surface 6 实盘回填**：
   - `.agents/skills/google-flow-authoring/SKILL.md`（YAML frontmatter 保持不变）：固化 Primary Route A（`gflow-cli` / `gflow` MCP、`exit 45`/`10`/`4` 与 `gflow reconcile <id>`）、Fallback Route B（真实 Chrome 149 + `type_text`，禁 `.fill()`，留意 `生成动画` 默认 `x2 = 48 点`）与 Read-Only 内置 `Chromium 152` 校准分层。
   - `.agents/skills/google-flow-authoring/references/flow-surface-catalog.md`：补全浏览器兼容对照表与 Surface 6 已核验内容（`/` 斜杠命令、12 项视频卡片 `更多选项`、4 档 `下载` 子菜单含 `1080p 已高清重塑 = 0 点` 实测、图片 `2K` 直接下载、`生成动画` 默认 `x2` 警示）。
   - `docs/google-flow-workflow.md`：同步分层定位、Route B 实测规格、加固配置与一次性登录命令。
3. **关键配置陷阱修正**：
   - 核对 `gflow docs CONFIGURATION` 后确认 `CHROME_BINARY` 仅从进程环境读取、不写入 `.env`；若写入 `.env` 会偏离官方说明。已将其移出 `.env` 并在 `gflow doctor --json` 与 `gflow config list` 验证 `0 unknown`。

## Verification And Evidence

- **`gflow` 本机检查（未登录态，0 扣点）**：
  - `gflow config list`：`10 keys set, 0 unknown`，`GFLOW_CLI_TELEMETRY=off`。
  - `gflow doctor --json`（exit `33`，仅因 `auth.files_present: warn - no auth profiles found`）：`env.deprecated_vars: pass`、`env.browsers_missing: pass`、`env.browser_binary: info - browser binary /usr/bin/google-chrome`、`env.browser_proxy: info - browser proxy http://127.0.0.1:17987`、`env.gemini_api: pass`、`env.unknown_keys: pass`、`env.saved_logs: pass`、`models.catalog_drift: info - skipped: direct reads are off (GFLOW_CLI_WIRE_READS=0)`。
- **提交前直跑离线检查**：
  - `agent_rules_gate`：`{"ok": true, "proof": "development_governance_only", "errors": []}`
  - `docs_contract_gate check`：通过
  - `agent_harness policy-audit`：通过（`candidate_count: 1352`，0 diagnostic/unmapped/unverified）
  - 定向 `pytest`（6 个测试文件）：`127 passed in 4.08s`
- **提交范围 Harness `related` 验证（`8bacc19d..0d0e1425`）**：
  - Receipt（相对路径）：`.agent/harness/runs/gflow-cli-route-a-20261225-related/receipt.json`
  - 结果：`passed: true`, `fresh: true`, `closure_eligible: true`, `complete_completion_proof: true`, `verification_level: "related"`
  - 通过项：`scope_diff_check`、`docs_contract_check`、`agent_rules_check`、`policy_audit_check`（`candidate_count: 1352`）、`product_runtime_skill_boundary_tests`（2 passed）、`harness_tests`（341 passed, 2 warnings）、`agent_rule_invariants`（44 passed）、`skill_routing_tests`（45 passed）。
- **提交范围 Harness `related` 验证（`53c6bcb5..8d4fac64`，实测回填）**：
  - Receipt（相对路径）：`.agent/harness/runs/gflow-cli-route-a-live-smoke-20261225-related/receipt.json`
  - 结果：`passed: true`, `fresh: true`, `closure_eligible: true`, `complete_completion_proof: true`, `verification_level: "related"`
  - 通过项：`scope_diff_check`、`docs_contract_check`、`agent_rules_check`、`policy_audit_check`（`candidate_count: 1352`）、`product_runtime_skill_boundary_tests`（2 passed）、`harness_tests`（341 passed, 2 warnings）、`agent_rule_invariants`（44 passed）、`skill_routing_tests`（45 passed）。
- **提交前直跑离线检查（`8d4fac64`）**：`agent_rules_gate`、`docs_contract_gate check`、`agent_harness policy-audit`（`1352` 候选）与 6 组定向 `pytest`（`127 passed in 3.36s`）全过。
- **提交范围 Harness `related` 验证（`691bb914..8349d0b5`，stdio MCP 实测回填）**：
  - Receipt（相对路径）：`.agent/harness/runs/gflow-cli-route-a-mcp-smoke-20261225-related/receipt.json`
  - 结果：`passed: true`, `fresh: true`, `closure_eligible: true`, `complete_completion_proof: true`, `verification_level: "related"`
  - 通过项：`scope_diff_check`、`docs_contract_check`、`agent_rules_check`、`policy_audit_check`（`candidate_count: 1352`）、`product_runtime_skill_boundary_tests`（2 passed）、`harness_tests`（341 passed, 2 warnings）、`agent_rule_invariants`（44 passed）、`skill_routing_tests`（45 passed）。
- **提交前直跑离线检查（`8349d0b5`）**：`agent_rules_gate`、`docs_contract_gate check`、`agent_harness policy-audit`（`1352` 候选）与 6 组定向 `pytest`（`127 passed in 3.37s`）全过。
- **Git 隔离核验**：`0d0e1425`、`8d4fac64` 与 `8349d0b5` 提交后 `git diff --cached --name-only | wc -l` 仍为 `34110`。

## Assessment

- **已验证**：`gflow-cli==0.123.0` 本机安装与加固、三端 MCP 对齐（含 `GFLOW_CLI_AGENT_CENTRIC_COMPOSER=1`，17 项环境变量）、`mcp__gflow` 子代理隔离、Surface 6 与执行分层文档更新、**0 积分 CLI 与 stdio MCP（41 工具）双通道端到端出片（均 `25,026 -> 25,026`，实扣 `0` 点）**、以及三次 `related` 级 Harness 收据全部通过。
- **自动学习评估**：`no_candidate`（本次为工具链集成与 0 积分冒烟验证，不含多次独立媒体实验蒸馏的规律）。
- **未评估项（`NOT_EVALUATED`）**：
  - **Antigravity 宿主旧内建 `gflow` MCP 进程重启后的直接调用**（配置本身已由独立 stdio JSON-RPC 客户端完整验证；Codex / Claude Code 新会话即刻生效）；
  - **本地图片上传同意后的文件上传**（视频上传同意 `gflow auth accept-upload-terms` 已记录；本地图片首次上传如再弹权利框可经 `gflow auth open` 手动确认）、**经 `gflow` 的付费 `omni-1.2-flash` 与 `gflow_reconcile_task` 恢复**；
  - Surface 6 中 `4K 已高清重塑 · 消耗 50 个点数` 与 `/project/<id>/edit/<clipId>` 剪辑编辑器/延展定价；
  - 中文对白口型同步与多镜头人物一致性（样片均为无台词单镜头）。

## Remaining Risks Or Next Work

- 下次重启 Antigravity 桌面端后，其内建 `gflow` MCP 会话即会自动加载 `GFLOW_CLI_AGENT_CENTRIC_COMPOSER=1`。
- 如需经 `gflow` 上传本地图片，首次弹窗时通过 `gflow auth open` 在打开的 Flow 项目中手动上传任意图片点一次同意即可。
- 如触发 `exit 10`（`WafRejectionError` / `PUBLIC_ERROR_UNUSUAL_ACTIVITY`），冷却可能长达数小时，严禁快速重试。
- 本次记录阶段未刷新独立 Agent Memory RAG 索引。
