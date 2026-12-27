---
record_kind: media_experiment
topic_id: four-genre-pilot
learning_eligibility: eligible
evidence_index_version: "1"
---

# 四种风格的独立剧情试拍

Date: 2026-12-26

## Scope

用户授权并发验证。按[导演工作流](../../.agents/skills/open-video/SKILL.md#read-the-storyboard-before-shooting)
以[《回声·别开》修订审看版](2026-12-26-echo-stop-film.md#approved-viewing-reference)的动作因果与信息揭示为对照。
四组独立创作，每组一张 ImageGen 六格分镜，隐藏说明交给独立审片员盲读，复核后分别导出六张。
都市稿补了回身与换鞋的时间省略，奇幻稿补了蹄迹铺桥的因果。四份 coverage 和离线导演排演未报结构缺口。

即梦 Seedance 2.6 Flash，多模态六张图，16 秒、16:9、480p、原声。每片独立画布，分开核对
实际草稿、报价、引用顺序与回执，重叠等待生成。每次 32 积分，各一次，账户差额合计 128。
不同剧情、机位、动作和风格同时变化，每类仅一次。无法估计类别成功率或归因于某个单一变量。

## Findings

| 片名 | 能看懂的动作 | 风险与处理 |
| --- | --- | --- |
| 《断线》 | 女侠越肩断箭，刀客垂刀说多谢 | 6.55–7.13 秒切到刃口，遮住接触点，无法证明箭尖避过刀客肩膀。保留原片。 |
| 《多一双》 | 父亲推出黄拖鞋，女儿由离开转为进门，问答说完 | 取鞋镜头的右后方提前出现女儿和箱子。仅在审看版收紧第 71–112 帧构图并随手下移，复查未见穿帮。 |
| 《等下一班》 | 追帽、误车、还帽、相视而笑次序清楚 | 撤脚回站台的动作未完整呈现。远景主动省略列车驶离时间。不能断定男生有意留下。保留原片。 |
| 《渡火》 | 灯火化鹿、落岸、旅人踏上光桥 | 第 239–245 帧黑场中断落蹄。审看版用已有腾跃画面局部运动补帧，10.33 秒切蹄部近景。实际桥从右向左长出，未实现预期从左向右铺桥。 |

## Verification And Limits

桌面项目的 `四路验证/制片` 下按 wuxia、city、anime、myth 分开保存。
每组的 `director.json`、`sealed.json`、`one-use.json`、`媒体实测.json` 和 `screening` 记录独立复述、核对与限制。
四个原件和两个修订副本都运行了项目本地 video-analysis。四个原件各 385 帧，854×480。
两份 `correction.json` 核对修订前后全部画面时间戳和每片 694 个音频包一致。
修订仅供本地审看，原件失败记录保留。四部播放文件与本地单页内嵌视频摘要逐一相符。
`playback.json` 记录浏览器原速带声连播，零掉帧。独立复核为抽帧与听音，未签完整原速声画或用户验收。
未正式采用，未加生成次数。本轮缺陷类型不同，不推导通用制作规则。

## Evidence Index

| evidence_id | independence_key | experiment_id | attempt_id | arm_id | artifact_sha256 | proof_layer | verdict | failure_class | relation_kind | related_evidence_id | source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| four-wuxia-01 | request:5b4ce4fb8be43fd7a23fb6a64b2db35f3ae4975beee1fb7b8b8e7564dbd8d868 | four-pilots-20261226 | wuxia-take1 | N/A | f764b618c6175ad62b360970ea829253a66147225ab10aeaa2ba50b4fb96fb14 | ANALYZER | NOT_EVALUATED | INSUFFICIENT_EVIDENCE | NEW_ATTEMPT | NONE | wuxia/screening/f764b618c6175ad62b360970ea829253a66147225ab10aeaa2ba50b4fb96fb14/decision.json |
| four-city-01 | request:a585a8a4eca5df547666001c40ff239b3c23f77ae36e4937a63a42c78e54a40f | four-pilots-20261226 | city-take1 | N/A | 2d1f66eb34ef7bff2972f0ca3b6e7d1c2f3b149af3609606153047771d526cd5 | ANALYZER | FAIL | QUALITY_FAILURE | NEW_ATTEMPT | NONE | city/screening/2d1f66eb34ef7bff2972f0ca3b6e7d1c2f3b149af3609606153047771d526cd5/decision.json |
| four-anime-01 | request:e2a063aad302a44dc85c2267a65a919ee420dbb4b67ba3159cee328885d0da6f | four-pilots-20261226 | anime-take1 | N/A | 9a96cd957cedff8ccebb5ab3f36d92e4ff914c0ba31a3aab7ebed30ac334e188 | ANALYZER | NOT_EVALUATED | INSUFFICIENT_EVIDENCE | NEW_ATTEMPT | NONE | anime/screening/9a96cd957cedff8ccebb5ab3f36d92e4ff914c0ba31a3aab7ebed30ac334e188/decision.json |
| four-myth-01 | request:34c4be03857892ac7ca3156a75607e43a818e4d8a72660d158bb9b0be933c3d0 | four-pilots-20261226 | myth-take1 | N/A | 8ba16c2e193fe6abe5bba53363b4431fd185976571fa04ffa2c53a70c9672ede | ANALYZER | FAIL | QUALITY_FAILURE | NEW_ATTEMPT | NONE | myth/screening/8ba16c2e193fe6abe5bba53363b4431fd185976571fa04ffa2c53a70c9672ede/decision.json |
