# 剧情镜头的导演排演

在镜头设计、短镜试拍或资产验证转入剧情创作时，把同一份 Shot 交给导演。先确定观众需要看懂什么，
再安排演员反应、画面关系与承接。可以先在本地检验草稿。完整样例和故障注入见
[离线测试](../tests/test_director_preflight.py)。

## 同一份内容走到哪里

| 环节 | 核对内容 | 缺口如何处理 |
| --- | --- | --- |
| [剧情创作](../.agents/skills/drama-authoring/SKILL.md) | 当下的目的、阻力和选择 | 保留原约束，指出哪些是作者的安排 |
| [导演](../.agents/skills/open-video/SKILL.md) | v4 单元的可见变化、视点、入镜与出镜状态 | 给每个切点写出观众需要的新信息，连续动作可保留一镜 |
| [资产](asset-preparation.md) | 身份、状态、前后可见面和机位参考 | 核查输入能控制什么，按需使用现有分镜或 Blender 预演 |
| Canvas 预检 | `shots[].director_control` 对应 `Shot.intent` 草稿 | 先查缺人、对戏、机位矛盾与构图意图 |
| [技术适配](../.agents/skills/seedance-authoring/SKILL.md) | 明确选定版本、模式和参考顺序 | 已选即梦 2.6 标准版或 Flash 时用对应 CLI 指引 |
| prepare | `reference_control.director_control` 和 `performance_control` | 仅按确切编译正文、选定 QA 和实际输入核对 |
| 新请求 | 当前项目和目标镜头的封存证据、审批、编译结果与绑定 | 缺项回到原作者。实际媒体仍须独立验收 |

## 离线检查

在仓库根目录运行。第一条用于新设计的导演覆盖，第二条读取草案，均不接触供应商。

```bash
python .agents/skills/open-video/scripts/validate_director_coverage.py coverage.json
python -m scripts.director_preflight draft.json
```

- 接受 Canvas direction 的 `shots` 或资产序列的 `rows`。按 `composition_order` 读，
  未填时按数组顺序。各行沿用 `occurrence_id`、`shot.character_ids`、`shot.intent`、
  `generation.generation_intent`。确实没有出场人物时显式给空数组。
- 本地检查时可在顶层提供完整 `coverage` 对象及 `assignments`（出镜编号到预期导演单元的映射）。
  按原有 authoring hash 绑定，核对单元、出入状态、机位与切点。无分配表时只可核对内容和单元存在性。
  实际来源须经项目封存。一个项目级来源可以共享，其他镜头私有的凭证不能借用。
- 可选行字段 `draft_expressions` 沿用既有 `RequirementExpressionFields`。草案用
  `native_text_mapping` 将逐人叶子绑定到作者写的正文片段。变更 intent 或删片段会留下路径。
  中文和英文原段均可整段识别，实际提交语言按现有项目要求。编译器不会代写反应。
  离线映射不产生验收声明。缺少正式 QA 时 `acting_acceptance` 保持未评。
- `stage_marks` 是可选的本地排演点。例如 `{"lab":{"post":[0,-1.55,1.2],"lamp":[0,3,1.2]}}`。
  用相机参考的 `axis.space_id` 对齐同一米制世界坐标。针孔投影使用作者提供的透视焦距、
  传感器宽度与完整首尾采样。横坐标从左 0 到右 1，保留画外数值。缺参、不在同一空间、
  点在相机后方均不可推断其成像。标记是固定站位，人物走动须另看走位。
- 退出码 0 表示已检查项未发现结构缺口，1 表示需查看 `design_gaps`，2 表示输入错误。
  `can_submit` 恒为 false。声明不能证明剧情合理、身份相同、遮挡成功、实际视差或自然度。
  该入口无上传、扣费、注册、审批或生成命令。独立外部工具不受项目代码拦截。

## 同框动作核对

对于必须在同一画面读懂的动作，在对应 `shots[]` 或 `rows[]` 行添加可选的 `action_checks`。
未声明时原有工作流不变。示例中的摘要替换为实际文件字节的 SHA-256。

```json
{"action_checks":[{
  "id":"intercept","actors":["xia","ke"],"question":"沉肩后能否同时看到越肩的剑和来箭？",
  "reference_sha256":"单张参考图摘要","must_see":["肩线","剑刃","箭杆"],
  "events":["沉肩","越肩","击杆"]
}]}
```

