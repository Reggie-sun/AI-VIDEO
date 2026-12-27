---
record_kind: architecture_implementation
topic_id: toonflow-independent-review
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Toonflow 独立审片与《回声》退修

Date: 2026-12-26

## Current Runtime Truth

用户否决了[上次联调](2026-12-26-toonflow-cut-revision.md)的 44 秒审看版。
此前技术结果仅证明可重放。用户明确要求由 Agent 主导并同意调整有问题的工作流。
本次在 [open-video](../../.agents/skills/open-video/SKILL.md) 写明委托边界与独立审片职责。
以往只用时间线的镜头边界会漏掉素材内部的动作跳变。现在由
[审片入口](../../scripts/toonflow_screening.py)同时提名实际帧变化，独立意见可阻止回传。
不改变原制作项目状态、付费授权、逐镜要求或最终验收。

## Verification And Evidence

桌面项目 `Toonflow本地测试/独立审片实测` 留存原始证据。10 组各 1 名组长与 19 名成员，
分别检查画面、声音、故事、复用、接口和测试。各组分工不同，不是 200 次完整听看。
宿主按独立审查结果整理本地答卷。未进行新的付费视频生成。

- 原片 4a9ae7af 的第 297→298、414→415 帧托扶位置跳变，镜头内柱体挡住主体，
  来客在对白前已可见。独立审片明确要求退修。34 秒 d3af3c72 开头 3 帧空窗闪现，也退修。
- 重剪保留同一机位的托接、松手和撤手，第二幕用原有落罐修声入口局部修复，去掉提前出现的来客。
  沿同一 ResolvedTimeline 渲染 768 帧。32 秒 82b49e62 的第 9 秒和 29 秒声音突变。
  使用原声前后余量局部混合，视频包与时间戳逐一核对相同，三段混音对照零采样偏移。
- 现有本地审看副本为 `校正/回声-原声重剪.mp4`，SHA-256 为
  `4bd94ef2403ec8ecd57539fdb4d260dcde74601cefb43b4255f6d001a20805fe`。
  `校正/接点修复.json` 和 `校正/blend-analysis.json` 记录修声范围和整片分析。
  9 秒回双人镜时手位还有轻微变化。29 秒前后相邻 100 毫秒单声道均方根电平差约 0.2 dB。
- Antigravity 新版审查返回 ERROR 且无答复，见 `agy32.json`。独立逐帧、听音和叙事复核
  不等于完整动态声画审看。原 44 秒版与最新 32 秒版在真实文件上分别 REJECT 和 NOT_EVALUATED，
  `capture.log` 核实两者均未调用画布写入。32 秒版未激活或通过正式验收。

## Limits

[测试](../../tests/test_toonflow_screening.py)中允许回传的分支使用模拟答卷。文件系统与评审员身份仍依赖受信宿主。
本次是同一素材家族上的工程与剪辑修复，未归纳跨项目模型经验。
