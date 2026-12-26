# Shot Reference Planning

## Ownership And Data Flow

Director 在既有 `generation.generation_intent.reference_planning` 中声明组合特征、视觉事件和参考职责。该字段随 `ProviderNeutralGenerationIntentProjection`、`VideoPlanningRequest`、neutral requirement 的既有 hashes 封存；不会新建 Production artifact 或 mutable lifecycle。历史数据重开、读取与 replay 不变，缺该字段时读取给出明确标注 `legacy_advisory` 的建议。

**新生成的声明义务（`reference_authoring.py`）。** 在 `GenerationDecisionExecutionBinding.create`（fresh creation，排在既有表演／commercial／Seedance 表达检查之后，保留原错误优先级；`GenerationFeedbackOrchestrator.prepare` 经此创建）检查，不在历史读取运行：缺 `reference_planning` 阻断；机位非 `locked` 时至少一个 `composition` event，用 `visual_state/purpose` 说明移动让观众看见什么（编译器随后要求其进入实际 prompt）；导演证据按领域分开：剧情须有 `director_coverage={coverage_hash, unit_id}`，执行绑定必须供给当前 Project，否则 fail closed；该 hash 必须是 Project／Shot provenance 中封存的 content-addressed authoring input，bytes 经 `director_coverage.py` 结构校验并含该 unit；电商（`commercial_execution_class` 或 commercial binding）的导演层是 AdCreativePlan，执行绑定创建时须有含 `ad_creative_plan_hash` 的 commercial binding（由既有 commercial owners 核对计划），不得挂剧情 coverage。共享的 `reference_planning` 与机位 composition 义务两个领域都适用。程序只核对声明存在与证据一致，不判断镜头类型、参考数量、白模取舍或移动是否有戏；这些仍归 Director Skill。剧情另须 `preview_approval={approval_hash}`：用户已看过的预览（`user-preview-approval/1`：`coverage_hash`、`unit_ids`、`preview_artifacts[{path, sha256, role}]`、`user_quote` 用户原话）同样以 content-addressed authoring input 封存在 Project／Shot provenance，并须绑定同一 coverage 与本 unit；执行绑定从最终 `ResolvedVideoGenerationRequest.image_bindings` 与 `media_bindings` 核对每项 `asset_sha256` 都在已认可 `preview_artifacts` 的 SHA 集合中，包含首尾帧；未选入模型的预览可以保留。程序只核对证据结构、封存与输入一致，不能证明原话真实、也不评判预览，伪造或改写用户原话属违规。所有领域另有身份义务：以 `requirement.target_shot.character_ids` 联合 `performance_intent.character_directions` 中 `visibility=visible` 的人物为准，Shot 角色仅在有明确 `offscreen` 与非空 `offscreen_reason` 时例外；其余人物必须列入 `identity_continuity.character_ids` 或有 `priority=required`、`role=identity` 且 `owner_id` 为该人物的 anchor（Planner 随之要求身份参考）；确不做身份参考时，Director 须在 `identity_waivers` 写明 `{character_id, reason}`，不得悄悄移出身份延续。Canvas 项目经 `direction.director_coverages` 与 `direction.preview_approvals` 封存；非 Canvas 项目用 `reference_authoring.director_coverage_authoring_input()` 取得 artifact，随生成 Shot 的修订一起经 `ProductionStateCommitter` 提交，并把该引用写入 Shot `source_provenance`。Runtime 只做结构校验，不核对 coverage 由哪个 Skill 产出（作者检查只在 open-video 入口脚本）；有结构化 `primary_camera_motion`（v4 必填）时以它判断是否运动；v1–v3 requirement 不能携带该字段，此时 `camera_intent.movement` 除精确的 `unspecified`／`locked`／`locked-off`（编译器已认可的静止 token）外一律视为可能运动，同样须声明 composition event。门禁只做精确 token 比较，不解析自由文本含义。M0／source qualification 等资格试验链经 `_QualificationExecutionBinding` 生成，验证的是连续性机制本身，不受本门禁约束；其产物不得作为作品镜头交付属 advisory 约束，目前没有 Harness 检查保证。

```mermaid
flowchart LR
  D[Director / GenerationIntent] --> P[VideoPlanner + Reference Rules]
  R[Canonical Registry / Asset Readiness] --> P
  P --> N[ProviderNeutralVideoRequirement]
  N --> C[Existing Router / Capability Variant]
  C --> A[Selected Adapter / Native Compiler]
  A --> Q[Existing Shot QA / Diagnosis]
  Q --> F[Evidence-scoped strategy advice]
  F --> D
```

Storyboard 继续拥有真实 Shot 顺序；`segment_ids` 只是一个生成单元内部的导演结构说明，不创建 Shot，不改 Storyboard 或 ResolvedTimeline。每次生成前的 authoring/selection freshness、预算、permit、egress、exact bytes 和唯一 committer 均沿原链。

## Semantic Inputs

`facets` 是可组合的正交特征：稳定、缓慢/复杂运镜、对白、情绪变化、多人调度、遮挡、高速动作、接触时序、连续物理因果、变形、消失、环境变化、产品准确性/旋转、精确图形、身份及空间准确性。类型来自 `ShotFacet`，扩展需同步规则和行为测试，不能用作品名或任意 Shot 名字作条件。

