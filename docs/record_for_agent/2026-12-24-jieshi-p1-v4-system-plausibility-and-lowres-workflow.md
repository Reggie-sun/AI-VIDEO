# 《界蚀》P1 v4 系统合理性改进与低分两阶段原型实测记录（2026-12-24）

- 状态：已完成（共享脚本 + 规则固化 + `seedance_2.6_flash` 480p 实测验证；未激活预览，非 Production 母版）
- 关联画布：`https://jimeng.jianying.com/ai-tool/ai-canvas/3980b3ae-8fe6-4926-a6d8-53330e300896`
- 经验蒸馏判定（`distill-ai-video-learning`）：`no_candidate`（用户明确授权将系统改顺，本轮改进已直接落入既有 canonical owners，不另起 pending advisory claim）

## 背景与暴露出的 6 项真实硬伤（v3）

v3 使用 `seedance_2.5_draft` 480p（报价/快照 `63 + 63 + 45 = 171` 积分）生成 S13–S15 三镜并全过各自单镜检查表，但作为观众连看 19.25s 串联片后确认存在 6 项观感与逻辑硬伤：

1. **S14 → S15 空间可达性穿帮 + 因果倒置**：林砚离门数步，切镜后左手却从左下伸上直接触碰两米多高门顶屏；且屏上仍为「临江路」时手已指上去，之后才变「终点站」。
2. **S13 → S14 假切镜**：S14 继承了 S13 实片末帧作为构图锚点，导致两镜焦段与占比几乎相同，7.07s 切点像卡顿跳帧。
3. **S14 林砚探颈僵持**：下半身几乎未动，脖子前探贴近苏遥脑后持续约 5 秒。
4. **S14 离场视线未对准门顶屏**：结尾转身朝车厢深处/苏遥而非回看左后闭门上方顶屏。
5. **缺少行驶地铁感**：吊环纹丝不动、车身零晃动，窗外黑条偏窄。
6. **S15 屏字漂浮与声音干切**：空壳环线屏加平面贴字缺少发光晕染/扫描线/玻璃反光融合，S14 刹车声在切点生硬断开。

## 本轮系统级改造（跨项目共享）

1. **开发侧草稿预览拼接工具**：新增 [scripts/draft_preview_assemble.py](../../scripts/draft_preview_assemble.py) 与单测 [tests/test_draft_preview_assemble.py](../../tests/test_draft_preview_assemble.py)（并在 `.agent/harness/policy.yaml` 注册 `draft_preview_assemble` scope 与 `draft_preview_assemble_tests`）。提供 LED 高斯发光、扫描线、玻璃斜向高光融合叠加、精确 `-t` 时长钳位、闪烁暗窗，以及跨切点尾音桥接（`bridge_tail_s` + `edge_fade_s`，兼容宿主 FFmpeg 的 `amix` 用法），始终输出 `UNACTIVATED_DRAFT_PREVIEW_NOT_HYPERFRAMES_MASTER` 与源/成片 SHA-256 provenance JSON。不替代 HyperFrames / `ResolvedTimeline` Production 母版。
2. **两阶段低分原型流程**：写入 [docs/canvas-continuous-production.md](../canvas-continuous-production.md#formal-narrative-output-defaults)（先用最便宜 480p 档如 `seedance_2.6_flash` 验证调度/反差/可达性/节奏，再按认可方案用 `seedance_2.5_draft` 升档或正式 1080p 出片并重验）。
3. **切镜反差、物理可达性与因果时序检查**：写入 [.agents/skills/open-video/references/reference-continuity.md](../../.agents/skills/open-video/references/reference-continuity.md)、[.agents/skills/open-video/SKILL.md](../../.agents/skills/open-video/SKILL.md) 与 [docs/shot-reference-planning.md](../shot-reference-planning.md)。
4. **观众合理性硬否决项**：写入 [docs/visual-quality-gate.md](../visual-quality-gate.md#assembly-harness-entry)，明确已确认穿帮判 `FAIL`，不软化为“PASS 但有轻微瑕疵”。

## v4 实测对比（`seedance_2.6_flash` 480p · 未提交仓库）

运行目录：`runs/drama-p1-jieshi-s13-s15-20261206/v4-system-validation-20261224/`（含 `director-coverage-v4.json` 零警告通过、各镜 `mcp-analysis.json` 与 `verdict.json`、`v4-assembly-provenance.json`、`assembled-review-v4.json`）。

- **成本与速度**：S13（6s、`12` 积分、59s）+ S14（7s、`14` 积分、75s）+ S15（6s、`12` 积分、49s）= **`38` 积分**（约 v3 的 22%，低于单条 7s `seedance_2.6` 720p `182` 积分的 21%）。注：S15 纯保存草稿期间因代理到 `jimeng.jianying.com` 的 TLS 握手接近 10s 发生两次 `40008` 超时；按恢复规范只读回查确认无重复节点后再重试保存，单次 `node run` 受理完成。
- **设定核验**：生成 `s14-v4` 时核对 `episode-01.md` 第 78 行（“倒影缺席只发生于 S01，S05 恢复”），因此选用保留双人清晰玻璃倒影的 `v2` 候选，保留 `v3` 为备选文件。
- **6 项缺陷实测复核**（如实记录，不夸大）：
  - **已解决（3 项）**：#1 S15 无手微仰高处顶屏 + 先闪变红字 `终点站`（1.69s）后画外音提问（2.40s，留出 0.71s 视觉反应拍）；#2 S13→S14 去掉末帧锚点后实现真景别反差切镜；#3 S14 林砚挺身独立站位无探颈（玻璃倒影同步抬头）。
  - **大部分解决（1 项）**：#6 `draft_preview_assemble.py` 实现发光/扫描线/玻璃高光叠加与 0.35s 尾音桥接；仍有轻微可优化项：叠加框尚未按屏幕边框 ~4–5° 透视倾斜做斜切变换。
  - **部分解决（2 项，诚实标明模型边界）**：#4 S14 结尾二人听到刹车声后明确抬头望向顶部屏幕方向，但偏右前上方而非左后闭门顶；#5 轮轨轰鸣与制动音桥听感明显增强，但 `seedance_2.6_flash` 画面中吊环仍几乎静止。
  - **两阶段流程额外佐证**：`S13-v4` 中林砚上身反应比 `seedance_2.5_draft` `S13-v3` 略僵，验证“先用 38 积分 `2.6_flash` 480p 跑通调度/切镜/逻辑，再切高保真档出正式演技与成片”的分阶段价值。

## 验证与证据边界

- `AGENTS.md`（15,998B）、`.agent/context/control-plane-playbook.md`（17,999B）、SHA 锁定的 `awesome-seedance/**` 与工作区无关的 34,111 个暂存文件均未改动。
- 实际工程验证见提交后的 commit-range Harness `focused` / `related` 回执；`full_regression_passed=false`。
- 本记录不含账号 PII（`userId`、`displayName`、`requestId`、token 或签名 URL）；最终扣费以账号积分账本为准，样片与预览均不等于 Production 最终验收。
