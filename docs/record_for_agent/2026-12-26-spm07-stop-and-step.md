---
record_kind: media_experiment
topic_id: spm07-stop-and-step
learning_eligibility: eligible
evidence_index_version: "1"
---

# SPM07 · Stop and step trial

## Scope

在 [离线排演](2026-12-26-dynamic-reference.md) 后，以 `34cf113c` 的工程和本地试拍脚本重测两项不同问题。
文件位于本地工作区 `文档/ChatGPT/AI-VIDEO/深潜站07-止沉与让步实拍-Flash/`。下表的相对路径从该目录起算。
本轮单独保存、核对并运行两份即梦草稿。沿用已认可的三张相同 PNG 和原用途，按本轮执行请求重新核对预算。
两条均为 Seedance 2.6 Flash、6 秒、480p、原声。各一次，未重抽，报价各 12 积分，合计上限 24 积分，实际结算未独立核对。

A 固定双人中景、双图首尾帧。B 单张侧面首帧和原生 `truck_right`。
前后两轮保持相同图、输入模式和各自的预设。白模、轨道采样、局部手势截图、动作或运镜视频都未作为原生媒体发送。
B 用多处修改后的表演及运镜正文，28 厘米仅见于文字和本地排演。两镜是独立技术试验，互不使用本轮另一镜的结果。没有验证片间连续性。

## Findings

B 揭示时可见悬空罐底和空盘，下手已移到罐侧。0.883 秒相对起幅，盘沿向左 11.45 像素，远灯向右 4.36 像素，窗沿向右 5.88 像素。
旧跟踪窗口在 3.50 秒仍有前柱遮挡，后续缺测。用同一盘右缘窗口重算两轮 3.50 秒至末帧的净位移，上轮向右 14 像素，本轮向右 17 像素。
中间有遮挡，不把两个端点解释为完整轨迹。林潜在敲击后明显低头，但 4.49、4.74 秒两声可辨，未满足一次轻响。
无法由二维运动反推唯一的真实机位，也无法由被挡住的底座判定触盘的精确时刻。

A 从罐底下方缝隙消失到手套离开提梁，上轮约 2.33–2.42 秒，本轮约 1.97–2.03 秒。接触由约 1.57 秒后移至 1.90 秒，提梁清空的时刻仍在约 3.9 秒。
本轮底座和盖沿纹理到 2.38–2.42 秒处于纵向最低位置，约 3.30–3.38 秒才明显松指。无法确认小指先松或止沉直接触发松指。

## Verification

两条下载文件各有 145 个画面采样、852 × 480 H.264 和 44.1 kHz 双声道 AAC。项目本地 `video-analysis.video_analyze` 已分别在原件上运行。
结合原声、密集帧、纹理追踪、声音瞬态和用户可回放的对照页核查。原始时间戳、文件摘要和不可测区间保留在本地的 `声画检查.json`、
`B-位移.json` 及各镜的检查、量测、提交意图和视频分析文件中。自动场景数无法独立证明镜头连续或表演成立。

## Evidence Index

两次不同任务按即梦实际预览的请求指纹分开。各自只有一次结果。分析结论与用户观感分开记录。

| evidence_id | independence_key | experiment_id | attempt_id | arm_id | artifact_sha256 | proof_layer | verdict | failure_class | relation_kind | related_evidence_id | source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| spm07-stop-04 | request:e96c6898ccca26111419e02f3ddcca530e397352f49ec0571e94152c5e468888 | spm07-stop-20261226 | spm07-step4-node_ymw1rjdqdn | N/A | 0e2b4c2905df0bbff5013141dcbf243ab2e0de703025680323f5d9520df96de7 | ANALYZER | NOT_EVALUATED | INSUFFICIENT_EVIDENCE | NEW_ATTEMPT | NONE | A-承重-原片.mp4 |
| spm07-step-04 | request:c04a0d757adae17da0d026a2f8337d213c874ace4484a82e5029721d35dcf1bb | spm07-step-20261226 | spm07-step4-node_qf6gkc4dwn | N/A | b32c02ae081b53fd53422b4d3ac2722a284b0d7351cd9024dd92fbd19719801d | ANALYZER | FAIL | QUALITY_FAILURE | NEW_ATTEMPT | NONE | B-右移-原片.mp4 |

## Assessment

A 的可见先后成立，触发与受力待证。B 的反应顺序有改善，空间方向、托掌揭示和单次声音要求未达。
两镜均停止本轮尝试。单镜多处文字改变、各测不同目标、无隔离的动态参考对照，不能推断白模作为视频参考的效果或模型通用能力。
若继续试验，先在相同机位上分离动作或路径变量，核实所用模式和实际动态素材的绑定。没有新增批准、生产准入或发布结论。
