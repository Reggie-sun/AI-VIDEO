---
record_kind: media_experiment
topic_id: city-clean-two-doorway-shoe-chain
learning_eligibility: eligible
evidence_index_version: "1"
---

# City-Clean-Two Doorway Shoe-Chain Repair And Deterministic r3 Handoff Record

Date: 2026-12-28

## Supersession Notice — 2026-12-28 (User NO-GO + Codex Audit)

- **`r3` 已被用户正式否决（`HUMAN_REVIEW = FAIL`）**：`runs/city-clean-two-routeA-assembled-r3/city-clean-two-routeA-assembled-r3.mp4`（SHA-256 `abc388acbdb34c9561de933aa1ca758c09b26e6e3f2d811e9b8ae850845262cd`）在 **Cut 1** 存在 **180° 空间朝向跳切**（`shot1a-v1 f0..f35` 父亲背对红门朝右看鞋架 → `shot1a-v3 f69..f107` 父亲正对红门蹲在门内；用户截图证据 `media_1798492131068_ea695cda.jpg` vs `media_1798492144741_e5275712.jpg`）。`r3` 现已冻结为 `diagnostic_only_user_rejected`，不再推进 `USER_ACCEPTED`。
- **独立 OpenAI Codex 只读审查结论（`1228-131904-codex-0d53`）**：报告 `.omc/xh/runs/1228-131904-codex-0d53/result.md` 指出 4 处真实 runtime 接线缺口（跨镜 `SubjectPose.forward` 朝向比较缺失、`DeterministicSegment` 无空间兼容校验、`agent_harness_assembly.verify_assembly` 未绑定确定性空间计划、`run_assembled_gmi_gate.py` 未在 GMI 前强制执行 Gate 4 `verify_assembly` 与源 SHA 校验），并抓出 `runs/city-clean-two-routeA-assembled-r3/receipts/state-transition-evidence.json` 中 `source_shas.shot1a_v3` 存在 **63 字符拼写漂移**（`59319d95` 缺 `9`）。
- **替换后的执行路线**：本文下方关于“`r3` 已解决空间并等待 Gate 5”的旧结论已被本通知取代（历史测量与回执按原样保留供审计）。先完成上述 4 处 canonical runtime 接线修复与回归验证，再构建同轴、无空玄关突变的新离线候选 `runs/city-clean-two-routeA-spatial-v4/`。

## New-Session Handoff Summary

按 `docs/ai-video/production-operating-contract.md` 的上下文恢复契约，新会话开工可直接从此摘要接手：

