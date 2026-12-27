---
record_kind: architecture_implementation
topic_id: echo-reference-redesign
learning_eligibility: ineligible
evidence_index_version: "1"
---

# 《回声》重新分镜与制图流程

Date: 2026-12-26

## Current Runtime Truth

用户对[重剪版](2026-12-26-toonflow-screening.md)仍不满意，认可保留人物和世界观、重做静态分镜，
并允许调整出图技能。本次修改剧情参考的[制图指导](../../.agents/skills/scenario-seedance-storyboard/SKILL.md)
和[导演核对方法](../../.agents/skills/open-video/references/reference-continuity.md)，不改变服务商、审批与运行时代码。

## Verification And Evidence

桌面项目 `Toonflow本地测试/回声分镜与参考图对照.html` 可对照旧图。Flash 版交接图含窗外蝠鲼，
正文要求当时不出现，实际选片在交接时是空窗。第二幕参考标准版末帧，与剪入的 Flash 版中段
出点的扶罐姿势和视线不一致。输入矛盾有据，不能推断它解释了全部质量问题。

新材料位于 `Toonflow本地测试/回声重新分镜`。沿用两人、器皿、舱室和窗外生物的外观，
把高举交接改成推盘和制止开盖，使用四份内建制图输出。前三份只在页面中显示选用的格位。
原始文件摘要、尺寸、输入和用途见 `出图核对.json`。A3 提梁状态不清，C1 两袖同侧，
改用 D1。B4 只见手在空中，改用 C3、C4 同机位表现停手与落掌。

两名独立审片员仅看无动作文字的九格图，均能读出停手、来客及最终不开盖。
对为何阻止、接触怎样解除仍有疑问。导演稿加入上次碰盖后听到异响的台词，
第六镜要求从双手接触开始。第七镜要区分冷光反射和水母自主发光。新增说明未作二次观众测试。
`coverage-check.json` 覆盖 8 镜，`rehearsal.json` 未报结构缺口。
相邻固定机位重复提示保留，末镜两格设计为同机位连续拍摄。
浏览器验证九格离线载入、翻页、说明切换与移动布局，PDF 为单张 A3 横版。

## Limits

属于静态创作与流程指导。不能证明接触受力、声音时序、口型或连续运动。
未向视频模型提交素材，未写入正式资产、审批或验收，未改变旧片退修状态。
同一故事下的分镜探索未形成跨项目经验结论。
