# Continuous Canvas Production

## Reusable Production Entry

完整数据入口、实际状态交接 Gate、生成/剪辑顺序与音轨操作见
[Reusable Canvas Production Harness](canvas-production-harness.md)。

先从 exact source 和显式 selection 生成 inspection；未选链、selected source gaps、unsupported subject/edge/track
均定位报告，其他未选择单元的失败不禁止当前合法链。

```bash
PYTHONPATH=src:. .venv/bin/python -m scripts.canvas_production_source \
  --source canvas-document.json --selection selection.json --output inspection.json
```

Product application 不 import `scripts`。固定一次现有 runtime 配置后，各故事仅替换 inspection、导演数据与素材选择：
`CanvasProductionService.from_inspection(inspection=..., direction=..., committer=..., targets=...,
routing_policy=..., decision_policy=..., execution_stack=..., handoff_preparer=...)`。
targets 使用既有 `RegisteredGenerationTarget`，profile/compiler/credential supplier/预算/permit 保持原 owner；
不从画布模型名自动授权、换 Provider 或访问 credential。handoff_preparer 只供应既有 owner 已 materialize 的
C2/C4 conditioning，不在只读 prepare 中生成素材；当前共享 caller 支持 same-stack 交接，cross-stack 不推断或 fallback。

导演输入的 `brief/story/characters/scenes/storyboard/shots` 内容直接使用既有 models，省略内部
`artifact_id/revision/content_hash/creation_receipt_id/source_provenance`。`shots` 以 occurrence_id 逐一绑定、保持
Storyboard 顺序；同节点重复 clip 使用不同 Shot ID。source_text 原文和适配 diff/reason 可审查，显式 source_dialogue
变化拒绝。每个后续 Shot 必填 typed boundary；有意独立可填 `{"independent": true, "reason": "..."}`，
但不能覆盖 source 已声明的 continuity。完整 causal columns 是导演目标，hash 由 helper 计算，不构成实际末态 PASS。

`author()` 只准备 bundle；`approve_authoring(bundle=..., attempt_id=..., qa_policy=...)` 才经 committer 批准。
可消费已有 qualified Registry/PreparedArtifact，或通过 `png_selections` 和 `allowed_asset_root` 选择本地 PNG；每项填写
asset_id label、node_id、resource_id、path、usage_license，不填写 hash。PNG bytes 经现有 measurement/no-follow seam，
Registry identity 自动计算。node/resource 声明与 source snapshot 一致，但本地文件不自动证明来自平台或被原用户采用。
其他视频/音频导入使用现有 Registry owners，不能把 resourceId 或 URL 当作已获取 bytes。

`prepare(limits=...)` 重开 actual Project/Registry 并返回现有 decision、compiled request 和 typed capability exits；
`start(limits=...)` 仅开始当前 durable attempt，`execute(action=...)` 最多做一个 next action。
缺 selected voice 时可用 `generate_voice(prepared=..., **authorized_runtime)` 委托既有 selected voice handoff，再 reprepare；
voice candidate/preparer、authorization 和 dependency transition 由既有 runtime 配置提供。
fetch 后显式 `await evaluate(session=project_local_video_analysis_session, adjudicate=...)`，逐项 PASS 才允许 validate/activate；
`position()` 从 Manifest/request/adoption 重开。unknown 返回 stop，不新建 attempt、不 remint 或重放 submit。

`register_native_audio(shot_id=..., audio_kind=..., usage_license=..., toolchain=...)` 从 exact accepted video 提取 WAV；
对白/旁白另填真实 speaker_id/voice_id/language，script hash 从批准 Shot 原文计算。composition 用实际 registered AudioTrackSpec
绑定 Shot，native sound 没有 exact WAV 时必须显式 mute 或停止；BGM 不充当原对白。
`compose(audio_tracks=..., caption_tracks=..., voice_sources=...)` → `render(attempt_id=..., toolchain=...)` → `deliver()`
均沿现有 owners。trim 以 Production frame/sample 表达；source tick timebase 不猜测，speed/gain 非支持值停止。
既有接口的兼容默认仍为480像素短边、24fps，保持来源显式 aspectRatio（16:9为854×480，竖版9:16为480×854）；正式制作须显式选择下文规格，不能直接沿用兼容默认。
来源未声明比例时使用640×480。混合或未支持比例要求明确 delivery_profile；capability 不支持时停止。
已成功 render 的同 attempt replay 不再次执行 renderer。相同 bytes 的不同 visual asset IDs 遇现有 renderer bundle duplicate-path
检查时停止，不自动改 identity；可由导演选择同一已准入 asset 的正常复用策略。