- **当前目标（已更新 — 2026-12-28）**：`r3` 已被用户否决（`HUMAN_REVIEW = FAIL`），当前目标为修复 canonical runtime 的跨镜空间/朝向门禁与 Gate 4 `verify_assembly` 接线，然后建立同轴、无空玄关突变的新离线候选 `runs/city-clean-two-routeA-spatial-v4/`。
- **下一条真实媒体动作（已更新 — 2026-12-28）**：先完成 runtime 修复、回归验证、独立 Codex 复审和 `spatial-v4` 离线 `director_preflight`；在 `spatial-v4` Gate 1 预览获批前，不提交任何新付费生成、不升档分辨率、不修改已有源片或旧目录。
- **历史 `r3` 产物（已冻结 `diagnostic_only_user_rejected`，仅作审计参考）**：`runs/city-clean-two-routeA-assembled-r3/city-clean-two-routeA-assembled-r3.mp4`（便捷副本：`/home/reggie/.gemini/antigravity/brain/02bc4fae-42fa-4396-926d-6ff5d732a8fe/city-clean-two-routeA-assembled-r3.mp4`）；SHA-256 `abc388acbdb34c9561de933aa1ca758c09b26e6e3f2d811e9b8ae850845262cd`；`2,729,444` bytes；`8.750s` / `210` frames / `854x480` / CFR `24/1` / AAC `48000 Hz` stereo。
- **必须保留的已满足属性**：
  1. 三维玄关几何与规范图 `02.png` 及 `shot1b` 100% 对齐：斜向暗红门槛 `\`、左侧湿冷室外水泥地、左铰链内开暗红木门、右侧开阔无遮挡干燥花斑水磨石地面、两只黄灯芯绒白雏菊拖鞋严格水平朝右 `→`（鞋跟朝左、白雏菊鞋头朝右）。
  2. 全片 4 鞋严格守恒（2 只小白鞋留在门外行李箱旁，2 只黄雏菊拖鞋穿在脚上留在门内干燥地面），无白袜踩湿地、无黄拖鞋出湿地。
  3. 两处切点音画连续（`r3` 底噪均衡至 `-33.0 dBFS` 并加 `200ms` J-cut 交叉淡化，Cut 1 50ms 最大步跳 `3.44 dB`，Cut 2 `3.16 dB`，峰值 `-6.38 dBFS`），无白雏菊突变、无尾部双手半空定格、无脚跟晃动。
  4. `shot1a`、`shot1a-v2`、`shot1a-v3`、`shot1b`、`assembled`、`assembled-r2`、`unit01`、`unit01-r2` 全部作为不可变历史保留。
- **当前 blockers（已更新 — 2026-12-28）**：`r3` 在 Cut 1 存在 180° 空间朝向跳切（`human_1x_av_review = FAIL` / User NO-GO），且 `r3` 缺少 `verify-assembly` 回执、`receipts/state-transition-evidence.json` 含 63 字符 `shot1a_v3` SHA 漂移；以下原 `ready_for_user_review` 描述均为历史 pre-NO-GO 状态。
- **最近一次用户方向（已更新 — 2026-12-28）**：观看 `r3` 后指出 **`"空间关系还是有问题，为什么开始的时候还是背对着门，然后一放就变成正对门了"`** 并要求 **`"让codex审查别问我"`**；此前路线 A（`"A"`）、中间审批（`"你自己批准就好"`）与 `r2` 否决（`"明显空间位置不对"`）保留作历史背景。
- **下一步明确禁止做什么**：
  - 禁止伪造或代签 `HumanReviewGo` / `USER_ACCEPTED` / `ACTIVATED`。
  - 禁止跨 SHA 迁移任何 GMI、state、motion、audio 或 human receipt。
  - 禁止复用旧画布、旧节点或旧 `one-use.json` permit；禁止对 `UNKNOWN` 提交盲目重试。
  - 禁止在当前空玄关开场锚点 + `seedance_2.6_flash` `m2v` 路径上对 Shot 1A 发起第 3 次同类生成重试（已触及同类状态链两次独立失败硬门禁）。
  - 禁止读取/回显 `.env`，禁止写入或记录原始 `userId`、`creditConfirmationToken`、cookie 或签名 URL。
  - 禁止触碰仓库内原有的无关 staged（`34,111` 个）与 unstaged/untracked 改动（见下节）。

新会话开工最小必读清单（含全局 Spec/Plan，二者本身保持未改动，因本案例为 `LOCAL_ONLY`）：
1. `AGENTS.md`
2. `docs/ai-video/production-operating-contract.md`
3. `docs/ai-video/optimization-spec.md`
4. `docs/ai-video/optimization-plan.md`
5. 本文（`docs/record_for_agent/2026-12-28-city-clean-two-doorway-repair-handoff.md`）
6. `runs/city-clean-two-routeA-assembled-r3/project_state.json`
7. `runs/city-clean-two-routeA-assembled-r3/city-clean-two-routeA-assembled-r3.mp4`
8. `runs/city-clean-two-routeA-assembled-r3/review-frames/cut-boundaries.png`

### Spec §11 / Plan §10 Unified Stage State

- `stage_id`: `D_ASSEMBLE`（`r3` 已被用户否决，历史 `GMI_REVIEWED -> user_review` 结论已失效）
- `current_gate`: `GATE_5_USER_NO_GO`（历史记录：原为 `GATE_5_HUMAN_1X_AV_REVIEW`）
- `current_unit`: `city-clean-two-routeA-assembled-r3`（`diagnostic_only_user_rejected`）
- `current_artifact_sha`: `abc388acbdb34c9561de933aa1ca758c09b26e6e3f2d811e9b8ae850845262cd`
- `required_receipts`: `resolved-timeline.json`、`render-report.json`、`receipts/cfr24-normalization.json`、`receipts/video-analysis.json`、`receipts/motion-evidence.json`、`receipts/audio-av-sync.json`、`receipts/state-transition.json`、`receipts/state-transition-evidence.json`（含 `shot1a_v3` 63 字符拼写漂移）、`receipts/gmi-blind-review-bound.json`、`receipts/auto-gate-decision.json`（缺少 `verify-assembly` 回执）
- `next_action`: 完成 runtime 跨镜空间/朝向与 Gate 4 接线修复后，构建同轴 `runs/city-clean-two-routeA-spatial-v4/` 离线预检
- `next_route`: `runtime_spatial_gate_fix_then_spatial_v4`
- `stop_reason`: `user_no_go_cut1_180deg_facing_flip`（不代签 `HumanReviewGo` / `USER_ACCEPTED` / `ACTIVATED`）
- **全局 Spec/Plan 适用声明**：`docs/ai-video/optimization-spec.md` 与 `docs/ai-video/optimization-plan.md` 为跨项目 active 全局基线，本单案例修复按 Spec §5.2 / §6.2 / §8 标为 `LOCAL_ONLY`，**不得**因本案例改写全局 Spec/Plan/Skill/Provider profile。

## Purpose

完整归档本会话在 `city-clean-two` 门口鞋链修复任务上的全部真实媒体产出、失败原因、空间错位根因、确定性 `r3` 回退剪辑方案、客观测量回执、隔离盲审结果及技术避坑点，供新会话零重复侦察直接接续 Gate 5 人工验收及后续决策。

本文件是 durable session record / handoff，不是新的付费生成授权，也不代表 `HumanReviewGo`、`USER_ACCEPTED`、`ACTIVATED` 或 `Final Acceptance`。

## Current Runtime Truth

- **来源失败基线**：`artifacts/ai-video-quality/city/city-clean-two-24fps-preview.mp4`（SHA-256 `39e2d5eae5a25c8fc84c853f510e3980594c027074ea565b6441c5fece5d44fe`），既有 Gemini 盲审回执 `/tmp/city-clean-two-gmi-agy07-bound.json` 判 `FAIL`。
- **历史待验收成片（`r3`）`[历史记录：已被 2026-12-28 用户 NO-GO 取代]`**：
  - 路径：`runs/city-clean-two-routeA-assembled-r3/city-clean-two-routeA-assembled-r3.mp4`
  - SHA-256：`abc388acbdb34c9561de933aa1ca758c09b26e6e3f2d811e9b8ae850845262cd`（`2,729,444` bytes）
  - 规格：`8.750s`，`210` frames，`854x480`（`480p` 试片档，未升档 `1080p`），CFR `24/1`，AAC `48000 Hz` stereo
  - 时间线指纹：`9605d2b7748c51cc46cc702338bd39a22f8772182b523fdeb16f4f23d953b125`
  - 历史 `auto-gate-decision.json`：`ready_for_user_review`（`[历史记录]` 当时未强制接入 `verify-assembly`）
  - **`human_1x_av_review`**：**`FAIL`（User NO-GO，Cut 1 180° 空间朝向跳切）**
- **锁定工具与 Provider 基线**：
  - 视频生成：`dreamina-canvas 1.6.1` CLI，`account_sha256: 72af2f312b64012199e6eb0453d72b268e08bc104629637afcc59d36f50e3bbe`，模型 `seedance_2.6_flash`（`multimodal` / `m2v`，`480p`，`16:9`，`native_audio=true`）
  - 参考生图：Antigravity 内建 `image-generator`（`0` 即梦积分）
  - 确定性合成：canonical 网络隔离 `HyperFrames 0.7.103`（经 `ResolvedTimeline` → `HyperFramesAdapter`）
  - 逐镜技术分析：`PYTHONPATH=/home/reggie/vscode_folder/AI-VIDEO/src /home/reggie/.local/share/ai-video/video-analysis-mcp/bin/python -m ai_video_mcp.analysis_client <mp4>`
  - 隔离盲审：`runs/city-clean-two-unit01-rack-to-floor/run_isolated_gmi.py`（强制要求校验 `artifact_sha256`、`context_provided: false`）
  - 最近核实即梦账号余额：`175,327.0` 积分
- **规范空间锚点**：
  - `/home/reggie/文档/ChatGPT/AI-VIDEO/风格验证总览/city-clean-two/production/scene1/02.png`（全场景标准门框布局，与 `shot1b` 100% 一致）
  - `/home/reggie/文档/ChatGPT/AI-VIDEO/风格验证总览/city-clean-two/production/scene1/03.png`（SHA-256 `8212053f5199f015e80fbfc6fb25a61057233c479bfb49ca13250be670f80e41`，父亲外貌、深蓝罗纹毛衣与白雏菊拖鞋细节；**禁止**从该图把木鞋架带入门框特写）
  - `runs/city-clean-two-routeA-shot1b/refs/s1b_01_open_before_swap.png`（SHA-256 `06cb40ec95e87e3dbec382e45ed6bede53456faed50bd053dae9dbba00d782e9`，Shot 1A v2/v3 空间对齐靶标）
- **Git 工作区状态（记录前）**：分支 `main` 指向 `5f763e4398daa54a2f431bbc3bc5b6020d5bde2a`；工作区存在预先存在的无关改动（`staged=34111`，`unstaged=4`，`untracked=2`）。本会话所有产物均位于 gitignored 的 `runs/` 下，未改动任何跟踪代码文件。

## Session Work And Decisions

### All Runs Inventory (`runs/city-clean-two-*`)

| run_dir | role / mode | artifact_sha256 | size_bytes | submit_id / timeline_fp | quote / credit_delta | GMI | auto_gate | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `city-clean-two-unit01-rack-to-floor` | wide 6s `m2v` | `996341669f7a7cd2aea47a6d38cff5bff6c928e86d3d60cb31834522180c1578` | 4,141,742 | `7d0435ee-0dde-42cb-afbb-a85f2fe93351` | `12` / `12.0` | `FAIL` | `not_evaluated` | historical (`diagnostic_only`) |
| `city-clean-two-unit01-rack-to-floor-r2` | wide 6s `m2v` | `e546224f933575a542b5729e0d2423ad8d07105871a154351316eb216fb3cdd6` | 4,182,836 | `59b128df-a03e-4ee6-872a-5ea9a862aa46` | `12` / `610.0`* | `FAIL` | `repair_required` | historical (2-fail abandoned) |
| `city-clean-two-routeA-shot1a` | Shot 1A v1 5s `m2v` | `78b5564bc2b99521efaa3d6228d4ed9e5bcfe68266a51021450b1fc9920d2fda` | 5,077,129 | `ffd00394-dd79-4079-be3c-07745c8ea9c6` | `10` / `10.0` | `PASS` | `ready_for_user_review` | active partial source (`r3` clip 1: `f0..f35`) |
| `city-clean-two-routeA-shot1b` | Shot 1B 8s `m2v` | `356e024f7d5b16c7a68755a8fcb00ef4b80087e24e38631eb7a1119c2d3a0617` | 4,876,591 | `d838d66f-8454-460b-87d5-95c601468deb` | `16` / `16.0` | `PASS` | `repair_required`** | active source (`r3` clip 3: `f24..f158`) |
| `city-clean-two-routeA-assembled` | HyperFrames `r1` 13.000s (312f) | `02e2fb62d2516d5a17ee5ae71990bcd2a2f74b3d1a0282a78cd8b39a9ac6314a` | 4,241,140 | `c9daa8039d1cd75e4949b4b476724da7829debd93e075b3a24335a0b719c2944` | `0` / `0.0` | `PASS` | `ready_for_user_review` | superseded by `r2` |
| `city-clean-two-routeA-assembled-r2` | HyperFrames `r2` 10.625s (255f) | `dd1323a57cfe53811063363a4502cbaf797e1bf215ccb98f863710a36302ac15` | 3,570,120 | `467115a9352173dd728473137c2a99cae65e15cef07b3519c6cc4a1e79a652a4` | `0` / `0.0` | `PASS` | `ready_for_user_review` | rejected by user (`"明显空间位置不对"`) |
| `city-clean-two-routeA-shot1a-v2` | Shot 1A v2 5s `m2v` | `dff626a2b4692b7169994bf06900e2583f3575936b3d5089c45e604d9e9f12a8` | 4,111,741 | `1c2c7866-b26f-4f5c-ad88-7bebf7b46510` | `10` / `10.0` | `FAIL` | `repair_required` | historical (fail #1: daisy pop-in + mid-air freeze) |
| `city-clean-two-routeA-shot1a-v3` | Shot 1A v3 5s `m2v` | `2aa623050adf8ad65f9212e8959319d953e65ccf109b619b17c9f3f9ebc47fff` | 4,304,735 | `d9a70211-c954-43a8-b4ba-2dd4f01443be` | `10` / `10.0` | `FAIL` | `deterministic_fallback_required` | active partial source (`r3` clip 2: `f69..f107`) |
| `city-clean-two-routeA-assembled-r3` | HyperFrames `r3` 8.750s (210f) | `abc388acbdb34c9561de933aa1ca758c09b26e6e3f2d811e9b8ae850845262cd` | 2,729,444 | `9605d2b7748c51cc46cc702338bd39a22f8772182b523fdeb16f4f23d953b125` | `0` / `0.0` | `PASS` | `ready_for_user_review` (historical) | **rejected by user (`diagnostic_only_user_rejected`)** |

- `*`：`unit01-r2` 实时报价为 `12` 积分；账户余额差 `610.0` 系共享账号并发扣费所致，非本单实际报价。Route A 全链路实际报价与实扣合计为 `10 + 16 + 10 + 10 + 0 = 46.0` 积分。
- `**`：`shot1b` 因固定低机位锁镜，单镜 `MotionEvidence` 为 `0.725 / 0.203`（`Advisory FAIL`），而整片合成 `r1` / `r2` / `r3` 的 `MotionEvidence` 均通过。

### Key Pivots And Decisions

1. **宽镜 2 连败止损 → 路线 A 两镜拆分**：宽镜版 `unit01` / `unit01-r2` 分别出现左半冻结/雏菊变形与内侧拖鞋悬空，用户选定路线 A 改为中近景分切。
2. **直看成片驱动 `r1 → r2`**：亲自 4 FPS 带声观看 `r1` 抓出 `5.0s` 接缝 +9 dB 跳响、Shot 1B 开头 `1.5s` 静帧、末尾 `12.0s` 脚跟轻晃；`r2`（`0` 积分）全部修复。
3. **用户否定 `r2`（`"明显空间位置不对"`）**：`shot1a-v1` 地板段把拖鞋摆成近乎平行门槛、木鞋架逼近鞋头挡住室内通道，与符合 `02.png` 的 `shot1b` 三维空间冲突。
4. **空间锁定关键帧与独立盲审（4 轮，`0` 即梦积分）**：
   - `shot1a-v2` 关键帧前三轮盲审先后拦截了右下角消失木鞋架（`receipts/spatial-continuity-review-v1.json`）、叠改左手手背/小指异常（`v2`/`v3`），最终改由锁定落定帧 `s1a_v2_03_close_placed.jpg` 生成纯净空玄关开场锚点 `s1a_v2_01_empty_doorway.jpg`，第 4 轮盲审 5/5 `PASS`（门缝、门槛、鞋跟偏移对齐误差 `<1%`）。
   - `shot1a-v3` 进一步移除落定帧中的父亲生成 `s1a_v3_03_close_settled_alone.jpg`，盲审 5/5 `PASS`。
5. **两次同类生成失败触发确定性回退**：
   - `shot1a-v2`（`10.0` 积分）空间 100% 锁定，但 GMI 盲审与 `daisy-zoom-strip.png` 均证实 `3.6–3.9s` 白雏菊在抬手瞬间淡入突变、且 `4.1–5.1s` 双手半空定格。
   - `shot1a-v3`（`10.0` 积分）彻底消除尾部定格（父亲 `3.1–4.1s` 顺滑起身退出右侧画外），但仍出现 `0.8–2.9s` 素黄鞋面入画、松手瞬间白雏菊浮现及 `1.9–2.7s` 约 0.7–0.8s 触地停顿。
   - 控制面 `scripts/run_assembled_gmi_gate.py` 合法裁决 **`deterministic_fallback_required` / `deterministic_pipeline`**，立即停止继续生成重试。
6. **零积分确定性三镜省略剪辑 `r3`（`8.750s` / `210` frames）**：
   - Clip 1：`shot1a-v1` `f0..f35`（`1.500s`）— 父亲在鞋架前双手拎起清晰白雏菊黄拖鞋往下放，在错误地板/挡路鞋架出现前动势切出；
   - Clip 2：`shot1a-v3` `f69..f107`（`duration=39` frames = `1.625s`，源 `2.875s..4.500s`）— 直接切入 100% 空间锁定的门内松手与退场段，白雏菊首帧即清晰，无突变、无停顿、留 `0.375s` 静置节拍；
   - Clip 3：`shot1b` `f24..f158`（`duration=135` frames = `5.625s`，源 `1.000s..6.625s`）— 亚 1% 空间误差无缝衔接女儿脱白鞋、白袜干湿分离跨门槛穿黄拖鞋并稳步收束。
   - 三段雨底声压均衡至 `-33.0 dBFS` 目标（`+2.57 dB / +0.33 dB / -2.98 dB`），两处接缝均加 `200ms` J-cut 交叉淡化，实现 `0.0ms` A/V 偏移。

### Technical Pitfalls Resolved (Reuse In Future Sessions)

- **HyperFrames `0.7.103` 整毫秒帧数约束**：`211 / 24 = 8.791667s` 浮点舍入导致音频流少 32 个采样点触发校验失败；在 24fps 下让 `total_frames` 为 `3` 的倍数（如 `210 / 24 = 8.750s = 420,000` samples）即可精确对齐。
- **VFR → CFR 预归一化**：即梦 Seedance 2.6 Flash 原片为 VFR（`r_frame_rate=60/1`、`avg≈24.1fps`），HyperFrames 必须喂入 CFR 24fps 纯视频衍生物（`-c:v libx264 -crf 14 -preset medium -r 24 -g 24 -keyint_min 24 -vsync cfr -pix_fmt yuv420p -movflags +faststart -an`）+ 从原始 MP4 抽取的 `48 kHz` 16-bit stereo PCM WAV。
- **`ResolvedTimeline.audio_spans` 排序**：必须按 `track_id` 字典序规范排列（采用 `audio-01-*` / `audio-02-*` / `audio-03-*` 命名兼顾时间序与字典序）。
- **即梦图片上传超时规避**：避免将 `image-generator` JPEG 转成膨大 PNG；直接上传 `<1 MB` 原生 `.jpg`，显式传 `--resource-id <uuid>` 且 `timeout=180`。
- **路径与工具坑**：HyperFrames 拒绝符号链接路径，必须使用 `/opt/google/chrome/google-chrome` 与 `/usr/bin/ip`，且 `attempt/` 需 `chmod 0700`；`video-analysis` MCP 需设 `PYTHONPATH=/home/reggie/vscode_folder/AI-VIDEO/src` 并使用 `/home/reggie/.local/share/ai-video/video-analysis-mcp/bin/python -m ai_video_mcp.analysis_client`。
- **直接看片强制要求**：呈交用户前必须直接对成片 MP4 调用 `read_file(..., VideoOptions={"ContentLayers": ["frames", "audio"], "FPS": 4, "MediaResolution": "medium"})`，禁止只看接触条下结论。

## Verification And Evidence

- **`r3` 交付校验回执（全部位于 `runs/city-clean-two-routeA-assembled-r3/`）**：
  - `resolved-timeline.json`：已封存（`fp=9605d2b7748c51cc46cc702338bd39a22f8772182b523fdeb16f4f23d953b125`，`210` frames，`420,000` samples）
  - `render-report.json`：HyperFrames `0.7.103` `lint` / `check` 均 `exit_code=0`、`error_count=0`、`warning_count=0`，`validate_timeline_and_report` 通过
  - `receipts/cfr24-normalization.json`：记录 3 段源 MP4、CFR24 衍生物与 48kHz WAV 哈希及增益计算参数
  - `receipts/video-analysis.json`：`isError=false`，`8.772s`
  - `receipts/motion-evidence.json`：`PASS`（`mean_frame_delta=1.666`，`active_frame_ratio=0.431`）
  - `receipts/audio-av-sync.json`：全片均方根 `-33.17 dBFS`、峰值 `-6.38 dBFS`；Cut 1（`1.500s`）50ms 最大步跳 `3.44 dB`，Cut 2（`3.125s`）`3.16 dB`
  - `receipts/state-transition.json` 与 `receipts/state-transition-evidence.json`：严格 6 字段 schema，`4/4 PASS`，`technical_media_pass: true`
  - `receipts/gmi-blind-review-bound.json`：全片隔离盲审 **`PASS`**（`blocking_findings: []`，`context_provided: false`，`artifact_sha256` 绑定 `abc388ac...`）
  - `receipts/auto-gate-decision.json`：`[历史记录：pre-NO-GO，当时未强制接入 verify-assembly]` `decision: "ready_for_user_review"`，`blockers: []`，`next_route: "user_review"`
  - `project_state.json`（当前真值）：`current_gate: "GATE_5_USER_NO_GO"`，`verdicts.human_1x_av_review: "FAIL"`（Cut 1 180° 空间朝向跳切），并记录 `receipts/state-transition-evidence.json` 中 `source_shas.shot1a_v3` 的 63 字符拼写漂移（缺 `9`）及缺失 `verify-assembly` 回执
  - 人工核对图：`review-frames/cut-boundaries.png`、`review-frames/assembled-r3-contact-strip.png`
- **证明层边界**：以上全部为技术、分析器、确定性渲染及隔离 AI 盲审（GMI）证据，**不构成** `human_1x_av_review`、`HumanReviewGo`、`USER_ACCEPTED` 或 `ACTIVATED`。

## Assessment

- **成片评估**`[历史记录：已被 2026-12-28 用户 NO-GO 取代]`：原评估认为 `r3` 以零额外积分解决了 `r2` 三维空间错位并可进入 Gate 5；用户观看后证实 Cut 1 存在 180° 空间朝向跳切（背对门 → 正对门），原结论已作废，仅保留历史测量与回执。
- **自动学习评估（`distill-ai-video-learning`）**：**`no_candidate`**。原因：`shot1a-v2` 与 `shot1a-v3` 属于同一镜头同一开场锚点链的两次迭代，且在 `v2 → v3` 间同时改变了收束锚点（双手悬停 → 无人静置）、抓握提示与结尾退出描述（非单变量控制），尚不满足跨镜头 `TWO_INDEPENDENT_ATTEMPTS` 或严格 `CONTROLLED_MULTI_ARM` 准入阈值，故不新建占位 Learning Claim。待未来在另一独立镜头或严格单变量对照中复现后再评估提炼。

### Spec §7.6 Round-End Process Decision

- `decision`: `STOP`（终止 `r3` 推进及空玄关 `seedance_2.6_flash` `m2v` 同类生成重试；历史记录曾标 `CONTINUE -> user_review`，已被用户 NO-GO 取代）→ `CONTINUE`（先修 canonical runtime 空间/朝向与 Gate 4 接线，再建同轴 `spatial-v4`）
- `reason`: `[历史记录]` 原以两次同类生成 `FAIL` 触发 `r3`；现因用户 NO-GO（Cut 1 180° 朝向跳切）与 Codex 审查（`1228-131904-codex-0d53`）确认 runtime 接线缺口，转入流程修复后再生成新候选。
- `evidence`: `runs/city-clean-two-routeA-shot1a-v3/receipts/auto-gate-decision.json`、`runs/city-clean-two-routeA-assembled-r3/receipts/gmi-blind-review-bound.json`、`runs/city-clean-two-routeA-assembled-r3/project_state.json`、`.omc/xh/runs/1228-131904-codex-0d53/result.md`。
- `next_action`: 完成 runtime 接线修复、验证与 Codex 复审，然后运行 `runs/city-clean-two-routeA-spatial-v4/` 离线 `director_preflight`。
- `removed_steps`: 停止第 3 次空玄关 `seedance_2.6_flash` `m2v` 生成重试；`MotionEvidence` 单镜量化保持 `Advisory`（不单独阻断固定锁镜 `shot1b`）。
- **四道硬问题回答**：
  1. 本轮产生了新 MP4 或新 required receipt 吗？是（新 `shot1a-v2`、`shot1a-v3`、`assembled-r3` MP4 及全套绑定回执）。
  2. 哪个 Gate 的 `next_route` 发生了变化？`[历史记录已被 NO-GO 取代]` `shot1a-v3` 变为 `deterministic_pipeline`；`assembled-r3` 曾标 `user_review`，现因用户 NO-GO 改为 `runtime_spatial_gate_fix_then_spatial_v4`。
  3. 哪些步骤被合并、降级、停止或删除？停止同类 Shot 1A 第 3 次生成重试；单镜 `MotionEvidence` 降级保留 `Advisory`。
  4. 下一条真实媒体动作是什么？`[历史记录已被 NO-GO 取代]` 原为等待用户对 `r3` 判定 `GO` 或做 `r4` 微调；现改为先完成 canonical runtime 空间/朝向与 Gate 4 修复，再运行 `runs/city-clean-two-routeA-spatial-v4/` 离线 `director_preflight`。

## Remaining Risks Or Next Work

- **当前执行路线（post-NO-GO）**：
  1. 完成 canonical runtime 跨镜朝向/位置、确定性段空间兼容与 Gate 4 `verify_assembly` 接线修复并提交推送。
  2. 构建同轴、无空玄关突变的 `runs/city-clean-two-routeA-spatial-v4/` 离线 `director_preflight` 与确定性计划正负例校验。
  3. 通过 Gate 1 预览审批后，再发起单次有界 Shot 2 生成与 Gate 3 → Gate 4 → GMI → Gate 5 流程。
- **`[已作废的历史分支]`（原 `r3` 路线，仅留档）**：
  1. ~~用户 Gate 5 判定 `GO` 升档 `1080p`~~（已被用户 NO-GO 否决）。
  2. ~~复用 `r3` 三段源片做 0 积分 `r4` 微调~~（Cut 1 本身存在 180° 空间朝向跳切，禁止继续在 `r3` 上微调）。
  3. ~~保留原空玄关 `seedance_2.6_flash` `m2v` 路径~~（连续两次同类失败，已永久停止）。
- **已知非阻断细项与风险**：
  - `shot1b` 低帮白袜边在抽出白运动鞋时视觉上略显高出踝骨（固有源片特征）。
  - `r3` 为 `480p` 试片规格，未升档。
  - `r3` 由三段 `m2v` 省略剪辑合成，`0.0–1.50s`（鞋架）到 `1.50s`（门内松手）依赖观众对动作省略的常规理解；虽然 GMI 盲审判定自然流畅，仍以真人 1× 观感为准。
  - 独立 RAG 检索索引未在本会话刷新（如需检索本记录，须另行授权索引流程）。
  - 仓库存在 `34,111` 个既有无关 staged 文件与 4 个 unstaged 文件，提交本记录时已严格使用 path-limited commit 保持其状态完全不变。

## Agent Guardrails

- 未获用户明确 `GO` 前，不写入 `USER_ACCEPTED` / `ACTIVATED` / `P6`。
- 禁止用旧 `r1` / `r2` / `shot1a-v1` / `v2` / `v3` 回执替 `r3` 背书。
- 禁止在未获用户新方向时重新泛化侦察、重构控制面或扩充 Agent 队列。
- 记录期间未发生任何新 Provider 调用、付费生成或无关文件修改。

## Evidence Index

| evidence_id | independence_key | experiment_id | attempt_id | arm_id | artifact_sha256 | proof_layer | verdict | failure_class | relation_kind | related_evidence_id | source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cc2-u01-r1-gmi | submit:7d0435ee-0dde-42cb-afbb-a85f2fe93351 | city-clean-two-wide-rack-to-floor | unit01-r1 | wide-locked-m2v | 996341669f7a7cd2aea47a6d38cff5bff6c928e86d3d60cb31834522180c1578 | GMI_BLIND_REVIEW | FAIL | QUALITY_FAILURE | NEW_ATTEMPT | NONE | runs/city-clean-two-unit01-rack-to-floor/receipts/gmi-blind-review-bound.json |
| cc2-u01-r2-gmi | submit:59b128df-a03e-4ee6-872a-5ea9a862aa46 | city-clean-two-wide-rack-to-floor | unit01-r2 | wide-locked-m2v-r2 | e546224f933575a542b5729e0d2423ad8d07105871a154351316eb216fb3cdd6 | GMI_BLIND_REVIEW | FAIL | QUALITY_FAILURE | NEW_ATTEMPT | NONE | runs/city-clean-two-unit01-rack-to-floor-r2/receipts/gmi-blind-review-bound.json |
| cc2-s1a-v1-gmi | submit:ffd00394-dd79-4079-be3c-07745c8ea9c6 | city-clean-two-routeA-shot1a | shot1a-v1 | closeup-rack-to-floor | 78b5564bc2b99521efaa3d6228d4ed9e5bcfe68266a51021450b1fc9920d2fda | GMI_BLIND_REVIEW | PASS | NONE | NEW_ATTEMPT | NONE | runs/city-clean-two-routeA-shot1a/receipts/gmi-blind-review-bound.json |
| cc2-s1b-gmi | submit:d838d66f-8454-460b-87d5-95c601468deb | city-clean-two-routeA-shot1b | shot1b-v1 | locked-low-angle-swap | 356e024f7d5b16c7a68755a8fcb00ef4b80087e24e38631eb7a1119c2d3a0617 | GMI_BLIND_REVIEW | PASS | NONE | NEW_ATTEMPT | NONE | runs/city-clean-two-routeA-shot1b/receipts/gmi-blind-review-bound.json |
| cc2-r1-gmi | timeline:c9daa8039d1cd75e4949b4b476724da7829debd93e075b3a24335a0b719c2944 | city-clean-two-routeA-assembly | assembled-r1 | hyperframes-2shot-r1 | 02e2fb62d2516d5a17ee5ae71990bcd2a2f74b3d1a0282a78cd8b39a9ac6314a | GMI_BLIND_REVIEW | PASS | NONE | NEW_ATTEMPT | NONE | runs/city-clean-two-routeA-assembled/receipts/gmi-blind-review-bound.json |
| cc2-r2-gmi | timeline:467115a9352173dd728473137c2a99cae65e15cef07b3519c6cc4a1e79a652a4 | city-clean-two-routeA-assembly | assembled-r2 | hyperframes-2shot-r2 | dd1323a57cfe53811063363a4502cbaf797e1bf215ccb98f863710a36302ac15 | GMI_BLIND_REVIEW | PASS | NONE | NEW_ATTEMPT | NONE | runs/city-clean-two-routeA-assembled-r2/receipts/gmi-blind-review-bound.json |
| cc2-r2-human | timeline:467115a9352173dd728473137c2a99cae65e15cef07b3519c6cc4a1e79a652a4 | city-clean-two-routeA-assembly | assembled-r2 | hyperframes-2shot-r2 | dd1323a57cfe53811063363a4502cbaf797e1bf215ccb98f863710a36302ac15 | HUMAN_REVIEW | FAIL | SPATIAL_MISMATCH | SAME_EVIDENCE_NEW_PROOF_LAYER | cc2-r2-gmi | runs/city-clean-two-routeA-shot1a-v2/shot1a-v2-approval-envelope.json |
| cc2-s1a-v2-gmi | submit:1c2c7866-b26f-4f5c-ad88-7bebf7b46510 | city-clean-two-routeA-shot1a-spatial | shot1a-v2 | empty-open-hover-close | dff626a2b4692b7169994bf06900e2583f3575936b3d5089c45e604d9e9f12a8 | GMI_BLIND_REVIEW | FAIL | DAISY_POP_IN_AND_FREEZE | NEW_ATTEMPT | NONE | runs/city-clean-two-routeA-shot1a-v2/receipts/gmi-blind-review-bound.json |
| cc2-s1a-v3-gmi | submit:d9a70211-c954-43a8-b4ba-2dd4f01443be | city-clean-two-routeA-shot1a-spatial | shot1a-v3 | empty-open-alone-close | 2aa623050adf8ad65f9212e8959319d953e65ccf109b619b17c9f3f9ebc47fff | GMI_BLIND_REVIEW | FAIL | DAISY_POP_IN_AND_PAUSE | NEW_ATTEMPT | NONE | runs/city-clean-two-routeA-shot1a-v3/receipts/gmi-blind-review-bound.json |
| cc2-r3-gmi | timeline:9605d2b7748c51cc46cc702338bd39a22f8772182b523fdeb16f4f23d953b125 | city-clean-two-routeA-assembly | assembled-r3 | hyperframes-3shot-elliptical | abc388acbdb34c9561de933aa1ca758c09b26e6e3f2d811e9b8ae850845262cd | GMI_BLIND_REVIEW | PASS | NONE | NEW_ATTEMPT | NONE | runs/city-clean-two-routeA-assembled-r3/receipts/gmi-blind-review-bound.json |
| cc2-r3-state | timeline:9605d2b7748c51cc46cc702338bd39a22f8772182b523fdeb16f4f23d953b125 | city-clean-two-routeA-assembly | assembled-r3 | hyperframes-3shot-elliptical | abc388acbdb34c9561de933aa1ca758c09b26e6e3f2d811e9b8ae850845262cd | TECHNICAL_STATE | PASS | NONE | SAME_EVIDENCE_NEW_PROOF_LAYER | cc2-r3-gmi | runs/city-clean-two-routeA-assembled-r3/receipts/state-transition.json |
| cc2-r3-human | timeline:9605d2b7748c51cc46cc702338bd39a22f8772182b523fdeb16f4f23d953b125 | city-clean-two-routeA-assembly | assembled-r3 | hyperframes-3shot-elliptical | abc388acbdb34c9561de933aa1ca758c09b26e6e3f2d811e9b8ae850845262cd | HUMAN_REVIEW | NOT_EVALUATED | NONE | SAME_EVIDENCE_NEW_PROOF_LAYER | cc2-r3-gmi | runs/city-clean-two-routeA-assembled-r3/project_state.json |
| cc2-r3-human-nogo | timeline:9605d2b7748c51cc46cc702338bd39a22f8772182b523fdeb16f4f23d953b125 | city-clean-two-routeA-assembly | assembled-r3 | hyperframes-3shot-elliptical | abc388acbdb34c9561de933aa1ca758c09b26e6e3f2d811e9b8ae850845262cd | HUMAN_REVIEW | FAIL | SPATIAL_FACING_FLIP | CONCLUSION_SUPERSEDED | cc2-r3-human | runs/city-clean-two-routeA-assembled-r3/project_state.json |