现有 typed camera、identity、scene、dialogue、performance beats 也会参与推导。各维度独立检查覆盖：表演事件不能替代空间走位事件，构图事件不能掩盖情绪节点缺失。自由文本不靠关键词猜分类；Director 负责把明确创作意图表达为结构化事实。缺失动作阶段或视觉状态时报告需求，不编造细节。

`events` 数组本身表示相对顺序；`phase=start/interior/end`、可选 `after_event_ids` 和可选 `at_seconds` 进一步约束。时间为空时保持为空；显式秒数不能逆序、非有限或超出当前 Shot。`control` 的职责是：

| Control | Use |
| --- | --- |
| `review_only` | 规划/审查关键状态，不要求上传该图；该事件的创作内容仍须在生成文本中表达 |
| `model_guidance` | 明确选图作为视觉引导，不声称精确时间绑定 |
| `endpoint` | 起/止帧控制；实际 variant 必须支持对应 role |
| `exact_time` | 要求严格时间绑定；当前 capability schema 无该能力，明确阻断 |

无固定图片上限或时间密度公式。稳定镜头可以零关键帧；缓慢运镜优先有差异的起止构图；情绪按可见角色的表演节点；走位保留空间/遮挡事件；变形/消失要求起止状态。接触、高速、物理因果、复杂运镜按下述组合风险决策，不再由单标签强制视频。只合并相邻、等价、非 required 且不被因果边依赖的 review 状态。

## Compositional Motion And Whitebox Decisions

`shot-reference-rules/2` 在同一 `ShotReferencePlan` 输出 motion 等级、理由与白模决策。
新增 `sustained_contact` 表达持续接触，`support_transfer` 表达承重/支撑关系转换；不能把普通触碰或改变姿势都标成这两项。
Director 的 `motion_reference_policy=required` 可声明确有必要的连续控制；默认 `auto` 序列化省略，保留原 intent hash 形状。

| Level | Combination | Consequence |
| --- | --- | --- |
| `none` | 稳定对白、单独触碰、静态状态变化 | 复用锚点、审查实际状态；不新增 motion duty，不做白模前置 |
| `recommended` | 单独高速、物理或复杂运镜；普通接触→受力但无其他耦合风险；显式选择的可选视频 | 可比较视频与静态方案；未选视频不阻断，选后仍严格核对 bytes/职责/Provider |
| `previs_priority` | 复杂摄影叠加空间/人物调度；持续受力或支撑转换叠加物理风险 | 优先审查可复用运动素材；没有时评估最小连续预演，建议本身不阻断 |
| `required` | 持续接触与支撑转换组合；接触→受力/碰撞因果链叠加高速或多人遮挡；Director 明确 required | 缺 motion reference 或所选模式不能承载时阻断，交回既有 Director/Provider Selection；不自动拆镜或换 Provider |

因果链按 `after_event_ids` 的传递关系检查，不只看直接相邻事件；画面状态数量仍由 `events` 决定。
这是确定性规划策略，不是经实验标定的模型质量评分。没有声明的事实不从自由文本猜测；复杂动作必须由 Director 表达实际关系。

`whitebox_decision=not_needed` 表示当前没有足以支持新增几何制作的组合约束；`optional_static` 表示静态布局/姿态/产品视角可能足够；
`reuse_motion_first` 表示先核对现成素材的动作、轴线、接触、摄影及源速度，缺适用素材时才制作可编辑 proxy 和连续 playblast。
选中素材不代表通过运动 QA，报告 `reuse_quality=NOT_EVALUATED`，必须回看 exact source。白模始终是备选控制手段，并非唯一 motion 来源。

## Reference Tradeoffs By Control Goal

下表为可组合的 Director 选择依据，不能单行变成强制规则。制作成本是相对工作量，不是 Provider 报价。

| Goal | Minimum Useful Reference | Higher Control And Cost | Failure Boundary |
| --- | --- | --- | --- |
| 身份/画风 | 复用各人物独立 identity，必要时 scoped style/lighting | 缺可见细节时补对应角度或特写，低至中成本 | 身份图不能保证表演；风格图不得带入另一角色/背景 |
| 对白/情绪 | 现有身份/场景和可观察表演节点，长对白可零新增图 | 只为难判断的情绪转折补审看图 | 口型、声音、自然反应须动态验收；不可一节点强制一图片 |
| 姿态/人体动作 | 入口、关键姿态、出口中真正不同的状态 | 连续复杂协调才评估 motion/previs，中至高成本 | 关键姿态不保证中间关节轨迹 |
| 多人走位/遮挡 | 定位布局、出入口和遮挡变化的少量状态 | 人物与摄影同时移动时优先空间预演 | 屏幕左右随反打可变，物理朝向和相对位置不可混淆 |
| 手/道具/受力 | 简单触碰可不补图；接触点不清才补状态 | 持续接触、承重转换叠加遮挡/高速时连续动作参考 | 首尾图不能证明抓住→受力→释放因果 |
| 高速/追逐/跌落 | 先确认实际起落点/路径和动作设计 | 高速接触碰撞链用合适视频，缺素材才做预演 | 单个高速标签不强制视频；模型仍可能慢动作或穿透 |
| 摄影/跟拍/环绕 | 已有构图锚点；需要时明确不同起止构图 | 摄影和主体调度耦合时连续 camera guide | 普通环绕不自动需要白模；不把端点等同完整摄影路径 |
| 消失/替代/变形 | 审看前后状态，必要时中间因果状态 | 只有过程轨迹重要时增加连续参考 | 有意变化不判成漂移；没有原生时间绑定就明确限制 |
| 产品/材质/旋转 | 复用 approved product/首帧，补真正未见的结构 | 已有合格3D优先复用；精确旋转可交受控动画 | 白模不含真实材质；产品结构/比例仍须 exact 输出核对 |
| 精确文字/图形 | 交现有 CompositionSpec/HyperFrames | 仅生成需要的背景/画面，图形独立后期 | 不要求视频模型重画字幕、Logo；后期交接仍由现有 owner 完成 |

