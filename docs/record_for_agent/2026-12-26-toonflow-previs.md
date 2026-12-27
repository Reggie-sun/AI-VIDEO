---
record_kind: architecture_implementation
topic_id: toonflow-previs
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Toonflow P2 Local Previsualization

Date: 2026-12-26

## Current Runtime Truth

基于 `5663836e` 的[连接器](2026-12-26-toonflow-bridge.md)，为 Codex 操作端增加
[单场排演](../toonflow.md#p2-单场三维排演)。输入为单场剧本或导演计划，执行范围限本次新增的
TrumanMap 节点，使用 Toonflow 2.1.0 本机 MCP。已保存的旧排演不就地修改。脚本不会调用
Toonflow 内置 Agent、收费模型、激活或写入正式制作状态。

## Verification And Evidence

验收根目录为桌面项目下的 `Toonflow本地测试/P2导演排演`。使用隔离实例及工作画布副本。
以下为软件接线测试剧本，非正式作品或模型质量结论。

- 指挥中心 base1，4 镜，共 117 帧。整场原生视频 SHA-256
  `2214ccca776f72f762c01809741d0c07b6a71c08fbd4a8ff6bed047aaee251dc`。
  同场纯文本输入 text1 生成 4 镜 118 帧，未声明使用相同节奏。
- 调焦 close-final 仅第 2 镜从 38 mm 改为 48 mm，其他 3 镜焦距和镜头时间表未变。
  `close-final.log` 和 `close-final-replay.log` 对应同一版本。
  上游整场重新渲染会改变 MP4 编码字节。交付参考包按父版摘要复用 9 份未改分镜素材，
  保留原生重新渲染的文件和比较结果，不把原生重渲染称为逐镜增量渲染。
- 客栈大堂 inn5，4 镜，共 161 帧。整场原生视频 SHA-256
  `90ab66092b32d66979020a470573acc3870f66f534038aedc072919890b3037e`。
  两个场景共用同一执行入口，未按故事名分派。指挥中心和客栈重开后按原键重放，
  见 `replay.log` 和 `inn-replay.log`。
- 本机 `video-analysis.video_analyze` 及逐帧解码覆盖上述整场文件。均为 1280×720 静音白模。
  `check_import.py` 使用本地声明的参考槽位，通过既有 Registry 准备方法测量文件。
  另测客栈第 4 镜 2.708 秒可准备；指挥中心第 4 镜不足 2 秒被既有准入规则拒绝。
  未对正式项目执行 Registry 合并和提交。未读取真实用户画布正文做创作。

## Corrections And Limits

初次输出标签比预期多一个场景名，现按宿主命名格式解析，先记导出回执。客栈铺地资产在
空白草稿自动搭景时未被目录识别；显式模板先由编辑器载入并保存，复读组名和物体数后再排镜。
背景角色比末镜多走 1.86 秒，客栈示例显式允许在 3 秒内延长末镜，避免未覆盖的黑场。
没有授权延长时遇到时长不一致即停。失败目录保留，未复用失败编号。

文本节点输入与文件输入共用解析器，节点路径有离线契约测试。本轮浏览器实跑覆盖纯文本文件与
结构化导演计划。受控变焦只支持从无修改的父版派生。未验证多场长片、复杂道具接触或真实视觉质量。
本次为工程验收，不产生可自动采纳的创作经验。
