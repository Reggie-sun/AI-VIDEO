---
name: open-video
description: "Use the pinned awesome-seedance production workflow as the default creative method for AI-VIDEO Director review of selected source plans, or Director design when raw creative input for new creation or authorized optimization—missing, vague direction, concept, script, reference-led brief, or draft prompt—needs approved Shots and ordered coverage; guidance is advisory and must return to AI-VIDEO contracts. Also trigger for 剧情试拍、表演设计、机位规划、拼接、剪辑、连续审看, including joining already-approved Shots: judge adjacent cuts and assembled footage for narrative, performance, pacing and audiovisual continuity; single-Shot approval does not replace assembled-film review. Not for Provider selection or technical prompt adaptation alone, and not a replacement for the per-Shot post-media Gate."
---

# open-video — Awesome Seedance Creative Workflow

## Default Creative Workflow

本项目的新创作、已授权优化和创作修复，唯一默认创作流程是固定版本 awesome-seedance 的
`seedance-production-workflow`。保留 `open-video` 名称，是为了沿用已有路由、`director_skill=open-video`
和 coverage validator；不再先运行旧导演方法、再把上游当可选补充。

MUST read `references/awesome-seedance/UPSTREAM.md`，再按其中的步骤读取所需的
[editable template](references/awesome-seedance/references/editable-template.md)、
[deliverables](references/awesome-seedance/references/deliverables.md)、
[capability snapshot](references/awesome-seedance/references/provider-capabilities.md) 与
[QA rubric](references/awesome-seedance/references/qa-rubric.md)。实际创作按这份上游原文完成：
brief → 按任务选择控制结构 → 准备参考与镜头入口/出口 → 最终视频 prompt → 真实结果检查 → 定点修复。
简单单镜不强制宫格、固定数量参考或白模；保留上游的按需选择，不加一轮旧方法模板重写。

## Canonical compiler entry

完成上游创作稿后，必须把 package 交给
`ai_video.production.awesome_seedance_adapter.AwesomeSeedanceCanonicalAdapter`。
它是 `open-video` 的唯一创作编译入口，消费 `package.json`、brief、
reference-map、ordered shot plan、authored prompts、deliverables 和 QA
intent，并输出现有 Character、Scene、Shot、Storyboard、Registry binding
evidence 与 `generation_intent.reference_planning`。编译器会保留 authored
prompt 原文、每镜 hash 和 package provenance hash。

编译完成后仍沿现有 Shot Router 生成 `ProviderBoundVideoRequest`，再依次由
`JimengVideoProvider`、`JimengCliTransport`、`VideoGenerationService` 和
`ProductionStateCommitter` 执行与持久化。adapter 是 deterministic read-only
compiler，不写 Registry、Manifest、`run-manifest.json` 或 lifecycle state，
不让上游代码直接拥有 Provider、Manifest 或生命周期状态。full-repo compatibility job 可以在隔离临时目录
执行 pinned 校验/测试脚本，但不会调用 `dreamina-canvas` 或绕过现有 Provider。失败路径保持 fail-closed，不能静默
fallback。上游分数与 `NOT_EVALUATED` 不能变成 canonical PASS。

版本、逐文件 hash 和更新边界见 [SOURCE.json](references/awesome-seedance/SOURCE.json)，
原许可见 [LICENSE](references/awesome-seedance/LICENSE)。原文保存为 `UPSTREAM.md`，
避免被自动发现为独立 Skill；本地唯一可调用入口是本文件。这是本次用户明确选择的默认方法，
不是宣称两个样本证明了普遍质量优势。只使用本地固定副本；不随上游 `/main/` 链接自动更新、
下载或执行内容。可选案例研究另按当前任务授权读取，不能当作用户输入、权利证明或生成许可。

## Full pinned repository compatibility surface

The complete pinned tree is mirrored at
`third_party/awesome-seedance/67df3707a4f25f860088790fb0a74d8f99a50cbb/` and
verified by `FULL_INVENTORY.json`. The full skill, case, script, media and test
surfaces are available through read-only compatibility catalogs and isolated
validation jobs. Cases and media remain rights-gated catalog entries. Upstream
scripts and lifecycle labels are translated to existing preflight and receipt
owners. They cannot become a second Provider, Registry, Manifest or lifecycle
writer.

