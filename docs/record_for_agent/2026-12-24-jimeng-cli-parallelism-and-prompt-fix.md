---
record_kind: architecture_implementation
topic_id: jimeng-capability-remediation
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Jimeng CLI Probe, Parallelism Rule, And Prompt Fix Record

Date: 2026-12-24

## Purpose

记录 2026-12-24 用户批准的三项即梦（Jimeng）改进工作及其验证与边界：安装并只读查询官方 `dreamina-canvas` CLI、放宽确认独立镜头的逐镜等待规则、封堵即梦自动拼接提示词静默回退并支持承接镜头作者成稿。前两项及部分提示词初稿由 Claude 会话 `163aa479-4a20-4f37-92aa-b72237ddec7d` 执行（提示词子代理因 HTTP 529 中断），本会话完成收尾、加固、验证、独立审查与推送。

## Session Work And Decisions

1. **官方 CLI 安装与只读能力查询（未接入仓库代码）**
   - 本机已安装并登录 `dreamina-canvas` 1.6.1（`default` profile），仅执行只读查询（原始输出暂存于 `/tmp/jm-audit.pBl6/cli/`，不入库）。
   - 账号与可用模型（2026-12-24 脱敏摘要）：VIP Ultra 档位，查询时可用积分 `213,209`；视频含 `seedance_2.6`（4–30 秒，最多 50 项参考：30 图 / 10 视频 / 10 音频，Prompt 上限 15000）、`seedance_2.6_flash`（最多 20 项参考：10 图 / 5 视频 / 5 音频）、`seedance_2.5_draft`（样片模式），以及 Kling 4.5、Vidu Q4、Wan 3.0；音频含 Seed Audio 1.5、SeedMusic 1.0、MiniMax Speech 2.6/2.8、Seed TTS 3.0；图像含 Seedream 4.5–5.5。
   - 本次未接入 `src/ai_video/production/`，未调用任何生成或编辑命令，未消耗积分。

2. **即梦提示词静默回退封堵与承接镜头成稿支持（已推送 `3ca39dd7`）**
   - 提交：`3ca39dd71f696d4a7b85caa88e0f97e7c65ca64e`（`765508e4..3ca39dd7`，15 个文件，已推送 `origin/main`）。
   - 旧行为：缺少 `native_text_mapping` 时，`compile_jimeng_native_prompt` 无提示退回共享自动格式（英文字段标签拼接正文）；且 `compile_authored_text` 拒绝带 `TYPED_HASH` 因果端点的承接镜头。
   - 新行为：
     - 新请求在 `compile_new_request` 与新 `GenerationDecisionExecutionBinding` 封存处强制要求 `generation_recipe.expressions.native_text_mapping` 绑定作者最终正文（缺失或直接粘贴自动拼接正文返回 `PROMPT_EXPRESSION_UNSUPPORTED` / `VIDEO_REQUEST_INVALID`）；`bound is None` 且 `compiled_request.provider_name == "jimeng"` 时 fail closed。
     - `preview` 与 `submit` 在任何上传前拒绝自动拼接正文（不可重试 `VIDEO_REQUEST_INVALID`，零上传），判定复用 `_remote_video_native_prompt.py` 与生成器同源的 `_FIXED_LABELS`（14 项，命中过半才判定），不误伤正常中文成稿或零星英文标签。
     - 承接镜头支持作者成稿，前提是现有 owner 签发的每条 `target_open` 与本镜 `close_causal_facts` 事实在最终正文中原文出现；缺项按维度路径拒绝，不自动补写。
     - `video_compiler.py` 与 `states_causal_facts` 以精确 `JIMENG_AUTHORED_GRAMMARS` / `JIMENG_GRAMMARS` 白名单和 `provider_name == "jimeng"` 阻断伪造语法绕过；`video_compiler.py` 有效行数保持 906（较 `HEAD` 净减 1）。
     - 已封存历史自动格式请求仍可逐字节 reopen/replay；已提交任务的恢复、轮询、取回与结算不调用 `preview`，不受影响。
   - 范围边界：仅修改即梦；`vidu`、`grok`、`minimax_h3`、`minimax_hailuo`、`metaso_h3` 与 Ark `seedance` 保持原样。
   - 文档与规则同步：`docs/canvas-production-harness.md`、`docs/jimeng-provider.md`、`.agent/harness/policy.yaml`（注册 `tests/test_jimeng_fresh_admission.py`，`fallback_paths=[]`、`unfocused_paths=[]`）。