20秒的复杂动作可有多个因果审看状态加一段 motion，而30秒稳定对白仍可零新增图片。二者都须先匹配所选渠道时长，不能把例子变成每秒配图公式。

## Reference Duties And Selection

| Logical role | Responsibility | Execution binding |
| --- | --- | --- |
| `identity` | 持久角色外观 | 当前 Character owner 的 identity reference |
| `product_object` | 商品/物体形状、结构、材质 | 显式 image reference，或当前商业需求已审批的 canonical first frame；不新增第二张商品图 |
| `scene_environment` | 环境与空间连续性 | 当前 Scene 的 reference |
| `style_lighting` | 画风、材质、光照 | 显式 scoped image reference |
| `composition` | 构图、摄影角度、主体布局 | 显式 scoped image reference |
| `temporal_keyframe` | Shot 内视觉状态 | review、reference 或 first/last frame |
| `action_pose` | 动作姿态与关键接触状态 | 静态姿态只辅助视觉锚定，不能取代 motion |
| `camera_view` | 单镜的角度、景别、透视和主体布局 | `auto:camera:view`，仅审看或显式选取参考图 |
| `camera_path` | 相机位置与朝向随镜头的变化 | `auto:camera:path`，仅审看或显式选取参考视频 |
| `motion_camera_video` | 连续运动。另有摄影路径时专管主体动作 | `auto:motion` 沿用 `video_reference`，必须明确分配用途 |
| `physical_previsualization` | 3D/白模/物理预演准备需求 | preparation 建议；制作后仍经既有视频导入与 reference 链 |
| `postproduction_graphics` | 精确文字、Logo、图形动画 | 交现有 CompositionSpec/HyperFrames owner |

逻辑职责不扩充 Registry 的资产类型或 Provider 原生角色。`anchors` 明确持久参考的 `anchor_id/role/purpose/owner_id/priority`；`selections` 将 `need_id` 映射到 `asset_id`，实际 SHA/owner/revision/bytes 从既有来源校验。

身份和场景若只有一个匹配 canonical owner 的候选可自动选择；同 owner 有多个候选时要求明确选择。额外可用图片不会自动填满 Provider 容量。Video 素材存在本身不证明适合控制当前动作，motion duty 需要显式选择。静态图 MIME、角色不可能满足 motion need；不同独立角色复用同一图片字节会报告冲突。普通 semantic roles/media selection 仍受到原验证限制，explicit media IDs 不被静默丢弃。

## Shot Camera References

先确定相机站在哪里、构图中哪些关系要保持，再确定相机和主体各自怎么动。比如邮车的正交侧视图能核对轮距，贴地透视要检查前后轮大小和接地线，跟拍轨迹还要观察相机相对车身的位移。三项可以来自不同素材。

在 `generation_intent.reference_planning.camera_references` 中，每个连续 Shot 放一项。单次多段规划按 `segment_ids` 顺序逐段填写 `segment_id`，职责 ID 追加 `:<segment_id>`。漏段、重复和错序会拒绝。现有多镜原生控制限制继续生效。未填写此字段的旧意图保持原序列化和哈希。已声明相机运动、摄影轴线或空间风险但没有机位参考时，报告会提示检查视角或路径，不追加上传。

以下是单镜的 `generation_intent` 片段。素材 ID 用于演示。实际媒体沿用当前 Registry、版本选择、预览许可和路由限制。

```json
{
  "axis_continuity": {"crossing_policy": "forbid"},
  "reference_planning": {
    "camera_references": [{
      "view": {"purpose": "从车身近侧低机位同时看见三轮和接地线", "control": "required"},
      "path": {"purpose": "相机向车侧后方落下，露出车尾", "control": "preferred"},
      "axis": {"space_id": "road-a", "start_m": [0, 0], "end_m": [-1, 0]},
      "poses": [{
        "progress": 0,
        "position_m": [1, -6, 1],
        "forward": [0, 1, 0],
        "up": [0, 0, 1],
        "lens": {"projection": "perspective", "focal_length_mm": 35, "sensor_width_mm": 36}
      }]
    }],
    "events": [{"event_id": "rear-visible", "kind": "composition", "phase": "end",
                "visual_state": "车尾与车顶同框", "purpose": "看清尾门上的编号"}],
    "selections": [{"need_id": "auto:camera:view", "asset_id": "low-angle"},
                   {"need_id": "auto:camera:path", "asset_id": "tracking-guide"}]
  }
}
```

