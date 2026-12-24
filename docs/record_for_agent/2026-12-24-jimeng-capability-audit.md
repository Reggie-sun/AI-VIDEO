---
record_kind: research_note
topic_id: jimeng-capability-audit
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Jimeng Capability And Usage Audit Record

Date: 2026-12-24

> **Partial Supersession Notice (2026-12-24):** 本文中关于官方 CLI 未安装/账号未查询、即梦提示词静默回退仍开放，以及逐镜等待规则未放宽的描述，已于 2026-12-24 由 [`2026-12-24-jimeng-cli-parallelism-and-prompt-fix.md`](2026-12-24-jimeng-cli-parallelism-and-prompt-fix.md) 更新（`dreamina-canvas` 1.6.1 已安装并完成只读查询；独立镜头并行规则已推送 `765508e4`；即梦提示词静默回退已封堵并支持承接镜头成稿 `3ca39dd7`）。本文 258 次历史提交统计、未接入能力盘点与声音证据继续保留有效且可检索。

## Purpose

只读盘点即梦的实际使用方式、提示词形态和仓库未接能力。这是带日期的观察，不证明账号、模型或 runtime 的当前可用性，也不代表任何方案已被采纳。

## Usage Statistics

方法：扫描 `runs/`、`outputs/`、`.codex/tmp/` 下的 `artifacts/provider-dispatch/jimeng/*.json`，按 `resource_id` 去重，再用 `request_fingerprint` 关联 `state/video-generation/requests/*.json`。共 258 次唯一提交，2026-10-21 至 2026-12-08。

| 型号 | 多模态 | 首帧 | 首尾帧 |
| --- | --- | --- | --- |
| 2.0 VIP | 121 | 94 | 9 |
| 2.5 | 15 | 11 | 4 |
| 2.0 Mini | 4 | 0 | 0 |

- 只给一张首帧图 105 次；带视频参考 1 次。
- 带音频参考 79 次，其中 78 次属 IRIS 对口型；剧情和广告类只有 1 次（失帧 `trial-S02-v1`）。
- 时长：4–6 秒 166 次，7–15 秒 68 次，超过 15 秒 24 次。
- 能算出时间的 232 次里，217 次提交时没有其他任务在跑；提交到取回中位数 6.2 分钟；IRIS v4 相邻提交间隔中位数 11.1 分钟。
- 失帧 S05 实际发出 6 次，S03 实际发出 5 次，每次都是整条重新生成。

## Prompt Findings

- 非 IRIS 的 83 次提交里，61 次（2026-10-21 至 10-26，平均 3755 字）的正文是合同字段拼接（`Opening state:`、`Axis crossing policy:` 等英文标签夹中文）。10-27 之后改用正常中文。
- 当前代码仍保留该回退：`src/ai_video/production/jimeng_prompt.py:184-194`。没有 `native_text_mapping` 时自动调用 `_remote_video_native_prompt.py` 的 `compile_remote_video_prompt`，没有提示。
- 画质影响没有对照实验。只能记为相关，因果未证实。

## Capabilities Not Wired In The Repo

- 公开前端代码（`.codex/tmp/jimeng-interface-public-source/*.js`，2026-10-21 抓取）的生成模式枚举：`T2V=1`、`I2V=2`、`FirstLastFrame=3`、`MultiModal=4`、`Upscale=5`、`InsertFrame=6`、`GenerateFromDraft=7`、`DepthCapture=8`、`VideoExtend=9`、`SubtitleErase=10`、`Matting=11`。
- 同一来源另有 `video.edit`、`/mweb/v1/tts_generate`、`/mweb/v1/voice/submit_task`（`voice_clone`）、`/mweb/v1/dreamina_subject/generate_voice`、`/octo_api/v1/director_stage/motion_generation`；音频模式 `tts=1`、`music=2`。
- 仓库适配器只映射模式 1–4（`src/ai_video/production/jimeng_models.py:79` 起的 `JIMENG_INPUT_MODE_SPECS`）。
- `tests/fixtures/generated_video/jimeng-native-models-20261022.json` 的 `seedance_2.5` 已含 `extendSource`（4–30 秒）。
- 官方命令行工具 `dreamina-canvas` 1.5.2（2026-12-07，<https://jimeng.jianying.com/tutorials/canvas-cli>）使用会员积分：视频 `t2v` / `first_last_frame` / `m2v`，`node video-edit`、`node upscale video`、`node interpolate video`、`node depth-capture video`，音频 `tts`、`music`，`operation status`、`resource download`。
- 该教程没提延长和音色绑定。教程音频表列了 SeedAudio 1.5，但示例命令只写 `legacy_tts` 和 `seed_music_1.0`。
- Seedance 2.6：火山方舟官方文档已列。即梦上线时间 2026-12-18 来自媒体来源（腾讯新闻 <https://news.qq.com/rain/a/20261220A06D5E00>），不是官方公告。
- 审计时仓库 `src`、`scripts`、`docs`、`.agents` 里没有 2.6，也没有该官方工具；本机未安装。本记录写入后，`docs` 内的提及不代表接入。

## Audio Evidence

- 用户否掉过独立配音：`docs/record_for_agent/2026-10-30-shizhen-opening-elevenlabs-voices.md:68`。
- 用户认可过 Seedance 2.5 一次生成的 30 秒对白母带，"声音可以，剪辑保住"：`docs/record_for_agent/2026-11-04-shizhen-dispatch-master-reference-preview.md` 的 User Salvage Decision。
- 官方对参考音频只说明是音色参考，没有承诺逐字对口型。

## Boundaries And Not Evaluated

- 本次没有安装工具、没有登录、没有生成、没有花积分、没有改代码。
- 以下均为 `NOT_EVALUATED`：账号能否使用 2.6；命令行工具的实际模型清单；国内积分单价；编辑后未改区域是否保持。
- 用户尚未对后续方案作决定。上述能力清单不是接入计划，也不构成执行授权。

## Agent Guardrails

- 前端枚举和接口路径只证明公开代码里出现过，不证明账号可调用。
- 接入任一能力前先核对当时的官方资料和账号实际清单。
