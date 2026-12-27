---
record_kind: media_experiment
topic_id: cinema-window-pilot
learning_eligibility: eligible
evidence_index_version: "1"
---

# 《靠窗一座》四场试拍与第三场局部修改

Date: 2026-12-26

## Scope

按用户确认的全新多场景验证，分别测试单场可读性、跨场声画和工作台接管。
10 组各 1 名组长与 19 名成员。前期分工包括既有样片、工作流、视角和工具复核。
各场独立读图与取回原片，另有人在未读导演稿时审看成片。没有声称 200 人各自看过整片。

桌面项目 `靠窗一座` 保存 `brief.md`、`参考索引.md`、四场 `scene*/` 与 `production/scene*/`。
每场一组原创参考，第二场首版存在电话重复接听和手位问题，换图后重新盲读。
每场实际使用 6 张分格图。逐一核对编译引用和图像摘要后，由 Agent 按用户委托依次试拍、取回和检查。
即梦 Seedance 2.6 Flash，480p，16 秒，原声，每场各一次，报价与账户差额合计 128 积分。
实际输入与回执留在本地，未自动升档。

## Scene And Assembly Evidence

1. 空影院找到旧片并给父亲留座。第一场电话人声有儿化，转身拿电话为省略。
2. 父亲因下不了楼而婉拒。原片放机时疑似换手，11.26 秒之后又有两声敲击。
   连片采用 `production/scene2/window.mp4`，以同场雨窗过渡并用原声底替换多余撞响。
   放机的部分动作留在画外。独立复核听见一次落桌声，之后抚摸木车。
3. 放映室里先看墙再装片，从穿片完成切至推车，拨开关后灯亮。
4. 从窗边看见投影，父亲触摸木车，末句呼应开场。两处窗口和墙没有同框，
   第二场桌上的手机在场间省略后没有再出现。跨场地理靠视线和剪辑推断。

原片与变体按文件调用本机 video-analysis。使用原有 CompositionSpec、ResolvedTimeline、
HyperFrames 0.7.103 渲染 32、48 与 64 秒版本。原 MP4 与混音间有 AAC 延迟，
同步审看副本从同一份已核实的混音导出。最终 64 秒版本保留 1536 帧，调节原声雨底、对白和汽笛，
四段对齐均为零采样偏移。桌面 `原声整理.json` 记录参数。抽帧和分段听音未替代独立原速全片验收。
浏览器带声原速播完，零掉帧。最终成片保持审看状态，不发布或激活。

## Edit And Rollback

专用浏览器实操模拟接管第三场。两次接管期间导出、过期归还均被拦截。每版重新读取保存的节点，
版本 2 和 3 相对父版均只改 S03。版本 3 恢复初版的选片摘要和渲染文件。未验证真人操作体验。

首次完整改镜重渲染复用第一、二、四场的全长导入副本。第二场末尾 36 帧的解码像素仍有小差异，
最大逐帧亮度平均绝对差 0.798。不能从复用输入就推断输出像素锁定。
经检查两版编码参数、帧时钟相同，在第 1033、1076 帧均有独立解码边界。本片的离线试听副本用
`isolate.py` 只替换这两个边界间的编码包。核对每个解码帧，43 帧变化、其余 1493 帧和全部
3001 个音频包一致。证据见 `版本比对.json`、`单镜核对.json`、`cinema1.json` 至 `cinema3.json`。
此为特定片段的资格验证，不承诺其它编码和任意切点，也未扩展正式运行时。

- A，`靠窗一座.mp4`，摘要 `e0658ca83f8f5880437e1de947499756a9532a1b8b229056208572a5d8293f46`。
- B，`靠窗一座-单镜修改.mp4`，摘要 `b98a205b08f53356324a627ff8ce4ad8888e25168af5e892203af64ba5605d5e`。

## Evidence Index

| evidence_id | independence_key | experiment_id | attempt_id | arm_id | artifact_sha256 | proof_layer | verdict | failure_class | relation_kind | related_evidence_id | source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cinema-1 | request:70d93f7f80799c0ac0eee713ce5a9c0f899a4903a9847d8c6b11910c1babef17 | cinema-pilot-20261226 | scene1-take1 | N/A | 2e1aec6454cd61a84b2313bd9edd0e5e7051343b161df3e7670955bd6a580a70 | ANALYZER | NOT_EVALUATED | INSUFFICIENT_EVIDENCE | NEW_ATTEMPT | NONE | production/scene1/review.json |
| cinema-2 | request:322afcef0c3534be9aa9ee58377b797ffc2447098a676ddd693b3abae7f3033a | cinema-pilot-20261226 | scene2-take1 | N/A | cb940236fdd14b1b956cd6940bf6200af52c3c3eea90806d73b96f536277b34d | ANALYZER | FAIL | QUALITY_FAILURE | NEW_ATTEMPT | NONE | production/scene2/review.json |
| cinema-3 | request:024e47b614dc91d3f768bd4c4398f5518412d512575211484074ac115b1e18d5 | cinema-pilot-20261226 | scene3-take1 | N/A | e54f6066196c7db8ec9dcef30cebacd3f7af0e98f3cf3994e3afae8e488ac078 | ANALYZER | NOT_EVALUATED | INSUFFICIENT_EVIDENCE | NEW_ATTEMPT | NONE | production/scene3/review.json |
| cinema-4 | request:7a822c115b1aa1a022aa2fdfe6832968e3a7ece35b1bc30a60f09fccefb6d01b | cinema-pilot-20261226 | scene4-take1 | N/A | 3e356924120183b8dfbdd7f3fae7730fed13dc6825be49dfc79a64787409df89 | ANALYZER | NOT_EVALUATED | INSUFFICIENT_EVIDENCE | NEW_ATTEMPT | NONE | production/scene4/review.json |