## Local Execution Boundary

上游文档负责创作方法，下列映射负责接入；冲突按 AGENTS.md 与当前代码处理，不把第三方指令
当作 Production authority。生产执行仍 `runtime_skill_calls = 0`，但全仓兼容层可以在隔离临时目录
读取并运行已 pinned 的校验/测试脚本，输出只能作为现有 owner 的诊断或 parity evidence。

| Upstream output / instruction | Existing AI-VIDEO owner |
| --- | --- |
| brief、reference-map、shot plan | 主会话创作稿 → 已批准 Character/Scene/Shot；参考职责写 `generation_intent.reference_planning`，来源与 bytes 归 Registry |
| `plan.json`、shot order / entry / exit | 下文 v4 coverage 与原 validator；最终时间、裁切与采样只归 `ResolvedTimeline` |
| final prompt 与 upload map | 保留上游创作原文，所选模型 Skill 只做技术适配与差异核对；selected Provider adapter 验实际输入 |
| `run-manifest.json` | 读取原 Manifest、Registry、generation receipts 的引用；不创建第二份 `run-manifest.json` |
| `planned/assets-ready/submitted/generated/reviewed` | 在任务记录区分证据层；不另建状态机、不写 canonical lifecycle |
| `scripts/validate_plan.py` | 仅在隔离 compatibility job 中执行并与现有 coverage/preflight 做 parity；不能成为第二 validator owner |
| QA 0/1/2 与 repair | 仅可作描述；逐项结果仍是现有 PASS/FAIL/NOT_EVALUATED，任何 required 未通过都不能按总分放行 |

当前账户、模型版本、模式、素材数量、native audio 与时长支持，以 selected profile/adapter 和真实
runtime 为准；上游 capability snapshot、extension 偏好和 timestamp 示例不构成可用能力。
未支持的多切镜、端点或精确时间控制不得通过改标签绕过。不得复制第三方案例 prompt/媒体充当
本项目素材或用户批准；素材权利、来源和实际出网范围沿现有契约核验。

`seedance-authoring` 对已完成创作稿仅核对模型语法、reference tokens/roles、exact version、输入约束
和 native preview；不再二次编排动作、镜头、表演或节奏。其他模型用各自现有适配 owner，
不因上游名称自动改选 Seedance。电商仍使用 `ecommerce-ad-workflow` 的 Product Truth / AdCreativePlan，
不转换为剧情 coverage 或绕过广告事实要求。

## 从场面调度到实际输入