3. **逐镜等待规则放宽（已推送 `765508e4`）**
   - 提交：`765508e468235cec43025d1c7170afb49966694b`（`4fab5317..765508e4`，11 个文件，已推送 `origin/main`）。
   - 经确认互不承接的镜头可并行等待生成，有承接的镜头仍按顺序推进，每条成片仍逐条经 `video-analysis` 裁决。
   - `CanvasProductionService` 单项目仍逐镜推进；lane 自带的非加锁累计账本（如 IRIS `operator.py`）要求提交命令逐条执行，上一条返回并入账后再发下一条，仅生成等待时间可重叠。

## Verification And Evidence

- **Prompt Fix (`3ca39dd7`)**
  - 定向 pytest 4 组全绿，共 542 passed：`test_jimeng_authored_prompt.py` 等 7 文件（164 passed + 修正夹具 `reference_resolver` 后重跑 `test_jimeng_fresh_admission.py` 9 passed = 173）、`test_production_jimeng.py`（226）、因果与 Seedance 4 文件（80）、执行/回放/画布/配音 6 文件（63）。
  - `ruff check`（改动与新增文件）通过；`python -m scripts.docs_contract_gate check` 通过；`git diff --check` 干净。
  - 独立只读审查（`research` 子代理）：`APPROVE`（零阻断，5/5 项 PASS）；已吸收 1 项存量加固（`JIMENG_GRAMMARS` 纳入 3 个旧版 `jimeng-*-v1`）与 1 项可选收紧（`provider_name == "jimeng"` fail-closed）。
  - Commit-range Harness（`765508e4..3ca39dd7`）：
    - `focused`：`.agent/harness/runs/jimeng-authored-prompt-20261224-focused/receipt.json`（`status=passed`，`workspace_stable=true`，`fallback_paths=[]`，`ignored_paths=[]`）。
    - `related`：`.agent/harness/runs/jimeng-authored-prompt-20261224-related/receipt.json`（`status=passed`，`workspace_stable=true`，`closure_eligible=true`，`fallback_paths=[]`，`ignored_paths=[]`，`full_regression_passed=false`；`verify-receipt` 退出码 0）。
- **Parallelism Rule (`765508e4`)**
  - `focused`：`.agent/harness/runs/independent-shot-parallelism-20261224-focused/receipt.json`（`status=passed`）。
  - `related`：`.agent/harness/runs/independent-shot-parallelism-20261224-related/receipt.json`（`status=passed`，`closure_eligible=true`，`full_regression_passed=false`；`verify-receipt` 退出码 0）。
- **Git 隔离**
  - 所有提交均采用 `--only` 限定路径，暂存区原有的 34,111 个无关文件与未暂存 `.codex/config.toml` 保持原样。

## Boundaries And Not Evaluated

- 以下均为 `NOT_EVALUATED`：`seedance_2.6` 实片生成质量、`video-edit` 未改区域保持能力、国内积分单价、仓库 `full` 级别完整回归（本轮仅跑至 `related`）、以及《界蚀》S14/S15 实拍（仍待用户认可 S13 修订版及 S14 衔接参考图）。
- 本次记录与此前审计均未刷新独立 RAG 索引；所有验证均为离线测试或只读 CLI 查询，零真实 Provider 生成、零积分消耗。

## Learning Evaluation

`no_candidate`。本次包含只读能力查询、治理规则修订与离线代码/测试实现，尚无新的真实媒体实验或受控多臂对照，不满足 `distill-ai-video-learning` 的候选准入阈值。

## Remaining Work

- 等待用户审看《界蚀》S13 修订版与 S14 衔接参考图，获批后再决定实拍。
- 是否将 `dreamina-canvas` / `seedance_2.6` 接入 `src/ai_video/production/` 仍待用户决定。
- 其他 Provider（`vidu`、`grok`、`minimax_h3`、`minimax_hailuo`、`metaso_h3`、Ark `seedance`）的自动拼接回退尚未处理。

## Agent Guardrails

- 不要用 `--staged` 跑 Harness（暂存区含 34,111 个无关文件）；一律使用 commit-range 模式。
- 不要在记录、提交或报告中写入 CLI `displayName`、`userId`、`requestId`、凭据或原始账号响应。
- 勿将 `related` Harness 通过等同于 `full` 完整回归或真实媒体验收。