`revise_authoring(attempt_id=...)` 显式批准当前新导演输入，creative paths content-addressed，未变化 artifacts 复用；
既有 P5 owner 计算局部失效并保留历史。它不授权重生成，也不自动替换失败/unknown attempts 的恢复决定。
`deliver()` 只展示 exact final target；完整听看和 final acceptance 继续由既有 review/committer owner 与用户决定。
scripted Provider/renderer 测试证明控制流，不能签作品质量或原平台采用。

## Formal Narrative Output Defaults

验收对象是正常速度观看、聆听的 exact 成片；修复不得破坏已满足的视觉/动作/连续性/节奏/音频/叙事，拒绝已知降质方案。技术 PASS、preview、成本不代替验收；Gate 阻断须说明具体要求和失败证据，授权内修复/补证，无解报告最小恢复条件。

## GMI Blind Audience Review

每条准备交用户观看的 exact 成片，先交给 GMI 做一次独立盲审。GMI 只接收该视频文件本身，使用隔离目录；不得同时提供导演稿、prompt、分镜、参考图、连续性包、既有报告、已知问题或修复建议。审查提示只要求它以普通观众身份完整观看，记录是否看懂、物体从哪里来和去哪、动作因果、时间线倒退或重复、空间关系、对白与声音造成的误解，并给出时间段和观感事实。

GMI 不负责提出优化方案、不负责选择素材、不负责决定如何修复。主制片 Agent 读取 GMI 的盲审结果，负责诊断根因、设计修复、执行修复并重新交 GMI 复审。GMI 的结果与 project-local `video-analysis` MCP 分开保存。前者记录观众理解和混乱点，后者记录 exact 媒体的技术与抽帧证据；两者都不代替用户最终验收、P6 或 Final Acceptance。

GMI 的输出至少包含 `verdict`、`blocking_findings`、`time_ranges` 和 `audience_observations`。未能读取 exact 视频、未完成完整观看或返回内容不足时保持 `NOT_EVALUATED`。出现阻断级观众误解时保持 `FAIL`，不得用 Agent 自己的解释覆盖，也不得把 GMI 的审查上下文追加给下一次盲审。只有修复后的新 exact 文件重新通过 GMI 盲审，才可进入下一轮用户审片。

## State Transition Hard Gate

涉及关键物体、服装、人物位置或动作结果时，不能把 prompt 中的描述当成状态证据。每条状态边界都要记录 source、transition、destination 三项事实，并在 exact 媒体中找到对应画面。物体必须能读出从哪里来、经过什么动作、最后到哪里；任何 `UNKNOWN`、突然出现、消失、倒退、重复或跨镜状态冲突都阻断该候选。

整片审查必须覆盖完整时间线。逐 Shot 通过不能替代 assembled whole-film review。GMI 发现的阻断问题先归因到时间线、参考状态、模型动作能力或剪辑边界，再选择修复路径。修复后必须用新的 exact 文件重新做 GMI 盲审，不能只复查被裁出的局部。

同一状态链在两个独立生成尝试中仍然失败时，停止继续增加同类 prompt 或重复付费。主制片 Agent 应切换到确定性编排方案，例如可验证的实拍、Blender、逐帧合成或明确的中间状态素材。单次模型输出偶然通过不能升级为模型能力保证，跨风格复用前要保留该能力边界。

## Agent-led Auto Production Control Plane

自动生产入口使用 `ai_video.production.auto_production_control_plane.evaluate_auto_production()` 作为无副作用的控制判定。输入必须绑定同一个 exact artifact SHA，包含状态转移账本、隔离的 GMI 盲审结果和技术媒体回执。该判定只决定下一条 owned route，不调用 Provider、不写 Manifest，也不代替用户验收。

Agent 也可以通过 `PYTHONPATH=src:. .venv/bin/python scripts/auto_production_gate.py <input.json>` 运行同一判定。CLI 只读取输入并输出决策，不触发提交、取回、渲染或激活。