- `view` 描述机位和画面关系，`path` 可省略。默认 `review_only` 只要求在导演文字表达，禁止把这项作为送模选材。`preferred` 可以不选，`required` 缺指定媒体时阻断。机位图不占时间关键帧，运镜视频不能用静帧代替。路径需要同段 `composition` 事件说明运动揭示什么。
- `camera_endpoint`、`primary_camera_motion`、`axis_continuity` 仍表达镜头要求。机位素材在 `GenerationInputControl.references` 使用 `purpose=camera`，`scope_text` 与相应 `purpose` 一致，并在最终文字中保留。编译检查实际素材 ID、SHA、语义角色和作用范围。只给 `auto:camera:path` 选片不能满足单独要求的 `auto:motion`。两者有意共用时分别选择同一 ID 并分别声明摄影和动作职责，物理输入只保留一次。
- `poses` 可空。它记录参考本身的采样，`progress` 为从 0 到 1 严格递增的相对进度，不绑定输出秒数。坐标为米，Z 向上，`forward` 和 `up` 是正交单位向量。透视镜头填写毫米焦距，正交镜头用 `{"projection":"orthographic","scale_m":10.25}`。不得从一张图猜出整段轨迹。
- `reference_plan_report` 的 `camera_reference` 展示相机平移、旋转、光学参数变化、轴侧与冲突。锁位置、锁朝向与明确的 `locked` 会核对采样。对明确的 `truck_left` 或 `truck_right`，若包含起止采样，则在初始机位右轴上检查是否实际到达声明方向。往返轨迹可在中途到达。无横向位移或仅反向时给出 `CAMERA_TRUCK_DIRECTION_CONFLICT`。不完整采样不据此判断成片横移。轴侧取有向动作线与相机位置的二维叉积，同镜出现两侧且 `crossing_policy=forbid` 时阻断。左、右指世界中动作线的两侧。落在轴上单列 `on_axis`。缺坐标时保留 `NOT_EVALUATED`。
- Canvas 只读预检的 `camera_cuts` 按剪辑顺序比较相邻镜头，必须有同一 `space_id`、共线的动作轴、前镜末采样和后镜首采样。切点冲突供审看，不能据此签发成片连续性结论。三维采样不会作为模型原生相机矩阵发送。
- 从旧 Blender 工程读取可用 `blender -b --factory-startup --disable-autoexec input.blend -S Scene --python-exit-code 1 -P scripts/blender_camera_samples.py -- --frames 1 12 24 --subject Car`。脚本只向标准输出写 `CAMERA_SAMPLES=` 开头的测量值，不渲染、不保存工程。主体原点单独返回。无单位场景标注 `scale_assumed`，须先确认比例。稀疏采样只说明采样点，轴线检查宜读取完整帧段。

## Subject View Coverage

绕拍、物体转动或者俯仰变化可能让主图里看不到的面进入画面。先让白模给出相机和主体轨迹，再为同一个主体选一张或多张能交代这些面的美术图。空景仍用 `scene_environment`，声音仍用 `audio_need`。运镜、动作、主体外观的职责分开核对。白模视频本身不能补齐外观。

下例是一段可以直接代入 `reference_planning` 的缺图示例，摘要为演示值。主体朝向世界 +X，近侧为主体的右侧，第二个采样点会露出背面。

```json
{
  "anchors": [{"anchor_id": "body", "role": "product_object", "purpose": "车头和右侧的外观"}],
  "selections": [{
    "need_id": "body", "asset_id": "vehicle-front",
    "subject_view": {
      "subject_anchor_id": "body",
      "asset_sha256": "1111111111111111111111111111111111111111111111111111111111111111",
      "faces": ["front", "right"]
    }
  }],
  "camera_references": [{
    "view": {"purpose": "从车头一侧移动到车尾一侧"},
    "poses": [
      {"progress": 0, "position_m": [3,-4,1], "forward": [-0.6,0.8,0], "up": [0,0,1],
       "lens": {"projection":"perspective","focal_length_mm":42}},
      {"progress": 1, "position_m": [-3,-4,1], "forward": [0.6,0.8,0], "up": [0,0,1],
       "lens": {"projection":"perspective","focal_length_mm":42}}
    ],
    "subjects": [{
      "anchor_id": "body",
      "poses": [
        {"progress": 0, "center_m": [0,0,1], "forward": [1,0,0], "up": [0,0,1], "half_extents_m": [1,0.5,1]},
        {"progress": 1, "center_m": [0,0,1], "forward": [1,0,0], "up": [0,0,1], "half_extents_m": [1,0.5,1]}
      ]
    }]
  }]
}
```

