---
name: scenario-seedance-storyboard
description: "Use in AI-VIDEO when approved coverage needs missing action-state reference images, clean keyframes, a storyboard or a reference-to-input plan, especially hand/prop contact, loss of support and multi-person continuity. Does not redesign coverage or execute video generation."
license: MIT
---

# Storyboard And Action Reference Preparation

## Scope And Ownership

这是 Scenario Seedance Storyboard 的 AI-VIDEO 适配入口，仅负责把已批准的动作与摄影决定变成
可查看的参考素材。`open-video` 拥有故事、摄影及完整事件分组；`seedance-authoring` 拥有所选
版本的最终视频文字与参考语义。本入口优先于下载原文 [UPSTREAM.md](UPSTREAM.md) 和其
references；来源固定在 [SOURCE.json](SOURCE.json)，保留 [LICENSE](LICENSE)。

## Reference Preparation Before Video Authoring

制作与复用参考时，沿 Director 的 [Reference Continuity Review](../open-video/references/reference-continuity.md)
核对实际空间、视角、道具与动作状态；分清允许的剧情变化和意外漂移。其审看图/模型输入区分及结果记录
同样适用于下列步骤，不增加独立审批状态或自动重生成规则。

消费同一 [Shot Reference Plan](../../../docs/shot-reference-planning.md) 的 needs、motion 等级、
白模理由和已选/缺失输入；只为尚不能可靠判断的视觉状态补图。`review_only` 可仅是需审查的状态，
不是每项必须生成一张图。按持久锚点、干净首尾帧、中间引导图、连续视频分别交接；中间图没有精确时间保证。
motion 为建议时不阻断简单镜头；required 缺失则返回控制缺口，不用多张静态姿态充数。
多人遮挡/接触轨迹需预演时先核对已有真实素材，再沿 [Blender routing](../../../docs/blender-routing.md)
选择静态布局或连续 playblast，不替 Director 重做 coverage，不默认所有 Shot 都制作白模。

1. 对照前镜实际末态、approved Shot 和失败成片，区分已有、可复用及缺失的参考。
   单张开场能覆盖人物外观，不自动代表动作过程已有视觉依据；关键接触、支撑转换、释放、
   落点或反应不清楚时，先补相应状态图或适用的运动参考，不能只反复加长文字后提交。
2. 先核对 selected surface 的模式、素材槽和版本上限，再设计图片包。人物/道具补图交
   [identity specialist](../scenario-identity-library/SKILL.md)；场景图明确柜台/物件位置、
   视线、轴线和光位。按需要制作干净入口、关键动作、出口及反应图，不规定固定图数或宫格数。
3. 每张动作图实际引用已认可身份/场景资料，检查姿态、左右手、接触点、受力、枪线等邻接物，
   并与相邻状态比较。开场图必须符合真实入口；不能把中途落稳状态冒充上一镜结尾。
4. 分镜板供人理解次序，干净关键帧承载目标画面；图中的标号、箭头和文字不应成为最终美术。
   可按需查阅 [board-craft](references/board-craft.md) 的逐图检查方法；不继承自动分数验收。
5. 展示制作出的图片及每张职责，明确哪些仅供制图/审看、哪些实际输入视频模型。
   正常速度、失重后立即掉落等时间关系不能靠静态图证明；需要时评估合规运动参考，
   没有就报告控制限制，不声称关键帧保证物理动作。

## Review The Actual Frames

按[实际选片与揭示顺序](../open-video/references/reference-continuity.md#check-the-selected-cut-and-the-reveal)
核对制图结果。多人同框时，从每个人的衣袖沿手臂追到接触点，不能只数手、看颜色或看道具是否出现。
若一张图同时提供了需要的姿势和不该发生的事件，把这两项分开处理。先清理输入，再按需要补图。

多格图要逐格选用。记录原图和格位、该格用于哪一拍、保留或排除的原因。
混有废格、未来剧情或说明文字的整板只供审看。下游需要独立关键帧时，另备核对过的干净画面，
不要把网页里只显示局部的整板当成单帧上传。一次动作可以有多个状态格，不必每格切一次镜。

按[动作可见性](../open-video/SKILL.md#动作在画内是否可见)核对实际送拍图。
以裁切后的画幅为准，逐一指出做动作的人、目标、支撑面或障碍物在哪里。
图里只有伸手时，不把它当作落脚参考。主动作在画外或被挡住时，区分是只借局部姿态还是必须重构图。
需要补图时，选能同时看出相对距离的机位，独立复述本格能证明什么、仍缺什么。剑尖和箭尖同时入画
只能说明位置，不能证明已经击中箭杆。静态候选不代替下一次真实审片。

对需要同框的画格，按[同框动作核对](../../../docs/director-shot-preflight.md#同框动作核对)在实际选中的
单张参考图上标点。画外、遮住或无法辨认的参照留空，不得跨图拼凑。换图或换裁切后重测。
比较动作特写的切入前后，追踪接触发生在物件的哪一段，例如箭尖、杆身或尾羽。
若反打、遮挡或剪辑省略了必要的动作阶段，把尚缺的环节交还导演。

## Jimeng Canvas Handoff

画布节点、连线、文字提及和本地图片清单均不证明模型已经收到图。最终必须核对 selected
profile、native mode、实际 material 列表/顺序、图片身份与最终引用。

- 首帧、首尾帧、全模态参考按当前画布能力分别处理，不能把全套人物图强塞进首帧模式。
- 多参考图不自动获得严格首帧或按图逐时刻执行的保证；若需要精确入口，先向 Director 返回
  模式与连续性取舍，再由 existing selection/authoring owner 落定。
- 不硬套上游 2.5 时长、Scenario 字段、分镜必然服从或连续动作保证；用户选2.0就只用对应
  overlay 和实际2.0能力，不因参考需求静默换模型。

输出复用当前 Shot/素材记录中的图像用途、状态关系和实际输入映射，不另建 schema/manifest。
生成经既有 adapter、budget、permit、committer；本 Skill 不调用上游 `model_run`/jobs、
不自动安装 Scenario 依赖，不改变用户审批要求。剪辑归 ResolvedTimeline/HyperFrames，
媒体验收归现有 Gate；`runtime_skill_calls = 0`。