动作编号在本次排演中唯一，演员须在本镜演员表内。只把确有先后关系的可见事件列入 events。
有意同时发生的动作作为一个事件描述。分镜审查员对照实际选图，在独立的 `points.json` 中填写原图像素坐标，
左上角是 [0,0]。下例对应 1672 × 941 的单帧。给出相对标注文件的位置，使用方向已校正的单张 PNG 或 JPEG。

```json
{"draft_sha256":"草案文件摘要","frames":{
  "intercept":{"path":"03.png","points":{"肩线":[1168,657],"剑刃":[1082,303],"箭杆":[1190,320]}}
}}
```

```bash
.venv/bin/python -B -m scripts.director_preflight draft.json --action-board points.json > rehearsal.json
```

缺少画格、点位缺失或填 null 时，报告在 `action_review.checks[].missing` 列出对象，
并在 `design_gaps` 记录对应动作。越界点、重复编号、未登记演员或摘要不匹配作为输入错误处理。
工具核对版本、点位范围与覆盖，不判断所标像素究竟是什么。原来的 `--alignment` 仍用于机位投影校验。
即使点位齐全，`motion` 仍为 NOT_EVALUATED。生成后按[动作时刻核对](toonflow.md#动作时刻核对)
绑定排演结果与实际视频。试拍对照见[实测记录](record_for_agent/2026-12-26-spatial-action.md)。

## 动态参考和首尾帧对位

按镜头查看 `performance_reference_plan.actor_plans`，逐人核对触发、支撑点和回应。
`video_suggestions` 列出需要连续观看的动作与表演。`dynamic_reference_strategy`
区分机位图、路径、动作、接触、表演、视差与遮挡。单独的运动需求可能指向运镜或人物，
此时先保留 `motion_video`，核对职责再选。候选、作者声明、规划所选、编译绑定分别记账。
草案没有实际素材清单或能力变体时，槽位适配保持未评。
真实编译结果另看[交付核对](canvas-production-harness.md#reference-control-preview)。

有实图和既存局部框时，显式指定对位文件。此步骤使用本地 Pillow 和 NumPy。

```bash
python -m scripts.director_preflight draft.json --alignment alignment.json
```

草案顶层 `native_inputs` 用 `shot`、`role` 和 `sha256` 唯一指认图片，可一并给出
`width` 和 `height`。下例为结构示意，尖括号内容需换成对应文件原始字节的 64 位小写 SHA-256。

```json
{
  "kind": "director-alignment/1",
  "draft_sha256": "<draft.json 摘要>",
  "tolerance_x": 0.03,
  "targets": [{
    "occurrence_id": "B", "role": "first_frame",
    "image": {"path": "reference.png", "sha256": "<参考图摘要>"},
    "template_source": {"path": "source.png", "sha256": "<来源图摘要>"},
    "rois": {"lamp": [590, 29, 645, 115]}
  }]
}
```

文件路径相对对位文件所在目录，不能向上跳转或经过符号链接。使用独立来源的已知纹理，
沿用校正朝向后的来源图像素框，按左、上、右、下排列，右下界不含。框名对应同空间
`stage_marks` 的静点名。根据 `first_frame` 或 `last_frame` 取进度 0 或 1。
模板匹配只估计框中心，重复纹理、出画、弱响应以及无法区分的机位均须保留不确定性。
用生成片首帧反查输入图只能用于事后诊断，不能作为新镜头的独立验证集。

在 `shots.<编号>.reference_alignment` 读取逐点的预期横坐标、匹配横坐标和像素差。
容差由本次排演指定，0.03 表示整幅宽度的 3%。超差为 `FAIL`，缺测为 `NOT_EVALUATED`，
两者均写入 `design_gaps` 并返回 1。数据过期、角色错配或非法路径返回 2。
未指定对位文件的镜头不执行实图检查。`PASS` 仅覆盖列出的横坐标，不能推断实际深度、
柱后露出时机或承重。场景净空和中间过程仍需[白模预演](blender-routing.md)和原片验证。

## 如何看一场双人戏

先看持续动作和画外理由，再把开场、回应、收束横向展开。接物者感到重量时，手肘会不会让一下？
递物者凭什么知道可以松开？视线是在检查支点，还是已经移向下一件事？有意僵持也可以成立。
`REPEATED_VISIBLE_RESPONSE` 和 `SHARED_VISIBLE_RESPONSE` 仅提示表情、视线、呼吸和身体描述完全相同，
不推断情绪，不强制人物动起来。原文何时体现停顿、对手是否看得见触发源，仍需导演复核。

运镜要同时看主体和相机。固定机位允许人和物发生变化。横移可比较不同深度的静态点，
注意平移、原地转动、跟拍和前景物穿行的区别。被跟拍的人可以保持近似居中。
切镜只在共同轴线与端点证据成立时比较，同一条轴反向标记也按实际几何关系判断。
排演完成后核对上一镜的持物者、受力、视线、声音与下一镜开头，确认遮挡没有掩盖动作断裂。

正式预览、预算、许可、状态接续和逐镜声画验收仍走[原有制作流程](canvas-production-harness.md#character-performance-authoring)。

## 离线复核

先从导演稿排演，再对照已有片段。无需提交任务。以下三项分别是原导演 JSON、单镜原始 MP4 和对应观察数据。
在已配置项目 Python、FFprobe 与 FFmpeg 的本地环境运行。

```bash
python -m scripts.director_review draft.json shot.mp4 observations.json
```

逐人看 `director_control.performance.actor_tracks` 的原始触发与表现。
相邻两拍列出表情、视线、呼吸和身体哪些字段变了、哪些沿用原文。
`shared_changes` 提示多名角色至少两项变化的前后措辞均相同。克制、合奏或等待可能是有意的。
若排演稿行内附有 `selected_qa.profile_payload.generation_requirements` 和 `selected_qa.required_requirement_ids`，
`selected_qa_rehearsal` 还会单独检查这些选定规则的逐人覆盖和正文映射。离线草稿不取得正式 QA 身份。
作出新请求时仍须核对 `prepare.reference_control.director_control` 中的实际编译文字及画面职责。

### 观察数据

下面是一个独立的门铃反应示例。将两个占位值替换为原文件字节的 SHA-256，镜头编号使用排演稿的
`occurrence_id`。时间以原片视频流起点为零，单位为秒。保留原始测量方法、来源和不确定性。
同一片段不要通过重填摘要复用其他片段的观察值。

```json
{
  "kind": "director-review/1",
  "occurrence_id": "door",
  "draft_sha256": "<draft file SHA-256>",
  "media_sha256": "<original MP4 SHA-256>",
  "measure_audio": true,
  "timing": {
    "events": {"turn": [1.8, 1.9], "enter": [0.2, 0.3]},
    "audio": {"bell": {"window_s": [1, 2]}},
    "constraints": [
      {"id": "after", "kind": "order", "start": "bell", "end": "turn", "basis": "author"},
      {"id": "once", "kind": "audible_count", "event": "bell", "expected": 1, "basis": "author"},
      {"id": "wait", "kind": "duration", "start": "enter", "end": "turn", "max_s": 2, "basis": "review"}
    ]
  }
}
```

- `events` 的两个数表示同一个时刻可能落入的闭区间。按上下界计算先后和时差。区间重叠或未知时保留未评。
  `basis=author` 表示原作要求，`review` 表示排查假设。不要把“一拍”换成通用于每个镜头的硬时限。
- `measure_audio=true` 仅适用于不超过 120 秒、单音轨的本地片段。
  从单声道 24 kHz 解码采样中按 10 毫秒计算一阶差分能量，筛选高于或等于 −40 dB、局部突出至少 8 dB、
  间隔至少 80 毫秒的候选峰。指定事件窗口过滤候选。轻声、对白、混响和连续噪声可能造成漏检或误报。
  也可以关闭自动量测并提供已有的 `transients_s`。只有已有独立听辨证据时才填写该事件的 `heard_s`，
  未听辨时省略。技术峰值不判定实际可听次数、声音语义或听者反应。
- `camera` 可替代或补充 `timing`。指定固定近远点名 `static_near`、`static_far` 和测量所需的
  `min_points`、`max_error_px`、`tolerance_px`。按时间递增传入 `traces`，各样本如
  `{"t":1.2,"rail":{"points":15,"median_dx":-34,"med_error":1.1},"lamp":{"points":18,"median_dx":-13,"med_error":0.8}}`。
  坐标相对同一原片起幅，右正左负。保留遮挡时的空样本。至少两次同帧配对后才检验深度分离和回摆。
  机位类型、方向、锁定和镜头参数取自导演稿。仅处理一个有平移采样、朝向固定、镜头参数恒定的侧移段。
  跟拍、摇镜和缺证时不猜测。二维特征位移不验证真实三维轨迹或遮挡期间的行为。
- 返回码 0 表示指定检查未提出复核项，1 表示存在提示、设计缺口或证据不足，2 表示输入、身份或解码错误。
  报告绑定稿件、原片和观察文件的摘要。观察值由证据提供者负责，摘要不证明测量内容真实。
  `actual_quality` 始终未评，`can_submit` 始终为假。沿用逐镜 video-analysis 和正式验收规则。