1. **测量**。在已有 Blender 读取命令中加入 `--subject Car --subject-front=-X --subject-up=+Z`，按资产本地轴指定正面和顶部。读取脚本会对主体与子物体可渲染几何的包围盒取并集，额外输出 `subject_poses`。把它放到相应的 `subjects[].poses`，相机样本放入同段 `poses`。多主体分别测量，同一段进度序列必须一一相同。检查单位、层级、无关子物体和约束。每个主体的锚点使用 `identity` 或 `product_object`。
2. **自动选图**。用[资产准备脚本](asset-preparation.md)读取 Blender 渲染记录或把单张原图交给本机视觉模型。可直接传入采样文件。脚本自动填入主体、图片摘要、可见面和观察依据，补图保留锚点角色和 owner。方向相对主体，左向量为上方向叉乘前方向。半尺寸以米为单位，依次沿前、左、上。历史多视图声明仍可读取。
3. **处理缺图**。上述示例给出 `MISSING_SUBJECT_VIEW:shot:body:rear`。向同一主体候选集加入真实后侧图后重跑。编译时为产品图声明 `appearance`，人物图可用 `identity` 或 `appearance`，作用范围对应各自的锚点文字。素材、版本、预览许可与容量继续走原流程。换图后重新识别和核对摘要。
4. **核对报告**。`camera_reference.observations[].subject_view_coverage` 逐段给出缺面、首次与末次观测、样本数，以及法线最正对观察方向的参考进度。`image_preparation.missing_subject_views` 列出补图建议。多个缺面可由一张图满足，不能据此直接累计出图数量。进度只供参考采样定位。没有检查两个采样点之间的运动。

几何检查只针对主动声明的 `subjects`。每个主体取同一世界坐标中的有向包围盒。透视相机越过对应外平面时该面可能露出，正交相机按平行视线方向判定。运动至少需要首尾采样，应尽量逐帧提供。少采样、主体在相机后或透视相机在盒内等不确定情况返回 `SUBJECT_VIEW_NOT_EVALUATED` 并阻断已声明的检查。没有主体轨迹的旧镜头保留原序列化和执行语义。

规划草稿仅核对声明。Canvas 按本镜实际引用的已登记图片核对摘要，Planner 和 Router 再用选中的合格素材核对，缺失或换版不符会出现 `SUBJECT_VIEW_UNBOUND`。这套检查无法判断面标签是否正确、遮挡、画框裁切、反射、变形或成片的编号是否清晰。仍须检查预览和最终视频。

## Director Example

以下为既有 Canvas Director row 中 `generation` 的局部内容；其他必需的 output/audio/quality/Shot 字段仍由原合同定义。所有 asset IDs 必须已经通过 Registry 导入与当前 owner 验证。

```json
{
  "references": [{"role": "existing_video", "asset_id": "action-guide"}],
  "generation_intent": {
    "subject_action": {"progression": "先握紧扶手，再由扶手带动身体，最后稳定站立"},
    "reference_planning": {
      "facets": ["contact_timing", "continuous_physics"],
      "structure": "continuous",
      "events": [
        {"event_id": "grip", "kind": "contact", "phase": "start", "visual_state": "手握紧扶手，双脚着地", "purpose": "先建立接触"},
        {"event_id": "lift", "kind": "force", "visual_state": "扶手带动身体上移", "purpose": "受力发生在握紧之后", "after_event_ids": ["grip"]},
        {"event_id": "settle", "kind": "composition", "phase": "end", "visual_state": "身体稳定站立", "purpose": "保留完整动作反应", "after_event_ids": ["lift"]}
      ],
      "selections": [{"need_id": "auto:motion", "asset_id": "action-guide"}]
    }
  }
}
```

此例规划三个审查状态和一项显式选择的可选连续 motion duty，但执行只选一个视频；不会强制绘制或上传三张图。需要硬性连续控制时由实际组合风险或 `motion_reference_policy=required` 声明。现有 adapter 的 native text 必须表达事件 `visual_state/purpose`；编译器拒绝遗漏。参考素材只是 guidance，真实接触顺序仍需 exact MP4 的逐 Shot Gate 验证。

## Execution And Unsupported Controls

`VideoPlanner.plan(...).reference_plan` 提供派生报告；`canvas_reference_preflight()` 在素材准备阶段显示需求；`prepared_generation_report()` 显示已选素材、实际 variant、execution gaps 和未验证质量。报告不会写状态，也不是 acceptance receipt。

`image_preparation` 区分 `review_only_state_ids`、model-image duties 与尚未绑定的 duty。`new_image_count_if_no_reuse` 是无法复用时逐职责准备候选的条件数量，不是自动制图指令；可兼容的共享锚点会减少数量，无法从文字确定的 review state 不默认新增图片。
`minimum_viable_plan` 列出必须满足的输入；`higher_control_plan` 保留可选控制；各自的 `need_ids` 回指唯一 needs 清单中的职责与风险。
`planned_model_inputs` 是 neutral requirement 中已准备的素材，`actual_model_inputs` 仅在 exact compiled request 存在时显示真实 binding，否则 `NOT_EVALUATED`。
selected capability 直接投影现有 variant，不维护第二张能力表；selected profile/model/mode/channel 和 native 参数仍见同一 prepared report 的 `selected_route/references/native_parameters/router_assessments`。

新声明会实际改变 Planner 选图、生成 mode、BLOCKED 结果和 requirement。Router 用已有 `VideoCapabilityVariant` 的模式、image roles、media support、数量及 cardinality 规则判断，不使用第二能力注册表；compiler 再检查语义执行条件与 native 表达。没有匹配能力时没有降级成功。