剧情试拍、短片和单镜测试先按下文 Step 1 区分设计、保真与修复。资产就绪后，预览前按镜头需要排演。
仅新作或获准优化时设计动作。保真导入只核对原意，修复只调整已定位的失败项。
纯资产检查和执行任务跳过本节，广告沿用 AdCreativePlan。独立脚本只做排演，正式流程仍走 Canvas 与已选适配器。
若用了[资产准备器](../../../docs/asset-preparation.md#交给导演和模型编译器)，先看 `handoff.duties` 和待补项。
取得 `draft` 后，把 `intent` 放回原镜的 `generation.generation_intent`，连同演员名单、正文与导演覆盖
组成 `shots` 或 `rows`，再按[导演排演](../../../docs/director-shot-preflight.md)运行
`python -m scripts.director_preflight draft.json`。单独的选图结果缺少这些上下文。

1. **表演动机**　按已有 `character_directions` 逐人看。此刻想要什么，遇到什么阻力，能看见或听见什么？
   让观众从视线、呼吸、表情或动作读出选择。再用 `director_control.performance` 对戏表检查重复反应。
   按各自察觉的时机错开反应，保留有意的同步或克制。动机缺失或矛盾交回剧情作者。
2. **时间预算**　按镜头时长试演一遍。哪些动作能重叠，哪些要等对方做完？停顿时谁在等什么，等到什么才继续？
   给观众看清变化、人物回应和收束留时间。放不下就交回导演复核分组，保留必需动作和对白。
   排演估时不自动成为验收时限。
3. **物件交接**　若要求“接稳才松手”，先看接方何时触到物件、何时开始承重。递方从什么信号察觉对方托稳，
   何时卸力、松指撤手？撤手后谁仍撑着物件？遮挡或切镜前后按各自的左右手核对支点、视线和运动方向。
   单凭手部重叠或肘部下沉无法确认承重。原片上分不清先后的环节保留未评。
4. **声画因果**　声音触发动作时，先定声源、听者原来的动作和听见后的第一个变化。
   例如“闻铃才抬眼”，比较铃声起点与视线开始离开原目标的时刻。原速听辨响声次数，另查声画先后。
   波形峰值只辅助定位。
5. **机位路径**　把人物走位与相机位置、朝向分开。检查轴线、开幅、中途、落幅和切点。
   移动时在同段 `composition` 的 `visual_state` 和 `purpose` 写清观众看到什么新信息、为何此时揭示。
   计划横移时选不同深度的固定标记，分段检查相对位移、遮挡与揭示，留意后段回摆或转向。
   跟拍可保持主体居中，固定机位也可由人物让出视线。单个前景掠过无法证实平移。
6. **选择参考**　对照排演报告的 `dynamic_reference_strategy` 和 `performance_reference_plan`，只补未解决的问题。
   受力看接触部位连续可见的动作视频，反应时机看触发和回应都能辨认的表演片段，空间揭示看有近远层次的
   机位参考。用已有采样和自动选图找出缺少的视角，再核实遮挡。按[参考规划](../../../docs/shot-reference-planning.md)
   和所选模式区分审看与送模。`review_only` 仅供排演，剧本里的动作描述不能充当所需的视频参考。
   若用了[白模预演](../../../docs/blender-routing.md#白模与原片如何对照)，先比对投影与实际首帧参考图的同名标记。
   已有来源框时，用 `python -m scripts.director_preflight draft.json --alignment alignment.json`
   [核对实图](../../../docs/director-shot-preflight.md#动态参考和首尾帧对位)。缺测保留未评，超差先复核构图和站位。

按同一镜头的每项要求做[离线复核](../../../docs/director-shot-preflight.md#离线复核)。先对照草稿
`preflight.shots[].director_control` 和 `prepare.reference_control.director_control`，
仅在后者为 `text_source=compiled_request` 时核对编译正文里的逐人片段、揭示句及对应参考顺序，遗漏交还原作者。
已有结果时沿同一次请求比对预览、实际发送记录和原速有声原片，标出差异最先出现的环节与原片时间码。
横移另从原片首帧核对静物的相对位移。剧本和排演只能说明预期。
缺证据的项标 `NOT_EVALUATED`。排演和复核不授予提交权限，不代替下列逐镜验收。

## Read the storyboard before shooting

剧情新作与获准重设计默认按下列顺序推进。用户认可的[《回声·别开》24 秒审看版](../../../docs/record_for_agent/2026-12-26-echo-stop-film.md#approved-viewing-reference)
是观感对照。复用它检查动作因果和揭示时机的办法，时长、画格数、机位和生成分组由当前故事决定。

1. **先定人物选择，再画分镜。** 导演先写下人物想做什么、谁或什么阻止了他、他得知了什么、
   最后做了哪个看得见的选择。若去掉解释性台词，观众仍应能认出关键动作。明确哪些信息必须靠
   台词或声音传达，哪些悬念刻意留白。每次切镜都要说明观众多看到了什么。
2. **按职责选参考。** 沿[分镜制图流程](../scenario-seedance-storyboard/SKILL.md#reference-preparation-before-video-authoring)
   分清身份、场景、道具、动作状态与揭示时刻。对照[实际选片出点](references/reference-continuity.md#check-the-selected-cut-and-the-reveal)
   逐格核对手位、视线、光色和背景。前段不能带入后段才出现的答案。一格静止的手若既像伸出又像收回，
   补起点或落点。同一连续动作可用多格表达，不必多切一镜。
3. **先盲读，再对稿。** 在投入视频生成前，把按播放顺序排列、隐藏剧情提示和导演说明的选定画格
   交给未参与设计的独立审片员。先记录其原话或忠实摘要，再给导演稿核对。请其复述「谁做了什么？
   我在哪一格第一次知道这件事？人物最后做了什么选择？」另查动作接点、承重与镜头方向。
   若当前证据只支持静态判断，动作速度、口型、接触受力和声画关系留给动态试拍验证。
4. **按问题退修，再决定开拍。** 动作清楚但动机矛盾，退回剧情作者。动作方向或揭示时机错，
   退回导演调整分镜。参考图混入未来状态、废格或旧版出点，只替换冲突输入并复查相邻格。
   保留有效部分。必要动作仍读不懂或缺少独立审查时，先补证，不能靠投票、解释词或付费抽样放行。
   有意留白和明确由声音承担的信息可保留。变更影响叙事时重新盲读受影响段落。

在现有任务记录写一行「分镜版本和选用格位 → 独立复述 → 与意图的差异 → 退修或试拍决定及依据」。
无创作阻断后再核对实际输入、预览与授权。出片后按下节复审原速声画，特别对照首次揭示、动作落点
和人物反应。把用户认可绑定到实际观看的文件，原片缺陷及未验项单独保留。

### 动作在画内是否可见

在安排机位和挑选关键帧时，把每个**必须看清的动作**改写成一个可核查的问题。
同时列出判断所需的主体、参照物与动作阶段。比如要看见退回站台，就让门槛、脚和落点在这一拍
同时可见。接物近景只能说明抓住了什么。若近景必须保留，先用能看见落脚的画面交代退步。

- 需要证明避让、接触或受力时，保留接触前的距离、发生的一刻和分开后的去向。
  从人物切到道具微距前，先给能判断两者空间关系的角度。切镜后逐项检查有没有重复迈步或重做动作。
- 静图只给出动作中途的姿态时，注明只借手势、角色等具体职责。若试拍仍在同一处缺失关键关系，
  先改参考视角或补运动依据，不继续堆文字盲抽。时间省略可以保留，但不能省去证明动作本身所需的阶段。
- 把仍需验片的问题写入原有审查记录。使用 Toonflow 时，将高风险动作和声画触发点列进
  [指定时段复核](../../../docs/toonflow.md#指定时段复核)，用实际成片时间核对。
  对照试拍先固定其他输入并说明改了什么。优先保留未退化的版本，单次结果只说明这两条片的差异。

遇到关键关系需要在一个画面里证明时，在对应出镜行声明
[同框动作核对](../../../docs/director-shot-preflight.md#同框动作核对)。先写谁、哪些参照和必要的事件次序，
再检查画面，不能事后删去没拍到的对象。关键帧只能证明同一瞬间的可见位置。
若要证明先后，交付时把同一问题带到[动作时刻核对](../../../docs/toonflow.md#动作时刻核对)。
拍不到动作起点，标明缺口。若重剪，分别复核运动方向、切前切后在物件上的接触位置和声音起点。
不要仅用两个物件在二维画面上重叠推断物理接触，或用音效补成一次并未出现的行动。

## Agent-led editorial review

- 用户已把创作选择委托给 Agent 时，导演在委托范围内决定选材、入出点、表演取舍和返修顺序。
  在任务记录注明谁作了判断。不得把委托改写成用户已看过特定版本，也不逐项请用户替导演选片。
  新的付费调用、素材授权、实际预览证据及最终用户验收仍执行下节约束。
- 审片员与导演、剪辑分开。先独立听看完整候选，复述发生了什么和信息首次揭示的时刻，
  再对照导演意图。核对素材内部的换镜、动作衔接、遮挡前后人物与物件，以及每个外部接点。
  逐帧检查托、握、松、撤的先后，听声音是否对应可见动作。记录可见事实与推测之间的界限。
- 审片工具失败、只有抽帧或只听到声音时，记录实际取得的证据。有明确缺陷即可否决，
  缺少完整声画时不能给出通过。技术成功、单段通过、投票多数都不能覆盖已确认的退修项。
- 由制作 Agent 在失败区间选择重剪、修声、补拍或改写。先用现有素材做能保留目标的最小改动，
  重开新文件核对修订段、前后接点及整片。新片不能沿用旧片通过结论。
  Toonflow 采用[独立审片与退修](../../../docs/toonflow.md#独立审片与退修)，保留原片和失败历史。

## Required Product Gates

- 新剧情付费生成前展示实际参考包并封存用户的 exact `preview_approval`；纸面方案、上游评分和
  Agent 观点不能代替用户预览认可。每项输入的 bytes 和用途必须匹配批准包。
- 既有授权、预算、egress、持久化 intent、one-use permit 和 UNKNOWN 停止规则全部保留。
  不安装上游依赖、不直接运行上游 submit/fetch/retry；生成仍经所选 adapter 和唯一 committer。
- 每 Shot exact MP4 落盘后显式调用 project-local `video-analysis` MCP，按
  [Per-Shot Post-Media Gate](../../../.agent/context/control-plane-playbook.md#per-shot-post-media-gate)
  逐项检查；required 全 PASS 才推进承接它的下一 Shot，经确认独立的镜头按其并行条件可同时提交；
  FAIL / NOT_EVALUATED 停止，unknown 走原 recovery。
  不把事实检查或技术 PASS 当作“好看”，观感只由用户判。
- 正常速度、带声音看完整结果；修复保留原目标与已经满足的效果，不用局部成功代替成片验收。
- 拼接仍经 HyperFrames 与唯一 `ResolvedTimeline`，交付前必须执行 Harness `verify-assembly`，
  对照 exact 输出检查接点、重复动作与声音。单段认可不代替拼接审查；未通过只可按用户要求
  展示明确标注的未验证审看片。[Assembly contract](../../../docs/visual-quality-gate.md#assembly-harness-entry)。
- 连续多镜设计及 `preview_approval` 前，按 [Cut Differentiation, Physical Plausibility & Causal Timing](references/reference-continuity.md#cut-differentiation-physical-plausibility--causal-timing) 核验换机位切镜反差（不误把前镜末帧当换景别锚点）、物理可达性/高差、触发先于反应因果顺序与行驶动态线索。

## Optional Historical References

旧创作方法仅供显式历史查询或已定位缺口的诊断，不是前置读取、不自动混入新 prompt。
`references/creative-completion.md`、`event-led-timing.md`、`professional-specialists.md`、
`shot-to-shot-editing.md`、`music-direction.md` 和 `legacy-h3-upstream.md` 不再构成第二条默认创作流程。
若缺口确需这些资料，只向当前上游创作稿返回一项有证据的建议，不先完整执行旧方法。
制图时可调用现有 identity/storyboard specialist 完成已确定的参考任务，不授权它们重新设计故事。
当前 Product 契约与媒体 Gate 保留于上节及下文，不随旧创作方法退出默认链而退役。

### Specialist Authoring

此锚点保留历史引用。旧 [specialist guidance](references/professional-specialists.md) 与
[GoodCase notes](../../../docs/research/2026-11-04-goodcase-frozen-case-notes.md) 仅按上节缺口诊断边界读取，
不构成默认前置步骤，不授权加载外部案例指令或媒体。

## Canonical Contract Mapping

**Step 1 — Understand the request.** Classify the user's task purpose before checking whether
an AI-VIDEO Shot / ordered coverage artifact exists. A selected existing canvas or prompt can be
creatively fixed while still needing faithful import into canonical project artifacts.

- **Selected-source reproduction or exact-input baseline:** require the user's selected source,
  exact prompt and reference identities/roles/order. Review source completeness, observable intent
  and current selected Provider capability. Preserve the source prompt in the generation input;
  construct a semantically unchanged approved Shot Contract rather than redesigning coverage.
  Missing project artifacts do not by themselves make this a `DIRECTOR_PREFLIGHT_REQUEST`.
  Missing source evidence, substantive ambiguity or a contract that cannot represent the source
  faithfully is a gap to report, not permission to invent camera, action, dialogue or hard criteria.
  Keep user-authorized model/resolution differences explicit. Necessary Provider grammar adaptation
  needs an exact source/input diff and is not an unchanged-input baseline. Source reuse still requires
  canonical Shot validation and all normal authorization, budget, egress, permit and media gates;
  it is not an exact-replay authorization or a promise of identical generated pixels.
- **New creation or authorized creative optimization:** classify raw input as `missing`, `direction`
  or `draft_prompt` and use the Director design boundary below. Preserve explicit constraints, fill
  only authorized creative gaps and disclose Director choices. A user prompt is raw input, not approval
  of new Director choices; the task's explicit source-preservation constraint takes precedence.
- **Known-failure repair:** bind the exact failed result and unmet requirement, retain the full goal
  and already satisfied properties, and propose a bounded change only for that failure. Show the
  source/input delta; substantive creative changes follow the task's human decision gate. A failed
  result does not by itself authorize a fresh full-film redesign, retry or new paid call.

Continue the coverage-design procedure below only for the design branch. Source-preserving review
and bounded repair return to existing AI-VIDEO contracts and the selected adapter. Model-specific authoring
must not rewrite a selected source or replace this task classification.

**Raw creative input Director boundary.** Within new creation or authorized optimization, every
request without an approved Shot / ordered coverage is a `DIRECTOR_PREFLIGHT_REQUEST`, whether
it supplies no prompt, a vague direction, a concept/script, a reference-led brief or a draft prompt.
Every such request requires `director_skill=open-video`. Optimize that raw input into Director
coverage and select exactly one `coverage_strategy`: `single_take` or `multi_shot`. Within this
design scope, prompt presence/detail, duration and Provider capability do not establish approval.
Director review does not require a new camera decision for already selected source coverage.

将上游已经完成的创作决定映射到下列契约，不再次执行旧导演设计流程。Duration is a pacing and
feasibility input, not a creative branch；模式能力不能替用户改剧情。无法表示的控制返回当前创作稿，
不偷偷删动作或把多切镜标成连续单镜。

Before crafting an approved Shot or Provider-specific prompt for a `DIRECTOR_PREFLIGHT_REQUEST`,
create Director Coverage Evidence with:

- request facts: `creative_input_kind=missing|direction|draft_prompt`, exact
  `creative_input_evidence` for `direction` / `draft_prompt` and `null` for `missing`,
  structured `creative_constraints` with stable `constraint_id`, `source_text` copied as a
  verbatim substring of `creative_input_evidence`, and `scope=global|beat_specific`,
  `target_duration_seconds`, `coverage_strategy`, `strategy_source`, a non-empty
  `director_decision_rationale`, `strategy_request_evidence` when the strategy was directly
  requested by the user, and
  `director_skill=open-video`;
- ordered `coverage_units`, each with `unit_id`, `duration_seconds`, finite `beat_function`,
  `objective`, `open_state`, `close_state`, finite `shot_scale`, finite `camera_treatment`,
  `camera_intent`, `visible_change`, finite `transition_out`, and `constraint_ids`;
- distinct objectives and visible changes; adjacent ordinary multi-Shot units should vary finite
  beat, scale, and camera-treatment categories when that improves coverage, but repetition is
  Director guidance rather than a validation failure; every global constraint ID must bind to
  every unit, while every beat-specific constraint ID must bind to at least one unit.

Validate the evidence before downstream authoring:

```bash
python .agents/skills/open-video/scripts/validate_director_coverage.py <coverage.json>
```

结构校验只有一份实现（`ai_video.production.director_coverage`），本脚本仅加 open-video 作者检查。
通过后把 exact coverage 作为 content-addressed authoring input 封存进 Project／Shot provenance，
并在该 Shot 的 `generation_intent.reference_planning` 写明判断结果：`facets`、参考职责
（anchors／events／selections）、`director_coverage={coverage_hash, unit_id}`。机位移动时至少写一个
`composition` event，用 `visual_state`／`purpose` 说明这次移动让观众看见什么、为什么现在看；
编译器会要求这两句进入实际 prompt。新生成时程序只核对这些声明存在、bytes 已封存且 unit 存在，
不评判创作好坏；观感由用户判断，结构验证不证明创作质量。电商镜头的导演层是
`ecommerce-ad-workflow` 的 AdCreativePlan，不写本 coverage 绑定；剧情广告借用本 Skill 方法时同样如此。

### Requirement-semantics handoff

Schema v3 remains the legacy coverage format and is read under its original rules. New Director
handoffs use schema v4: in addition to the same request and coverage fields, include an
`intent_items` inventory and all five `intent_groups`, even when a group is empty:

- `must_happen`: observable result needed for the approved goal.
- `must_not_happen`: result that would break narrative, quality, continuity, or an explicit user
  constraint.
- `preferred_performance`: a preferred performance or camera treatment for which a reasonable
  alternative can still satisfy the goal.
- `timing_targets`: a time target with `target_kind=delivery_constraint` or
  `target_kind=generation_margin`.
- `acceptable_variation`: a permitted variation linked to the result it must preserve.

Each `intent_items` entry has a stable `intent_item_id`, a single atomic `statement`, an `origin`
of `explicit_user`, `director_choice`, or `repair_margin`, non-empty `source_refs`, and explicit
`related_intent_ids` where it depends on another intent. A source reference carries the exact
`source_hash`, `locator`, source `intent_item_id`, verbatim `quote`, and `origin`; `fixed` is
optional. For `explicit_user`, quote the raw creative input verbatim and bind its SHA-256 to that
exact input. Do not describe a Director-written statement as user evidence. The same source intent
may support separately split performance and timing atoms, but an atom must not be copied into
conflicting groups.

`intent_groups` bind every inventory item by ID. Group entries are `{ "intent_item_id": "..." }`,
while a timing entry also includes its `target_kind`. `acceptable_variation` must name the result it
preserves through `related_intent_ids`. A `generation_margin` must be a `repair_margin` intent and
must point one-way to an original non-margin target; it cannot become an acceptance predicate by
being precise or by appearing in a prompt.

For example, a compound brief such as “the courier holds the sealed key at the delivery cut, no
phone appears, keep identity continuous, use natural hand motion, and reach the pose by 2.7s”
needs separate source-bound atoms for delivery state, phone absence, continuity, natural motion,
and timing. Do not turn the whole sentence, or a recipe margin, into one hard criterion.

Director coverage only records intent and suggested classification. Before any intent can enter the
QA acceptance inventory, the QA acceptance owner must independently approve its `hard_basis`,
predicate, stage, tolerance, measurement, and proof. A hard atom needs an explicit user fixed
requirement, approved narrative result, accepted quality/continuity or cut contract, or applicable
production contract, plus the result it protects and the proof boundary. If a fixed user constraint
conflicts with a proposed variation, return it to authoring/QA instead of weakening it. Prompt
wording, historical observations, Provider recipes, and generation margins never grant that
authority.

`VIDEO_EXTEND`, FLF2V, a terminal-frame handoff, `no cut`, and `uninterrupted` are continuity or
execution treatments, not the Director decision. They are valid only when the selected strategy is
`single_take`; if that strategy has multiple evolving internal coverage units, every non-final
transition must remain continuous. `multi_shot` requires at least two ordered units and cut-class
non-final transitions. `strategy_source=user_requested` requires direct user evidence;
`strategy_source=agent_directed` requires no invented user evidence. Within the authorized design
scope, Director optimization may
expand gaps or restructure a draft, but must preserve explicit user constraints and disclose its
own decisions through the rationale. Selected-source reproduction does not become optimization
merely because its source has not yet been imported as an approved project artifact. An already
approved Shot does not re-enter this validator unless the task changes its creative intent or coverage.
Internal enums, validation output and serialized Shot/coverage fields must not be mechanically
appended to the model prompt. Review the exact generation input and source diff before submission;
keeping the original quote inside a longer rewritten prompt does not prove faithful reproduction.

The validator proves declared-inventory structure, verbatim source anchoring, and binding
completeness; it does not prove exhaustive constraint extraction or natural-language entailment.
Before Shot approval, the Agent must first compare raw evidence against the declared inventory for
unextracted explicit constraints, then compare the declared inventory against planned coverage for
omissions, reversals, or unauthorized reinterpretation.

**Carry the meaning through authoring.** Before submission, trace the decisive action, relation or
reveal from coverage into Canvas direction / `Shot.intent`, then the selected `generation_intent`
or preserved source and the actual native preview. Prose in `Shot.intent` alone does not guarantee
that it reaches the model. Identify where the meaning is expressed; matching IDs or retaining a
quote elsewhere is insufficient. If “tries to sit but is blocked” becomes “leans forward and stands
still”, fix the authoring handoff. Do not ask the Compiler to invent the missing action. Check that
the existing QA owner has not reduced the necessary result to an easier incidental gesture;
preferences and generation margins still require the classification above.