`auto_production_gate` 和 `run_assembled_gmi_gate` 的退出码为 0 只表示已写出结构化决策。调用方必须检查 `decision` 和 `next_route`，因为 `not_evaluated` 与 `repair_required` 都不是质量通过结论。输入错误不能产生 `ready_for_user_review`。

GMI 结果通过 `scripts/ingest_gmi_blind_review.py <exact-video> <gmi-review.json>` 绑定。适配器会重新计算视频 SHA、拒绝错媒体、拒绝带上下文的审查，并只输出可交给控制平面的盲审字段。

持续生产可用 `scripts/run_gmi_blind_review.py <exact-video> --output <review.json>` 直接启动隔离 Gemini 盲审。Runner 只把一个 exact 视频复制到临时目录，调用 GMI，解析其结构化结果并重新绑定 SHA；它不把项目目录或生产上下文暴露给 GMI。

assembled 整片可用 `scripts/run_assembled_gmi_gate.py <assembled-video> <state.json> --output <decision.json>` 一键执行。它会调用隔离 GMI、绑定状态账本和技术结果，再输出下一条持续生产路径。

如果输入没有提供 MotionEvidence，assembled 闸门会从 exact 视频自动提取帧差和活动窗口，再和 GMI、状态账本一起判定。

当路由为 `deterministic_pipeline` 时，使用 `ai_video.production.deterministic_pipeline.build_deterministic_pipeline_plan()` 或 `scripts/deterministic_pipeline_plan.py` 生成 exact 素材、帧范围和状态交接计划。该计划不调用 Provider，仍要求用户审片，且拒绝任何状态交接不一致或总帧数不一致的计划。

计划通过后使用 `scripts/execute_deterministic_pipeline.py <plan.json> --output <exact.mp4>` 执行精确帧范围裁切和确定性连片。执行器会重新计算每个源素材 SHA，拒绝源漂移，统一帧率和音频参数，输出文件再进入 assembled GMI 闸门。

每个确定性 segment 还必须声明 `source_kind`。`dynamic_media` 和 `deterministic_animation` 可以承载动作状态，`still_hold` 直接拒绝，不能把静态图慢推包装成动作视频。

动态源还要绑定 `MotionEvidence`。当任务要求动作证据时，缺失、FAIL 或 `NOT_EVALUATED` 的 motion evidence 会阻断候选。该证据记录来源类型、动作/接触/物理问题和时间段，不能用 prompt 描述或技术播放通过替代。

技术 MotionEvidence 可用 `scripts/extract_motion_evidence.py <exact-video> --output <motion.json>` 从精确视频计算帧差和活动窗口。它只证明画面有运动，不证明动作语义、物理因果或观众理解，后两者仍由 GMI 和状态账本负责。

生成候选默认要求 motion evidence。只有明确标记为无动作的输出才能关闭该要求；任何包含人物、物体移动、接触、承重或运镜的成片不能绕过 MotionEvidence。

连续生产队列使用 `ai_video.production.continuous_production_orchestrator.plan_continuation()` 选择下一条工作。失败候选进入修复、补证或确定性编排；通过候选进入用户审片，并在用户审片节点之后排入下一方向。队列不会把一个候选的失败当成项目结束，也不会在同类状态失败后无限重试同一模型路径。

队列状态可以通过 `load_queue()` / `append_continuation()` 持久化到项目 JSON 文件。写入采用临时文件替换。`claim_next_job()` 以原子替换把任务从 `queued` 改为 `running`，`record_job_result()` 记录 `completed`、`awaiting_user_review` 或 `failed`，所以会话中断后不会把一个任务静默当成已完成。重复领取同一个 job 会被拒绝，重复追加同一 job id 会保持幂等。确认进程已经退出后，恢复会话显式使用 `requeue_running_jobs()` 或 worker 的 `--recover-running`，恢复次数会留在 job 记录中。

确定性任务由 `scripts/run_next_production_job.py --queue <queue.json> --job-input <job.json> --output <worker-result.json>` 消费。job 输入必须绑定精确的 plan、state ledger、输出 MP4 和 decision 文件。工人只执行确定性帧范围编排，然后重新运行隔离的 assembled GMI、MotionEvidence 和控制平面判定。FAIL 会保留视频、盲审和决策文件并追加下一项工作，PASS 只停在 `awaiting_user_review`，不会自动激活或跳过人工审片。`run_agent_repair` 和 Provider 生成仍须由明确的生成 owner 接入，缺少 handler 时任务会记录 `failed`，不会伪造媒体结果。