当前未声明中间帧时间绑定或 native 多镜头切换能力，因此这些控制停在明确能力缺口。`multi_shot` 保留完整内部事件与镜头段结构，不能冒充已执行切镜；由 Director 判断采用现有多个 Storyboard Shots 或更合适的能力。continuous 不因时长或失败自动拆开。

精确图形会生成 `COMPOSITION_HANDOFF_REQUIRED` 并阻断该 raw-video requirement。上层须通过现有 Production responsibility/strategy owner 分配背景生成与图形合成任务；本层不擅自生成 CompositionSpec、不创建合成完成证明，也不把文字精度需求交给视频模型。相同边界适用于需要 3D 资产的新准备工作。

## QA Feedback And Compatibility

既有 diagnosis 的 failed requirement IDs、intent paths、rubric、source evidence 决定建议。先对照 exact 视频/QA 区间、参考 bytes、actual native roles/order 和 prompt，再区分参考不足、参考属性冲突、模型/模式能力、文字遗漏、动作/导演设计、剪辑源时序。身份漂移指向 identity anchor，表演失败指向表演节点，动作/时间失败评估连续视频/预演，空间失败检查 blocking；不把这些候选建议当作已证实根因。保留 passing requirements，一次修正可归因变量，不默认加图。`unknown_outcome` 只提示 canonical recovery，缺证只补证。建议不是 retry permit，也不自动改 prompt、rubric、素材或历史。

新字段缺省时序列化省略，旧 request/projection/requirement hashes 与 legacy v2 Planner 不变；显式新声明参与原 seals，修改事件使旧 plan 过期。没有自动迁移历史数据。静态图及 image-motion 的既有最终视觉素材继续由原策略选择，不能因无新增参考需求而被过滤；多角色身份按每个 canonical owner 分别满足。

## Verification Boundary

`tests/test_reference_planning.py` 覆盖组合语义、数量、时序、职责、选择、历史兼容和失败建议；`tests/test_reference_planning_integration.py` 经过真实 Canvas authoring、ProductionStateCommitter、loader、Planner、readiness、Router 和 compiler，使用 fake Provider，检查不发生 submit/fetch。

工程测试只证明上述确定性行为。电影、电视剧、漫剧、广告、产品展示和片头共享规则维度，不以某个模型、作品、单镜或已有失败命名规则。没有真实生成实验，模型最终画面、物理因果和人工观看验收均为 `NOT_EVALUATED`。

## Reference Package Before Preview（2026-10-30）

“不为填满上限追加图片”不等于“越少越好”。每个新创作镜头在预览前先按实际事件准备参考包，再选进模型输入：

- 每个可见表演者一份身份参考（多角度），由 `scenario-identity-library` 准备；只出现一次的人物同样需要，除非其不可辨认（背影、剪影）且 Director 在 `identity_waivers` 写明理由。所有领域豁免的 `character_id` 必须同时列入用户认可并封存的 preview payload `identity_waivers`，不能重复或与 `identity_continuity.character_ids` 矛盾。
- 每个决定性时刻一张关键帧：起态、改变发生、人物反应、终态；由 `scenario-seedance-storyboard` 准备。异常或剧情转折必须在镜头内发生并有人看见、有反应，旁白不能代替画面证据。
- 证据所依赖的道具细节、环境的关键角度，以及项目已有认可片段时的风格帧（色调、质感、人物比例）。
- 选入模型的数量按所选模式与能力决定；未选入的图仍作为预览与审看依据。

这套关键帧同时就是交给用户的预览；用户认可后封存 `preview_approval`，同一批图进入生成。身份义务只认可 `required` identity anchor；已有 `identity_continuity` 不能被 `preferred` anchor 降级。程序不判断参考包是否充分或好看。

对需要明显换景别或换机位的 `multi_shot` 切镜，**不要默认把上一镜实片末帧作为下一镜构图锚点传入**，否则模型容易锁死原机位和人物占比形成跳切；改用身份与场景母图配合独立视角关键帧。同时在封存 `preview_approval` 前，须检查关键帧中的物理尺度、安装高差与手部可达性（如避免让站立人物触及高处门顶屏），并在切点上确保触发事件先于人物反应。

当前确定性检查的边界：可见身份义务只读取 `performance_intent.character_directions` 中的 visible 声明；封存核验只在执行绑定收到 `source_project` 时运行；preview artifact 的 path/hash 尚未与最终选入 Provider 的资产逐一交叉核验。作者仍须遵守上述完整流程，不能把这些缺口视为免预览、换图或隐藏人物的许可。真实付费生成与人工验收不由离线测试证明。

身份豁免须同时列入用户认可的预览证据 `identity_waivers`；只有 `priority=required` 的身份 anchor 才算已声明的身份参考（2026-10-30 独立审查）。

## Fresh Execution Evidence Boundary

