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

- 主仓 `AI-VIDEO`（`main`）代码与规范提交：`0d0e14255fef7e843c538e7caea3bbb8847a1d28`（基线 `8bacc19d084ed6072cfa039618b1dadf1e497001`）。
- 零修改范围：`src/ai_video/**`、`AGENTS.md`、仓库根 `.env`、Secret Service、既有媒体目录、原 `34,110` 个暂存文件与 `7` 个未追踪 `.codex/agents/*.toml` 文件均保持原样。
- **本机用户级安装与加固配置（仓库外）**：
  - 二进制：`/home/reggie/.local/bin/gflow`（`gflow-cli==0.123.0`，经 `uv tool install gflow-cli` 安装，telemetry 已执行 `gflow telemetry off` 关闭）。
  - 独立目录与配置文件：`/home/reggie/.local/share/gflow-cli`（`0700`）与 `.env`（`0600`），通过 `GFLOW_CLI_ENV_FILE` 隔离仓库根 `.env`，未把 `GFLOW_CLI_HOME` 写入 `$GFLOW_CLI_HOME/.env`。
  - `.env` 锁定项：`GFLOW_CLI_BROWSER_VISIBILITY=headed`、`GFLOW_CLI_TRANSPORT=ui_automation`、`GFLOW_CLI_BROWSER_PROXY=http://127.0.0.1:17987`、`GFLOW_CLI_MAX_CREDITS=30`、`GFLOW_CLI_WIRE_READS=0`、`GFLOW_CLI_TELEMETRY=0`、`GFLOW_CLI_MCP_INPUT_DIRS=/home/reggie/vscode_folder/AI-VIDEO`、`GFLOW_CLI_OUTPUT_DIR=/home/reggie/vscode_folder/AI-VIDEO/runs/gflow-outputs`。
  - `CHROME_BINARY=/usr/bin/google-chrome` 按 `gflow` 要求仅通过进程环境传入（不写入 `.env`），已由 `gflow doctor --json` 确认识别。
  - Antigravity 全局配置 `~/.gemini/config/mcp_config.json` 已先备份至 `/home/reggie/.local/share/gflow-cli/mcp_config.json.bak-20261225`（`0600`）后再追加 `gflow`。
- **Route B 实盘基线事实（真实 Google Chrome 149，gitignored 演示产物）**：
  - 图片：`/home/reggie/vscode_folder/AI-VIDEO/runs/google-flow-demo-20261225/nano-banana-3-cafe.jpg`（`Nano Banana 3` `2K` 直接下载，JPEG `2720×1530`，`2,772,046` bytes，SHA-256 `9185480fe0cd37f7debce97a1feef990c76aee79a1bb494a3873be8e1e277443`，`0` 点）。
  - 视频：`/home/reggie/vscode_folder/AI-VIDEO/runs/google-flow-demo-20261225/omni-1.2-flash-cafe-8s-1080p.mp4`（`Omni 1.2 Flash` `720p` `8s` 首帧图生视频，`24` 点 + `1080p 已高清重塑` 下载 `0` 点，H.264 High `1920×1080` `24 fps` `8.000s` + AAC-LC `48 kHz` stereo，`8,278,658` bytes，SHA-256 `8bac54b8bbd02ffd41954ed49d0c099fb3dc5a2cfcc68c0855d11dd80bda3c8c`）。
  - 点数快照：`25,050 -> 25,026`（实扣 `24` 点）。未记录任何邮箱、Cookie 或 Token。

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
- **Git 隔离核验**：`0d0e1425` 提交后 `git diff --cached --name-only | wc -l` 仍为 `34110`。

## Assessment

- **已验证**：`gflow-cli==0.123.0` 本机安装与加固、三端 MCP 对齐、`mcp__gflow` 子代理隔离、Surface 6 与执行分层文档更新、以及 `related` 级 Harness 收据全部通过。
- **自动学习评估**：`no_candidate`（本次为工具链集成与配置加固，不含可蒸馏的新跨实验媒体规律）。
- **未评估项（`NOT_EVALUATED`）**：
  - **`gflow-cli` Route A 鉴权后实盘出片与 `reconcile` 恢复**：因尚未执行 `gflow auth login --browser chrome`，端到端 CLI/MCP 生成仍为 `NOT_EVALUATED`；
  - Surface 6 中 `4K 已高清重塑 · 消耗 50 个点数` 与 `/project/<id>/edit/<clipId>` 剪辑编辑器/延展定价；
  - 中文对白口型同步与多镜头人物一致性（Route B 样片为无台词单镜头）。

## Remaining Risks Or Next Work

- 用户需在可见桌面终端执行一次 `gflow auth login --browser chrome`（携带 `GFLOW_CLI_HOME`、`GFLOW_CLI_ENV_FILE`、`CHROME_BINARY`、`HTTPS_PROXY`、`HTTP_PROXY`），完成后再以 0 点数 `Nano Banana 3` / `Veo 3.1 - Lite [Lower Priority]` 首测 Route A 端到端链路。
- 如触发 `exit 10`（`WafRejectionError` / `PUBLIC_ERROR_UNUSUAL_ACTIVITY`），冷却可能长达数小时，严禁快速重试。
- 本次记录未执行实时/付费生成，也未刷新独立 Agent Memory RAG 索引。