队列文件和 CLI 报告文件必须分开，`continue_production_queue.py` 会拒绝用同一路径覆盖队列。队列加载时也会拒绝重复 `job_id` 或指向不存在任务的 `active_job_id`，避免损坏状态被继续传播。

现有 `VideoGenerationService.validate_once()` / `activate_once()` 通过 `ai_video.production.auto_production_activation.validate_and_activate_with_auto_gate()` 接入控制平面。GMI 或状态账本失败时，候选保持 inactive，队列继续路由修复；只有完整通过的 exact candidate 才释放现有验证和激活动作。

自动激活默认要求 GMI 的 `review_scope` 为 `assembled`。单镜 GMI 只用于逐 Shot 诊断，不能替代整片时间线盲审；只有 assembled exact video 的 GMI PASS 才能进入用户审片路径。

正常候选只能进入 `user_review`。GMI 或状态账本失败先进入 `agent_repair`；证据缺失进入 `evidence_repair`；同一状态链连续两次失败自动进入 `deterministic_pipeline`，禁止继续重复同类 prompt。这样 Agent 负责完整编排，模型只是一个可替换的生成步骤，失败时系统仍然有明确的修复和降级路径。

视频制作先完成出片必需的最小改动与检查并交用户审片，用户明确认可效果后才运行完整工程验证套件，验证通过后再 commit/push，不得提前扩展通用工程或让工程验证阻塞交片。