上述三項缺口已收緊於 fresh execution binding。沒有 `target_shot` 的輕量 authoring caller 僅核對 visible 聲明；真實 binding 使用 typed requirement。編譯前可做結構預檢，不能代替執行綁定的 Project 與 exact SHA 核驗。電商仍由 AdCreativePlan 擁有導演證據；使用身份豁免時亦須提供 Project 與封存的預覽認可。歷史重開不追溯套用新門禁。這些檢查不證明使用者原話真實、參考充分或創作品質。

## Read-only Jimeng reference candidates

剧情多图镜头可在正式执行前调用 `CanvasProductionService.prepare_candidate(limits=...)` 或
`JimengRuntime.prepare_candidate()`。两者使用 `GenerationFeedbackOrchestrator.prepare_candidate`，
与正式 `prepare` 共用当前项目、历史、Router、表演校验、成稿编译与解析。
候选不持有 Provider 或执行绑定，`prepared_generation_report(candidate)["reference_control"]`
中 `candidate.submission` 为 `NOT_SUBMITTED`，`candidate.executable` 为假。
路由未选、编译拒绝、用户认可、派发核验及画面质量各自保留未核状态。候选不会降低资格要求，
不会为连续性调用自定义交接准备器。正式路径重新读取项目，创建绑定时仍要求原有预览认可。

`canvas_reference_preflight` 给出创作顺序和素材归属，`reference_strategy_report` 给出职责与选择。
即梦 `references[].native_index` 从 0 开始，图片、音频、视频顺序与适配器和派发核对共用
`jimeng_ordered_bindings`。`markers` 逐次记录原文、Unicode 字符偏移及来源。
无作者文本证据时来源未核。多媒体可以检查槽位和标记，离线图像对照只接受纯图片。
`compare_jimeng_references` 对照给定的预检、已解析请求、派发材料和字节快照。
缺整份证据时保持未核，已知错位或缺项时报告具体槽位与差异。对照结果不提供支付或执行权限。

在保留《界蚀》S13 首拍项目的本机，以下入口只向标准输出写入结果，HTML 内含四张原图。
输出含创作内容，应保存在本地项目数据目录之外。CI 使用独立脱敏样例，不依赖历史目录。

```bash
.venv/bin/python -B -m scripts.jimeng_reference_replay --format json
.venv/bin/python -B -m scripts.jimeng_reference_replay --format html
.venv/bin/python -m pytest -q tests/test_jimeng_reference_preview.py tests/test_jimeng_unapproved_candidate.py
```

## 即梦剧情参考图的封存核对

首批只覆盖显式选择的 Canvas 剧情镜头、即梦多图模式及静态图。保留旧版读取与原有资格限制。
在该镜头的导演行声明 `preview_contract: user-preview-approval/2`。作者入口把项目、镜头和规则独立
封存为 `required-preview-contract/1`，后继修订继续保留。改名、移除声明、切换旧审批或转到另一模型
不能让受控镜头继续执行。拆分出的子镜若不能精确重建原有证据则停。停用时停止新增声明，已声明的
范围仍然核对。未选路线、混排媒体和缺少身份归属时不能用该入口签认。

1. 先按原作者入口登记，调用 `CanvasProductionService.reference_preview(limits=...)` 或
   `JimengRuntime.reference_preview()`。用 `display_snapshots(project, preview)` 获取核验后的
   原图字节，`scripts.jimeng_replay_board.render_candidate_board(preview, displayed)` 离线展示。
   操作端 `scripts.canvas_production` 也支持 `reference_preview` 返回 JSON、`reference_board`
   在标准输出返回 HTML，使用原有运行配置和 limits。Console 只查看已存在的镜头和请求，
   不创建候选、审批或执行。创作栏的登记图和请求栏的原生槽位不能互相推断。
2. 补充图放在导演行的 `preview_context` 数组。每项均需 `asset_id, sha256, stage, purpose, position`。
   `preparation` 允许与提交图共用原图，`review_only` 和 `not_selected` 不能与提交内容重合。
   无此项时上下文未核。职责和动作阶段来自作者的锚点和事件。已知穿帮应由导演先修正。
3. 用户明确认可后才可调用 `preview_approval.approval_from_preview(preview, displayed=..., user_quote=...)`。
   同一次展示的完整有序原图和用户原话都不可缺。不要重读可变文件充作当时所见，也不要代填认可。
   候选、双栏对照、认可与正式重编都核对原图能否完整解码。仅支持静态 PNG、JPEG 和 WebP。
   补充图同样要能打开。原生槽位的格式、尺寸或文件长度与请求不符时，停在首个错误位置。
   返回值放入原 `direction.preview_approvals`，按 `preview_approval_authoring_input` 的摘要填写
   `generation.generation_intent.reference_planning.preview_approval.approval_hash`。使用原 `revise`
   入口并按当前完整意图更新 QA 文案映射。这个步骤会更新项目和完整执行身份。仅加入认可引用不改变
   镜头创作版本与上游预览内容。最后一份测试演练见 `tests/test_jimeng_preview_content.py`。
4. 正式准备重编并逐项比较。内容摘要包括分镜单元、镜头版本、意图、归属和职责、展示清单、
   模型和配置版本、编译器、有效参数、完整正文与标记。此成稿路径没有模板。报价、签名链接、
   回执、认可原话和下游摘要不在内容摘要里。审批证据本身仍绑定原话。路径只用 Registry 的相对原图路径。
