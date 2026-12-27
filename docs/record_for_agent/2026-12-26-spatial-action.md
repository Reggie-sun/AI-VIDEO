---
record_kind: media_experiment
topic_id: spatial-action
learning_eligibility: eligible
evidence_index_version: "1"
---

# 《断线》第三镜的单张参考对照与动作时刻核查

Date: 2026-12-26

## Scope

接续[四片动作对照](2026-12-26-action-review.md)。10 组各 1 名组长与 19 名成员，
分工复核四片、参考图、原声、工程接口和历史案例。分段取证不等于每人独立看完所有影片。
旧图的来箭出画，第一次补图中箭尖正对剑尖，无法接到下一格的杆身断裂。
本次用内建 imagegen 补第三格，刀客俯身、剑刃与完整箭杆相交，两名审查员独立盲读后复核。
只更换第三个图片槽。归一化资源标记后，16 秒拍摄正文相同，另外五个资源、比例和规格不变。
沿用用户交给 Agent 的创作决策，单独核对试拍意图、实际六格、报价、预算和一次性提交。
即梦 2.6 Flash，480p 原声，1 次，报价 32 积分，账户差额 32。该组累计 224 积分。

## Verification And Findings

桌面项目 `动作空间验证/wuxia` 的 `film.mp4` 和本地修订片均经项目 video-analysis 检查。
新原片 4.80 秒切入时刀客已经俯身。肩、剑、箭首次同框。约 5.30 秒箭尖与剑刃重叠，
5.38 秒露出，6.55 秒才切入木屑飞溅。原声有两次撞响。新图有助于读懂这一刻的空间关系，
却没有拍全避让的开始，接触后还有不自然的停顿。只有这次重采样，不能推断模型的一般能力。

`断线-越肩版.mp4` 是 15 秒本地审看副本，SHA-256 为
`7d5263b5845f7da24432af302d9a8342592f3ca4df6b3df1b44a7dabd4f25dcc`。
原片 385 帧，副本 361 帧。只调整交刃附近的取帧与原声衔接，保留原始镜头顺序，不生成缺失的躲闪动作。
5.50 秒与 5.55 秒切前后的相交位置较接近。重音提前 80 毫秒，约 5.57 秒进入强响，
复听未发现第二次撞击，片尾保留“多谢”。`match.json`、`sound.json` 保留画面索引、音频窗口和摘要。
`断线-三版对照.html` 按事件定位，实测原速带声播放到片尾。浏览器运行不等于完整独立声画验收。

## Workflow

[导演排演](../director-shot-preflight.md#同框动作核对)可将同一帧的人工标点与草案、演员和参考图绑定。
用对应的关键动作要求回测，旧武侠图缺箭杆，旧手绘动画接帽近景缺鞋底和门槛。
只用于局部姿态的图片无需证明其他动作。新图点位齐备，运动仍未评。
这项软件检查在本次送拍后回测，没有追认生成资格。
[审片](../toonflow.md#动作时刻核对)从排演报告导入顺序要求，绑定各自视频和实际时段。
`trial.log` 记录原片 REJECT，修订版因无法确认完整沉肩过程和完整原速听看而保持 NOT_EVALUATED。
未激活作品，未产生跨项目自动采纳结论。

## Evidence Index

| evidence_id | independence_key | experiment_id | attempt_id | arm_id | artifact_sha256 | proof_layer | verdict | failure_class | relation_kind | related_evidence_id | source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| spatial-wuxia-03 | request:2609270fe4e4fa4b8b26d8843e53a57db655c455740141f805a8234bd30ca6e1 | spatial-action-20261226 | wuxia-take3 | N/A | 70444b5cbbea232c7e502d13ca0617e1ae9533f65f9414ddd3299ab06656e3d1 | ANALYZER | FAIL | QUALITY_FAILURE | NEW_ATTEMPT | NONE | audit-raw/70444b5cbbea232c7e502d13ca0617e1ae9533f65f9414ddd3299ab06656e3d1/decision.json |