商品广告生成与最终交付固定720p，遵循[广告制作要求](../.agents/skills/ecommerce-ad-workflow/SKILL.md#fixed-720p-output)；下文横版叙事/短剧的1080p规格与升档流程不适用于商品广告。

用户未另行指定时，正式横版叙事/短剧采用下表；其他题材、比例和来源保留任务尊重各自明确合同，不强改竖版或已封存请求。这是 Agent 制作规则，不表示接口默认、已生成媒体或当前 selected profile 已被自动修改。

Seedance 2.0的新生成与修复重生成默认直接使用1080p；用户当次明确指定其他分辨率或先审后升时，以该指令为准。Seedance 2.5及其余横版叙事/短剧保持先用明确标记的480p试片，只有用户明确认可适用的试片方案并授权升档后才生成1080p；方法稳定、历史认可、技术检查或用户未回复均不能代替该认可。所选variant/渠道不支持目标分辨率时报告能力缺口，不擅自换规格或模型，也不把高分辨率生成后缩小冒充原生480p试片。

获准升档后，保留已认可的参考、剧情、对白、表演目标和镜头方案，沿同一项目的正规修订与累计账本生成1080p正式版并重新审片，不能沿用试片的质量结论。高分辨率重生成可能改变动作、口型与切镜，不承诺逐帧复现；用户认可1080p原片后再自动制作并验收字幕。

当所选渠道同时提供超低成本快测 480p 档位（如 `dreamina-canvas` 的 `seedance_2.6_flash` 480p，实测 6–7s 为 12–14 积分，不支持转正片）与可转正片样片档位（如 `seedance_2.5_draft` 480p → `node promote video-sample` 直转 `1080p`/`4k`，实测 5–7s 为 45–63 积分）时，采用**两阶段低分原型流程**：尚未验证调度、机位反差、物理可达性、因果时序与剪接节奏的新段，先用最便宜的 480p 跑通连续审看并消除结构性穿帮；确认合理后，再按用户认可的方案使用样片升档或正式 1080p 档位出片并重新验收（不继承低分版本的演技或画质结论）。

每次新 Shot 合格后，完成该镜必要字幕（句尾不加标点符号）并导出从开头到该镜的连续审看版交用户观看，保留独立镜头和已有审看版本。合格以当前适用验收与用户明确意见为准，不删除历史FAIL/NE或冒充Production资格；连续版沿同一CompositionSpec→ResolvedTimeline→renderer绑定所有镜头、各自原声与字幕，并核验接点、对白完整性及字幕整体偏移，不以单镜通过代替整段审看。

| Stage | Required choice |
| --- | --- |
| 默认分辨率 | Seedance 2.0在 selected Provider/profile 中显式选择 `1080p`；Seedance 2.5及其余横版叙事先显式选择 `480p`试片。横版 `16:9`，用户当次明确规格优先，缺少目标档位时停止并报告。 |
| 试片升档 | 采用先试片流程时，仅在用户明确认可适用方案并授权升档后选择 `1080p`；提交前核对认可范围、实际编译请求、支持能力和预算。默认1080p的Seedance 2.0仍须对新片重新审看。 |
| 最终画幅 | `1920×1080`；`480p`/`720p` 仅用于明确标记的试片，直接放大或修改尺寸标签不计作1080p正式生成。 |
| 帧率 | 生成遵循模型原生输出，不强加 surface 不支持的 fps 参数；最终统一 `24fps` 恒定帧率。核对解码帧数及时间戳，不把 `r_frame_rate=60` 当作实际60fps；不默认AI补帧，保留原速、完整动作及声画同步。 |
| 视频导出 | `MP4` / `H.264`，目标视频码率 `15–20 Mbps`，以 exact 成片暗部、雨夜、发丝及运动细节验收，码率数字不代替画质。 |
| 音频导出 | `AAC` / `48kHz` / `256–320kbps`；生成音轨遵原生输出，后期规范化不得改变已认可的音色、对白、节奏和同步，上采样不宣称补回细节。 |

上述 profile 与导出参数分别归既有生成、CompositionSpec / ResolvedTimeline 和 HyperFrames owners；不建立第二时间线、旁路合成或伪造规格。沿用先审原片、用户认可后自动制作并验收字幕的顺序；分辨率与帧率不代替人物造型、材质、灯光和表演验收。新规格作用于后续正式制作，旧480p试片和全部历史证据保留；本规则不触发重生成、付费提交或旧request改写。

## Independent Shot Parallelism

2026-12-24 用户授权修订。旧规则：任何下一镜都等上一镜全 `PASS`。新规则只放开互不承接的镜头，每条成片仍逐项裁决。
依据：即梦审计中能算出时间的 232 次提交，217 次提交时没有其他任务在生成，提交到取回中位 6.2 分钟
（[审计记录](record_for_agent/2026-12-24-jimeng-capability-audit.md)）。收益：更快看到整段，问题更早暴露。

- **条件**：该镜边界已显式声明独立并写明理由（每镜各有项目的 lane 写进该镜连续性报告；canvas 写作
  `{"independent": true, "reason": "..."}`，但仍逐镜推进），且
  `continuity-supervisor` 确认它不依赖在途镜头的末态、抽帧、动作接点或声音衔接。共用同一份已认可的参考不算承接。
  未声明或判断不了的按承接处理，仍等前序全 `PASS`。
- **每镜的前置不变**：各有 exact request、`preview_approval`、预算预留、egress、durable intent 与一次性 permit，
  总数受本任务已封存的次数和预算约束。
- **每次新提交前先对账**：Manifest 账本和 unknown 检查只管本项目；lane 自带的累计账本（如 IRIS 的 `operator.py`）读写不加锁。
  提交命令逐条执行，上一条返回并入账后再发下一条，只有等待生成的时间可以重叠。主会话先刷新全部在途镜头，把次数和预留加总后与任务上限核对；
  同时在途条数的上限在开拍前定好并写明。有已生成完未取回、已落盘未裁决或 unknown 的，先处理再提交。
- **落盘就裁决**：还有已落盘未裁决的 MP4 时不提交新镜头，不得攒成整批再补查。
- **某镜 `FAIL` / `NOT_EVALUATED`**：停该镜、承接它的镜头，以及可能同因（参考、角色、风格、模型设置、提示词写法）的未提交镜头，
  查明或排除同因后再继续；已在生成的照常取回并各自裁决。
- **任一镜结果 unknown**：停止全部新提交，先走 recovery。
- **不适用**：`CanvasProductionService` 仍逐镜推进。激活要求项目基线未变，同一项目的第二条在途尝试会因基线变化无法激活，
  不得绕过；并行只用于每镜各有项目的 lane。本地单卡 ComfyUI 继续串行。累积审看仍按故事顺序。

## Prompt Language And Character Identity

图像与视频实际提交的提示词必须纯中文，不得混入英文模板或字段标签；仅保留必要技术标识与素材引用语法，按实际请求正文核验。

人物身份参考先读 [referces/README.md](../referces/README.md)，由索引查找已有角色的身份底图、场次参考及使用状态；所有出场人物须先准备、查看并固定身份参考，后续制图与视频生成实际绑定并沿用同一身份锚点。

## Shared Method

本方法来自两套实际画布，目标是复用整段制作组织，而不是照搬某条prompt或保证模型质量。
《反向之地》原捕获件有39个生成节点；《白带子》当前完整图有296节点、66个视频节点和一条8片段时间线。
白带子图中的「固定框架」「锁定素材」「母版」「分镜提示词框架」明确写有素材职责、完整因果、动作结果与前后承接。

| 共用步骤 | 制作时保留什么 | Harness现有承接位置 |
| --- | --- | --- |
| 固定角色与资产职责 | 谁是谁、谁说话、每份参考只管身份/场景/动作/声线中的哪些方面；参考画面是起点、途经状态还是终点 | Character、Scene、Registry、semantic reference roles |
| 先讲清整段 | 开场状态→触发→行动与反应→转折→结束状态，不以镜头数量代替剧情 | Story、Storyboard、Shot intent |
| 空间和摄影有因果 | 人物左右/高低、门与桌、持物、光源、轴线；镜头因信息和动作变化而移动/切换 | space/lighting/camera intent、open/close state |
| 表演写过程和落点 | 谁先注意、为什么动、如何受影响、怎样落定；不同人物按处境反应，不用眨眼/呼吸数量替代自然表演 | action/performance/dialogue intent |
| 声音参与叙事 | 原对白、说话者、声线职责、声源、先听后反应；旁白/BGM/字幕是否允许按本段决定 | audio intent、existing source-audio policy |
| 前后段承接 | 前段实际结束状态、后段要求起始状态，以及允许发生的变化 | existing sequence_continuity adapter、typed causal state changes |
| 全片采用 | 原声原时序、连续观看、实际听辨、用户反馈与已知偏差分开保存 | per-Shot media Gate、human final acceptance |

不是所有画布都套一镜到底。反向之地一组内有切镜，组与组继承叙事状态；白带子既有独立长镜头，
也有跨世界的连续段落与遮挡剪接。时间轴里的顺序不证明连续性已经成立，reference边也不是剧情顺序。

## Sequence Before Individual Nodes

先选定明确的故事链或画布timeline，不能按画布坐标、节点名字的数字、共用图片或创建时间自动排序。
保留同节点在timeline中重复出现的每个clip身份。variant不是新的剧情段；不将全部候选排列成片。

每个相邻边界都明确说明：

1. 前段实际结尾与后段计划开场分别是什么，引用原文用于说明意图，引用实际视频用于证明结果。
2. 哪些人物、持物、接触、动作阶段、视线、对白轮次、画面运动轴与声音需要承接。
3. 哪些变化可见地发生，哪些在明确切镜/换场后允许释放；光源、场景与天气仍归各Shot对应状态。
4. 用首帧、尾帧、视频、共享资产中的哪种参考来帮助承接，具体角色由导演决定；不得默认每镜继承上一尾帧。

反向之地24→25→26→27组要保留门口堵桌、手机照明、人物上下铺/地面与曾亮按肩后的关系。
原文24末段和25写小龙持长杆，26却明确双手空着，没有放下长杆的过渡；此冲突必须保留并阻断，不能概括成全程空手。
白带子8段链后半部分用「生物贴镜遮满→下一异世界从遮挡中继续前冲」接续，
保留运动趋势和叙事目标，同时允许生态、场景和局部光源改变；不能误标成同一地点完整状态不变。
这些是原文里的制作安排，不是本轮重新审片得到的质量结论。

## Reusable Offline Entry

`scripts/canvas_sequence_packet.py`一次保存选定顺序、逐段原始prompt/parts、参数、素材身份、共享资产和边界。
接受已有`canvas_reference_packet`输出，或浏览器只读保存的canvas document（nodes/edges/generationDraft）。
原始parts中的引用slot保留，不用字符串替换猜引用，不省略未在正文出现的video/audio参考。

选择文件使用`{"node_ids": ["node-a", "node-b"]}`，或者`{"timeline_id": "timeline-node"}`。
接口兼容默认480p；Agent选择时Seedance 2.0显式选1080p，Seedance 2.5及其余横版叙事先选480p试片、获准后升1080p。旧画布参数仍留在observed_parameters，不冒充新的执行选择。

```bash
PYTHONPATH=src:. .venv/bin/python -m scripts.canvas_sequence_packet \
  --source canvas-document.json --selection selection.json --output sequence-packet.json
```

可选`boundaries`以source_occurrence_id/target_occurrence_id绑定相邻段，timeline使用clipId，显式node列表使用nodeId。
每项包含两侧正文的source_close_quote/target_open_quote，以及现有BoundaryKind、ContinuityObligation、
CausalEdgeSemantics枚举值、causal_state_changes和required_carryover_dimensions；组合由production唯一owner校验。
full_continuity必须提供完整十维及所有carry项。source_analysis保留原句、计划开闭状态、继承项及gaps/conflicts；
冲突或缺证分别输出BLOCKED_SOURCE_CONFLICT/BLOCKED_SOURCE_GAPS，不因正文存在就放行。
有明确承接方法但尚未形成批准Shot状态列时为ANALYZED_PENDING_SHOT_AUTHORING，不能进入执行。
两链的原句、计划状态、参考职责与输出指针分别保存在[反向之地](canvas-sequences/fanxiang.json)与[白带子](canvas-sequences/baidaizi.json)；
文件含expected_source_snapshot_sha256，可直接作为selection重开对应源快照；源漂移拒绝。白带子后五边只继承遮挡/前冲，
明确释放世界身份；运动矢量、透光和音轨实际匹配属于media_checks，不把不同物种误当剧情冲突。
没有boundary时导出BLOCKED_MISSING_AUTHORING；完整时也只是AUTHORED_NOT_MEDIA_VERIFIED，不是READY或PASS。
Seedance 2.0默认显式传入 `--resolution 1080p`；Seedance 2.5及其余横版叙事试片显式传入 `--resolution 480p`，获准升档后才传入 `--resolution 1080p`。其他已选规格按其明确合同；能力不支持时报告，不静默换规格或模型。

## Production Handoff And Cost Boundary

本包只是可复用的前置准备资料，不是第二套Production schema、Manifest或可付费执行计划。
将选定顺序写入既有Storyboard，逐段创作进入现有Director/Shot contracts；批准过且意图不变的Shot不重做创作。
保持原文与明确变更diff；换角、参考适配或剧情改写不能伪装成完全复刻。
跨段通过`build_sequence_video_planning_request`及`prepare_sequence_shot_for_existing_production`进入既有Planner/Router。
真实accepted source、实际末态、Registry bytes和route由这些owners重开，不以原prompt的结尾描述代替。
共享入口见下文；仍不推断创作歧义，也不提供无人值守创作/验收。

`scripts.canvas_sequence_handoff.build_canvas_sequence_planning_request`是实际可调用的只读交接入口：
传入原source/selection、target_occurrence_id、project_root、current_request、逐occurrence的当前Shot identity、
execution_evidence（source_shot采用时identity、source_generation_intent_hash、stack、anchors、lifecycle等）。
它重建准备包、拒绝有冲突/缺证的边界，核对已有Storyboard连续顺序与当前Shot修订，再调用canonical sequence adapter。
同canvas节点在timeline重复出现时仍需不同Shot身份；首单元走既有single-Shot入口。source adopted revision和当前revision分开核验。
原输出resourceId只作为快照指针保存，未读取MP4时不伪造SHA或验收。输出尺寸必须符合当前显式选择的规格；接口兼容默认480p不代替正式制作选择。
不会改写已批准request。这个入口不自动创建/批准Storyboard或Shot、不提交、不签媒体PASS。

下一次同链修改只重新读取受影响节点、相邻边界和引用身份；输入未变时复用封存资料，
新提交仍必须核对当前源身份与用户授权。通过当前实际输入预览审查后，沿用现有单次执行与逐镜Gate。
不默认增加Team/Claude轮次，不重复造临时上传/提交脚本；明确要求Claude时只审本次输入与差异。
工程PASS、抽帧和ASR不代替完整听看；用户觉得可采用也不抹掉已知偏差。