5. 唯一写入器保存后重开请求与决策。授权前核对本次尝试、模型、目的地、金额、币种和外发清单，
   锁内重开并验证资格、预算、时效及一次性许可。两种传输都先完整核验素材，再上传同一批不可变字节。
   上传后才产生的存储标识和 CLI 标记仍由适配器核对。按原有已知无效果或未知结果分支处理失败。
6. `JimengRuntime.compare_dispatch(attempt_id=...)` 用已保存的严格单元、请求、付费预览、
   派发与回执只读比对，未提交或无结果保持未核。正式读取器拒绝损坏的项目时，先按原机制恢复。
   Console 在锁定快照和新版封存证据可核时复用相同判定，只展示派发素材是否一致。
   认可、派发、取回、逐镜审查和有声连片结论各自独立。离线检查不授予线上资格。

## 跨镜头角色连续性与首尾帧衔接

相邻镜头要保持角色连续性，先锁定同一人物的身份版本，再分别确定前镜尾帧和本镜首帧的动作。
两镜用同一张脸，依然可能出现手换边、道具消失或动作跳拍。逐个接点核对下面三步。

1. 对照前镜已接受的最后一帧和本镜预期起势。逐人核对朝向、视线、左右手、持物、服装和站位。
   记录接点间允许发生的变化。例如前镜右手还在身侧，本镜要看到抬手噤声，指尖已经触唇的图
   只能说明动作中段。应补齐抬手前的画面，检查文字指代和实际输入，不能只凭四图顺序相同放行。
2. 按剪辑意图选择衔接方式。连续动作需要继承上一镜末帧时，用 `previous_shot_terminal`
   关联已接受的上游证据。硬切换机位时，可把上一镜终止帧作为制图父图来对齐手位，
   为新构图选择本镜首帧。身份基准仍由角色选版或已认可的豁免决定。
   `last_frame` 规定本镜结束状态，`terminal_frame` 只兼容旧画布来源，两者都不能证明前镜已获接受。
3. 在双栏对照里查每张图的用途、原生槽位和正文位置。前镜修订后复查下游镜头，
   明确换版的镜头重新确认。出片后以正常速度、有声连看接点，分别记录是否接上动作和用户观感。
   接点未核时不把派发成功当作连续性通过。

## 显式选版与制图来源

有限试点只使用已登记的独立单图，通过 Canvas 作者输入和原 Registry 提交。每条 `ReferenceEdition`
固定系列、条目、版本、类型、来源、发布人、时间以及 `form/view/asset_id/sha256` 成员。人物和场景
条目 ID 对应原角色与场景，风格只作明确的制作选择。生成候选不会自动发布。发布和派生用各自的
`.create(...).model_dump(mode="json")` 追加到 `direction.reference_editions`。派生记录
`ReferenceDerivation` 须有直接父图、用途、子图及已封存制作步骤的 authoring input 引用。
制作步骤使用 `{"step":"子图 ID","inputs":[["父图 ID","用途"],["第二张父图 ID","用途"]]}`。
逐项核对顺序和职责，再按所选 Registry 核对每张图的内容。无关作者记录不能代替制图步骤。
不从文件名猜父图，不把前镜末帧视作人物基准。

导演行的 `reference_choices` 按顺序指定 `series_id, entry_id, version, edition_hash, form, view, purpose`。
作者入口解析出绑定正式镜头修订的 `ReferenceChoice`。未知形态、缺图和串用独立人物均停止。
正式请求必须直接使用所选图或有可验证的制图祖先关系。角色义务仍走原规划与豁免检查。
跨项目只通过 `import_reference_edition` 验证源项目已发布清单和每张目标登记图，再由目标项目明确登记。

操作端原有 `--data` 和 `--project-root` 配合以下只读动作。查询无需外部运行配置。

|动作|输入与结果|
|---|---|
|`reference_catalog`|按当前已锁版本重建记录与选择，无持久化索引|
|`reference_original`|按清单摘要、形态和视角核验后向文件输出原图字节|
|`reference_usage`|按素材或系列与条目查镜头，可限定版本、用途、是否包括下游|
|`compare_references`|给出 `shot_id` 和新 `choices`，比较版本、派生图、共享及下游镜头与重审范围|

用户明确选择后才经原 `revise` 修改目标导演行。发布本身不改变镜头。选择摘要只加入视觉投影，
实际失效与重建仍由依赖图决定。历史版本和已登记成员继续保留，不自动升级其他镜头。
按系列、条目和用途局部比较时，未指定的职责保留原选择，同一职责有多个视角时一次列全。
局部换版保留原有位置，新增选择按输入顺序追加。既直接共用又引用派生图的镜头只列入下游。
将比较返回的 `reference_choices` 写回目标行，`proposed` 只用于查看带素材与修订的结果。
若 `unlinked_assets` 非空，需同步调整对应的生成输入或补充制图来源，系统不会自动替换槽位。
直接修订也不能丢掉已锁定的职责。原样比较沿用当前镜头修订，无需重审。
[固定样本及停止条件](asset-layer-pilot-evidence.md)和[迁移记录](asset-layer-migration.md)列明证据范围。
