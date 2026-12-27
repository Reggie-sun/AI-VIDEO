---
record_kind: media_experiment
topic_id: four-action-review
learning_eligibility: eligible
evidence_index_version: "1"
---

# 四片动作对照与指定时段复核

Date: 2026-12-26

## Scope

用户要求继续优化并允许改动相关工作流和技能。以[四片试拍](2026-12-26-four-genre-pilot.md)上次实际放映的版本为 A。
本次 B 组有两次新的独立生成，另两片只在本地处理。保留全部对照，包含不推荐版本。
[导演工作流](../../.agents/skills/open-video/SKILL.md#动作在画内是否可见)增加了在取景时复核动作、对象和参照物的步骤。
例如旧动画第三镜要求看清退步，文字却只要求机位对准上身。按现有站位核对脚、门槛和帽子的关系。

## Live Pilots

在原有各自画布为两个 16 秒片段创建新任务。既有四个任务已取回，此次独立上限两次共 64 积分。
保留原有六个资源、顺序、模型、规格与时长，已比对编译结果，只有第三镜的文字不同。
本次 Seedance 2.6 Flash 480p 两条各 32 积分，账户差额 64。每片 385 帧。
完整片段重新生成，无法控制随机性，其他镜头也有变化。

- 《等下一班》建议 B。5.33–6.17 秒全身画幅内可见男生从车门跨出、扑帽并屈身接稳。
  不能确认完全先站稳再接。首镜仍已上车，后段省略女生走近，旧版抓帽特写更清晰。
- 《断线》保留 A。B 的 4.80–6.55 秒仍未同框显示肩膀、剑尖与来箭，刃口微距遮掉相对位置。
  新参考静图只说明可以让三者同框，完整箭杆高于俯身的男子，不能证明擦肩或受力，未再次提交。
  旧版同样有空间证据缺口，保留 A 是相对选片决定。

## Local Comparisons

- 《多一双》沿用前次取鞋修订，在本地第 286–306 帧延展前脚落地之后的动作。
  第 307 帧切全景时不再从后脚越槛跳回门外。步伐略有停顿。建议 B。
- 《渡火》沿用前次腾跃修订，调整第 248–252 帧的亮度与色彩。蹄部入镜平均亮度跳变减小，
  近景云层略灰，桥面延伸方向仍与原稿不同。建议 B。
- 两个本地副本分别核实时间戳、帧数及所有音频包一致。都是审看候选，未激活。

## Verification

桌面目录 `四路优化/实测`。两次新生成和两份本地修订都对实际文件运行了本机 video-analysis。
独立审片员抽帧和听音，不签完整原速声画或用户观感。新旧请求与成本见 `成本与变量.json`，
输出按四个题材子目录存放。并排回放只用于视觉比较，双路同步有小量偏差。

[独立审片命令](../toonflow.md#指定时段复核)按实际时间戳提名近黑、停帧和片头尾闪帧。
判定必须逐个覆盖指定问题的时段与证据类型。旧否决保留，旧通过不能跳过新增检查。
`regression.log` 覆盖 12 个文件，只有原始《渡火》出现 black-239，旧 34 秒《回声》出现 flash-3。
在相应修订版上不再触发。其他检查项由导演指定，不具备自动理解角色站位的能力。
`votes.log` 记录武侠退修，另三片缺独立原速全片证据，保留未评。没有根据单次样本推广某种模型能力。

## Evidence Index

| evidence_id | independence_key | experiment_id | attempt_id | arm_id | artifact_sha256 | proof_layer | verdict | failure_class | relation_kind | related_evidence_id | source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| action-anime-02 | request:12aa0b17b973d0511b9796a24bae0f2e00243c003e66276cd6a7f6aeea5796b9 | action-anime-20261226 | anime-take2 | N/A | 187d458ab1248c56592c77b8c4ac12a60dec1742575040060df5e604fb18948e | ANALYZER | NOT_EVALUATED | INSUFFICIENT_EVIDENCE | NEW_ATTEMPT | NONE | regression/anime-new/187d458ab1248c56592c77b8c4ac12a60dec1742575040060df5e604fb18948e/decision.json |
| action-wuxia-02 | request:5321e601bbd863da78e07489d25e755d999938c418545a9b0a998b378b6187f3 | action-wuxia-20261226 | wuxia-take2 | N/A | 57bc31ef9260d455a2bca9b709ae3cf8b00ef60f296ad1311041e774c1f71680 | ANALYZER | FAIL | QUALITY_FAILURE | NEW_ATTEMPT | NONE | regression/wuxia-new/57bc31ef9260d455a2bca9b709ae3cf8b00ef60f296ad1311041e774c1f71680/decision.json |
