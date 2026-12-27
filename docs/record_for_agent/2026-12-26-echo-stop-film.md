---
record_kind: media_experiment
topic_id: echo-stop-film
learning_eligibility: eligible
evidence_index_version: "1"
---

# 《回声·别开》24 秒实拍与原声审看

Date: 2026-12-26

## Scope

接续[九格分镜](2026-12-26-echo-reference-redesign.md)。用户委托主导演及审片员确认合理后开拍。
两位分镜审查员均未提出拍摄阻断。使用已展示的九格离线页面逐格导出实际画面，
按 A1、A2、D1、A4、B1、C2、B2、C3、C4 绑定 9 张图片。没有发送未采用的画格或旧版末帧。
第七镜才出现舷窗和蝠鲼，末镜按一镜两个动作状态设计。相邻固定机位重复的提示保留。

桌面 `Toonflow本地测试/回声别开试拍` 留存实际输入、预览、编译检查、意图、分析与录制结果。
即梦 CLI 的 Seedance 2.6 Flash，480p，原声，24 秒单次多镜头试拍。草稿回读核实
正文、模式、时长及全部引用。限 1 次、48 积分，报价与账户差额均 48。只取回同一受理结果。

## Verification And Findings

原件 854×480，H.264 与双声道 AAC。真实时间戳对应 577 帧、7 个切点。
项目本地 video-analysis 对原片和审看副本分别核对。逐帧检查与分段听音发现三句对白可辨，
按住、先撤手套再离盖、收手落桌成立。首句说话者嘴在画外，未声称逐帧口型验收。
原片 7.55 秒警告近景朝向与分镜相反，15.3 秒切到窗边时人物已转头，水母伞缘已有蓝色。
未通过原件要求，停止继续生成。

本地审看副本仅镜像第 181–260 帧的近景，在第 367–449 帧对静止罐中伞缘局部校色。
首两次旧版 FFmpeg 导出有末帧被标为弃用的问题，保留中间版。按原时基和末包时长重导，
核实全部画面时间戳一致、1039 个音频包的内容和时间一致。约 19.5 秒伞缘转蓝，
约 23.44 秒听见掌心触桌。没有补拍人物转身，落掌后停留时间短于设计的一秒。

`逐镜复核.json`、`校正核对.json`、`浏览器回放.json` 和按媒体摘要分开的答卷保存实际检查。
三位审片员未提新退修。浏览器原速带声播放到结束，零掉帧。独立审查使用抽帧及分段音频，
没有完整原速声画审看证明。审看副本不替代原件结果，不激活，不代签正式验收。
一次试拍不能证明方法的普遍优劣，不产生跨实验结论。

## Evidence Index

| evidence_id | independence_key | experiment_id | attempt_id | arm_id | artifact_sha256 | proof_layer | verdict | failure_class | relation_kind | related_evidence_id | source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| echo-stop-01 | request:cd9b17378d2355fcb330ee9cfa23e276d1dd5a2a99533010ad7187df77d88a4c | echo-stop-20261226 | echo-stop-take1 | N/A | 0826cc4c116ec8e1ad7d18dea8b599eb28ee315ed36a0422a24bd78b532cd624 | ANALYZER | FAIL | QUALITY_FAILURE | NEW_ATTEMPT | NONE | 逐镜复核.json |
