# AI-VIDEO 项目优化 Spec

Status: active
Owner: AI-VIDEO production workflow
Related contract: `docs/ai-video/production-operating-contract.md`

## 1. 目标和适用范围

本 Spec 给所有 Agent 使用。它规定各层输入、证据、三态判定、下一路由、owner，以及生产阶段如何前进、何时切换、何时算过拟合和完成。

首要目标是交付真实、可观看、正常速度、带声音的 MP4。工程、Agent、queue、receipt 和技术 PASS 都是证据，不能替代成片。

项目有三条线。交付线负责下一条真实 MP4。能力线从多个独立样本提炼能力，不阻塞单次交付。治理线负责资产、预算、permit、receipt、恢复和激活。

## 2.1 测试模型与生产模型

当前测试和 pilot 默认使用 **Seedance 2.6 Flash**。它用于验证 reference、coverage、request 编译、媒体落盘、Unit QC 和修复循环。

测试模型通过不等于生产资格通过：

- 测试模型的能力、价格、分辨率、音频和时长必须按当前 provider profile 重新核对。
- 任何从测试模型得出的视觉或连续性结论，只对绑定的 exact artifact 有效，不能直接升级为全局能力。
- 生产模型或版本变化时，必须重新编译 request、重核对 capability/quote/permit，并重新走对应 Gate。
- 不允许因为测试模型已经通过而跳过 preview approval、provider preflight、exact MP4、Unit QC 或 human acceptance。

## 2. Gate 分类与三态

- **Hard Gate** 失败会阻断后续依赖动作。资产身份、项目意图、Director/Coverage、Reference Approval、Prompt/Compile 核心绑定、Provider 前置、媒体落盘、单元内容与连续性、Final Assembly、assembled GMI、人审属于 Hard Gate。
- **Advisory** 提供诊断和选择依据，不单独阻断交付。会话摘要、MotionEvidence 运动量化、style lint、单镜 Gemini 观察和 Rough-cut 属于 Advisory。
- **Recovery Gate** 只处理异常态。Provider UNKNOWN、工具不可用、receipt 漂移和 durable state 不一致必须进入 Recovery，不能混入普通 PASS/FAIL，也不能自动 retry。

每层只能返回 `PASS`、`FAIL` 或 `NOT_EVALUATED`。

- `PASS` 必须有当前 exact artifact、fresh receipt、owner 证明，且所有 required 项满足。
- `FAIL` 表示当前证据已证明要求不满足。
- `NOT_EVALUATED` 表示缺证、过期、identity drift、工具不可用或无法判断。
- 同一批同时有 FAIL 和 NOT_EVALUATED 时，FAIL 优先。NOT_EVALUATED 不能把已证实 FAIL 降级成证据缺口。

## 3. Gate 矩阵

每层必须记录 input、required receipt、owner、PASS condition、FAIL condition、NOT_EVALUATED condition、FAIL route 和 NOT_EVALUATED route。

| 层 | 必需输入和回执 | Owner | PASS | FAIL | NOT_EVALUATED | FAIL route | NOT_EVALUATED route |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 会话协议（Advisory） | 用户目标、production unit、exact candidate、状态摘要 | Parent | 目标和下一真实媒体动作可恢复 | 目标冲突或执行禁止动作 | 缺摘要或上下文漂移 | 回用户方向 | 补摘要，停止扩展 Agent |
| 资产 | Registry、Manifest、path、bytes、mime、size、SHA、source closure | Registry/Asset owner | canonical containment 且 bytes/SHA 一致 | 错字节、篡改、非法路径 | 缺文件、来源不明、identity drift | 资产隔离修复 | evidence repair / 重新导入 |
| 故事/状态意图 | approved story、角色、道具、项目级因果和跨镜状态 | Parent + ProductionProject | 项目级目标和状态封存 | 故事因果与用户目标冲突 | 缺批准意图或状态定义 | 回 story/intent | 补 authoring |
| Director/Coverage | 剧情 coverage 或电商 `AdCreativePlan`、objective、open/close、visible change、camera、transition、constraints、rationale | Director | 领域结构可执行且 validator 通过 | schema、unit 或领域分支不成立 | 缺 coverage/AdCreativePlan 或创作判断 | 回 Director/Plan | 补导演证据 |
| Reference package | coverage 声明的 required typed roles、asset SHA、shot/unit binding、package hash | Reference owner | 所需职责齐全，generic 不能冒充 typed，bytes 一致 | 错 asset、角色绑定错、输入漂移 | 缺职责、bytes 或 package | reference repair | evidence repair，停在 PREPARED |
| Prompt/Compile | model/version、reference package hash、reference order、native prompt、compiled/actual request hash | Selected adapter | 核心版本、token、order、request hash 一致 | compiled drift、版本/token/order 错 | 缺编译、能力或 actual request | compile repair | 补编译预检 |
| Preview approval | package hash、compiled request hash、用户 quote、批准范围 | User review owner | 用户批准 package 与 compiled request 完全一致 | 用户拒绝或批准输入发生漂移 | 缺 approval、quote 或 hash | 回用户/Reference | 停在 PREPARED |
| Provider/执行 | profile、capability、quote、reservation、intent、egress、one-use permit | VideoGenerationService/Committer | 所有证据 fresh，同一 attempt 一次消费 | 明确拒绝或 known-no-effect | 任一前置缺失或过期 | 留档后 bounded repair，新 intent/permit | 停在 PREPARED |
| Provider UNKNOWN（Recovery） | submit outcome、task id、permit 消费态、recovery receipt | Committer/Recovery owner | 已核清 known outcome | 已核清 known-no-effect | 是否提交/是否扣费无法确认 | canonical recovery，禁止 retry | `UNKNOWN_RECOVERY_REQUIRED` |
| 媒体落盘 | exact MP4、fetch receipt、duration、fps、resolution、audio metadata | Fetch/Media owner | bytes 可解码，fetch receipt 与 SHA 一致 | 解码失败、媒体损坏、规格不符 | 缺 fetch、SHA 或工具不可用 | 保留失败片，停止承接镜头 | evidence repair |
| 单元内容与连续性 | exact MP4、Shot intent/rubric、required IDs、前序 end-state、video-analysis、state、单元级关键 audio | video-analysis + QA owner | required 内容、状态、关键音频均 PASS | 当前媒体已证明动作/状态/音频不满足 | MCP 不可用、缺证、过期、SHA drift | 单变量 bounded repair；同链两次后 deterministic 或换单元 | `EVIDENCE_REPAIR_FIRST` |
| MotionEvidence（Advisory） | exact MP4、motion receipt、artifact SHA | QA owner | 量化结果可解释且绑定 SHA | 量化指出运动不足 | 工具不可用或证据不完整 | 作为诊断输入，不单独决定生成 | 保留 advisory |
| Shot adoption | accepted Shot、逐镜 Gate、source revision、adoption receipt | ProductionStateCommitter | Shot 被明确采用，允许进入 ResolvedTimeline | Shot 被拒绝或已知回归 | 缺 adoption receipt 或前序证据 | bounded repair 或替换 Shot | evidence repair，禁止组装 |
| Final Assembly | ResolvedTimeline、CompositionSpec、HyperFrames、assembly receipt、baseline | Composition owner | 接点、重复、逆向、字幕、声音连续且无回归 | 已证明组装错误或 PASS→FAIL 退化 | 未渲染、receipt 缺失、工具不可用 | assembly repair | evidence repair |
| GMI assembled | Final Assembly exact MP4、isolated scope、assembled、context=false、model/seat/run provenance | GMI owner | final assembled SHA、来源、observations、verdict PASS | Gemini 明确 FAIL | runner 失败、缺 provenance、scope 不明 | agent repair；同链两次后 deterministic | `EVIDENCE_REPAIR_FIRST` |
| 人工终审 | final MP4、reviewer、fresh viewed_at、full playback、1x、audio、GO 或 waiver | User review owner | fresh human GO 绑定 final SHA | 人工 NO-GO | 缺回执、过期、抽帧冒充全片、未听音频 | bounded repair 或回 Director | 补 full playback，停在 USER_ACCEPTED 之前 |
| P2 激活 | all upstream receipts、Manifest、final acceptance、activation binding | Unique committer | wrapper 通过且 canonical state 完整 | validation/activation 拒绝 | 上游任一证据未齐 | canonical recovery | 禁止直调 activation |

## 4. 状态机与完成等级

### DRAFT

只有方向、资产或初步 coverage。不得提交 Provider。

### PREPARED

资产、项目意图、Director coverage、typed reference package、compiled request 和 provider preflight 齐全。还没有用户 approval，不得提交。

### APPROVED

用户 preview approval 已绑定 package hash、compiled request hash、quote 和批准范围。重新 reopen compiled request，任何漂移回 PREPARED。

### SUBMITTED

durable intent、reservation、one-use permit、actual request hash 和 submit receipt 齐全。UNKNOWN 不得进入 GENERATED。

### GENERATED

exact MP4、fetch receipt、SHA 和 decoded metadata 齐全。

### UNIT_REVIEWED

单元内容与连续性 required PASS。MotionEvidence 按 coverage 声明决定是否为 Hard Gate。

### ADOPTED_FOR_COMPOSITION

唯一 committer 已采用通过 Gate 的 Shot，封存 source revision/adoption receipt。此状态允许进入组装，不等于激活。

### ASSEMBLED

Final Assembly 已完成，拥有 ResolvedTimeline/HyperFrames 和 assembly receipt。Rough-cut 不属于此状态。

### GMI_REVIEWED

assembled GMI 在 Final Assembly 之后完成，并绑定 final assembly SHA。

### UNVERIFIED_REVIEW_ONLY

因 GMI 或 video-analysis 工具不可用而生成的审看片，只用于用户方向判断，不能进入 USER_ACCEPTED、DELIVERED_MEDIA 或 ACTIVATED。

### USER_ACCEPTED / USER_WAIVED

USER_ACCEPTED 需要 fresh human GO、full playback、1x、audio reviewed 和 final SHA。USER_WAIVED 只能由用户对具体 SHA、具体偏差和原话显式豁免，必须保留原 FAIL，不能豁免资产真实性、UNKNOWN、permit 账务或 Rough-cut 禁止规则。

### DELIVERED_MEDIA / ACTIVATED

DELIVERED_MEDIA 是 P0/P1 交付目标。ACTIVATED 是 P2 系统状态，只在需要系统入库或发布时执行。

## 5. 交付主线与能力支线

### 5.1 交付主线

| 阶段 | 进入条件 | 下一阶段 | 失败时 |
| --- | --- | --- | --- |
| S0 目标锁定 | 用户方向、规格、验收人、预算、stop condition | 唯一 unit、success question、next_action | 回用户方向 |
| S1 单元准备 | 资产、故事、Director、Reference、Compile | preview approval、provider preflight | 回资产/Director/Reference |
| S2 有界生成 | fresh profile、quote、reservation、intent、permit | MP4、fetch、SHA、解码齐全 | 留档 known outcome |
| S3 单元评审 | exact MP4 | UNIT_REVIEWED | evidence repair 或 bounded repair |
| S4 镜头采用 | UNIT_REVIEWED + adoption receipt | ADOPTED_FOR_COMPOSITION | 取消采用或修复 |
| S5 Final Assembly | adopted units 齐全 | ASSEMBLED | assembly repair |
| S6 GMI + Human | ASSEMBLED | GMI_REVIEWED + USER_ACCEPTED/USER_WAIVED | evidence repair、bounded repair 或 NO-GO |
| S7 Delivered Media | USER_ACCEPTED 或允许的 USER_WAIVED | DELIVERED_MEDIA | 补 canonical evidence |
| S8 Activated | DELIVERED_MEDIA 且需要发布 | ACTIVATED | canonical recovery |

GMI 工具不可用时，可以生成 `UNVERIFIED_REVIEW_ONLY` 供用户判断方向，但不能跳过 GMI 进入 DELIVERED_MEDIA。

### 5.2 能力支线

能力支线不阻塞交付主线。

- C1 独立复现：至少 3 个独立 artifact SHA 通过同一能力 rubric，覆盖至少 2 类 `shot class`，其中至少 1 个通过 artifact 来自未参与参数或 prompt 选择的 held-out `shot class` 或状态链。每个 artifact 必须有独立 source/reference/state chain，并保留同一能力标准下的失败基线或负例对照。
- C2 能力采纳：C1 完成后，回归测试、Spec/Skill 更新、独立 review、用户 exact confirmation 和 owner 验证全部完成，才可 `ADOPTED`。

失败基线或负例对照可以来自同批实验或既有 exact experiment，不计入 3 个通过样本的数量。至少保留 1 组同一能力标准下的失败基线或负例，不要求每个通过样本都配对失败样本，但不得只保留成功样本。

单个样本成功只代表该 exact artifact SHA，标记为 `LOCAL_ONLY`，不能据此采纳共享能力。

### 5.3 机器策略门

`src/ai_video/production/optimization_policy.py` 是 C1/C2 的唯一机器策略 owner。`cloud` 生成、Gemini 盲审和 Codex/owner 记录都只能提供候选证据，不能直接产生能力采纳结论。

- `evaluate_c1` 要求至少 3 个通过同一 rubric 的独立 artifact，覆盖至少 2 类 `shot_class`，包含至少 1 个 held-out 通过 artifact，且 source/reference/state chain 均独立。失败基线或 negative control 必须额外保留，不能计入 3 个通过样本。
- `evaluate_c2` 只有在 C1 通过，并且 C2 receipt 绑定同一 `capability_id`、`change_digest`、`policy_version`、`policy_digest`、`cohort_digest`，同时 regression tests、Spec/Skill 更新、独立 review、用户确认和 owner 验证的 receipt hash 全部存在时，才返回 `can_adopt=true`。
- 策略结果携带 `policy_version` 和 `policy_digest`。版本或摘要不匹配时拒绝读取。
- 缺字段、复用 artifact、复用链、rubric 不一致、没有 held-out 或没有失败基线时 fail closed。结果只能是 `NOT_EVALUATED`、`FAIL` 或 `LOCAL_ONLY`，不能晋级。
- PASS 候选的 Gemini receipt 必须绑定同一 exact artifact SHA 和 blind assembled scope。负例不得复用 PASS artifact SHA。
- Gemini 继续保持 blind。它只返回当前 exact assembled MP4 的结构化观察，过拟合和采纳判断在 Gemini 之外完成。

标准入口是 `python scripts/quality_cohort_admission.py <matrix.json> --required-styles 3 --required-shot-classes 2 --c2-evidence <c2.json>`。省略这两个参数时，CLI 仍使用 `required_styles=3` 和 `required_shot_classes=2` 的运行时默认值。没有该门的 `can_adopt=true` 结果，不得更新共享 Spec/Skill 或标记 `ADOPTED`。

assembled control-plane 的 `run_assembled_gmi_gate.py` 和 live `auto_production_gate.py` 会自动设置 `require_optimization_evidence=true`。`evaluate_auto_production()` 在现有 GMI、assembly、motion、state 路由前调用 `evaluate_single_candidate`，缺失或漂移统一进入 `evidence_repair`。这条主链不接受手动跳过该门的 assembled 结果。

## 6. 推进、过拟合和换方向

### 6.1 进入下一阶段

同时满足：required receipts 全部存在，绑定同一 exact artifact 或阶段输入 hash，没有未关闭的 FAIL/NOT_EVALUATED/UNKNOWN/stale，且 `next_action` 指向下一条真实媒体动作。测试通过、queue completed、工程模块完成和 Agent 报告 ready 不能单独触发阶段转换。

### Reason-code mapping

| reason code | 类别 | verdict / scope | next_route |
| --- | --- | --- | --- |
| `OVERFIT` | 过拟合 | `verdict=FAIL, scope=LOCAL_ONLY` | 换独立 `shot class`，禁止 C1/C2 晋级 |
| `SHARED_INPUT` | 归因不足 | `verdict=PASS 或 FAIL, scope=LOCAL_ONLY` | 补独立 source/reference/state chain |
| `N=1` | 归因不足 | `verdict=PASS 或 FAIL, scope=LOCAL_ONLY` | 补独立 artifact |
| `CONFOUNDED` | 归因不足 | `verdict=PASS 或 FAIL, scope=LOCAL_ONLY` | 有界重测，固定 controls |
| `INVALID_PROVENANCE` | 证据无效 | `verdict=NOT_EVALUATED` | `evidence_repair` |
| `PROXY_METRIC` | 归因不足 | `verdict=PASS 或 FAIL, scope=LOCAL_ONLY` | 补 full Unit QC 或人工全片证据 |
| `NO_NEW_ARTIFACT` | 未收敛 | `verdict=NOT_EVALUATED` | `STOP`，重新规划真实媒体动作 |
| `NON_CONVERGED` | 未收敛 | `verdict=FAIL` | 换单元、确定性编排或重新进入 S0 |

`LOCAL_ONLY` 是独立的 scope 字段，不替代 `PASS`、`FAIL` 或 `NOT_EVALUATED` verdict。一个 exact artifact 可以是 `verdict=PASS, scope=LOCAL_ONLY`，但不得据此晋级 C1/C2。

### 6.2 过拟合（OVERFIT）

过拟合指一条策略、参数或能力在已见样本上成功，换到独立且未见的 `shot class` 或状态链后失效，并且失败依赖已见样本的特殊特征。只有看到这种独立样本上的反差，才可称为已证实过拟合，reason code 使用 `OVERFIT`，verdict 为 `FAIL`，scope 为 `LOCAL_ONLY`。

缺少独立样本时不能推出通用能力。共用 source bytes、母参考或状态链时，标记 `LOCAL_ONLY`，reason code 使用 `SHARED_INPUT`。

### 6.3 证据无效（EVIDENCE_INVALID）

stale、跨 SHA、手写或无法重开的 receipt，以及 source identity 不匹配，均属于证据无效。它们不能支持质量结论或阶段推进，使用 `INVALID_PROVENANCE`，状态保持 `NOT_EVALUATED`。

### 6.4 归因不足（ATTRIBUTION_INSUFFICIENT）

一次尝试同时改变多个变量、只有一个候选通过，或用运动量化、montage、rough-cut 证明连续性，均不足以归因或覆盖目标能力。分别使用 `CONFOUNDED`、`N=1` 或 `PROXY_METRIC`。这里的 `N=1` 指只有一个候选或一个 exact MP4 通过，结论只限于该 artifact。exact artifact 仍可按当前 rubric 记录，但策略结论只能标记 `LOCAL_ONLY`，不能更新共享 Spec、Skill 或 Provider profile。

### 6.5 未收敛（NON_CONVERGED）

没有新的 exact MP4 或 required receipt，只增加 Agent、审计、queue 或代码时，标记 `NO_NEW_ARTIFACT`。同一失败链连续两次独立有界修复仍未改变失败模式，连续两轮 `NO_NEW_ARTIFACT`，或两次修复出现失败模式震荡或退化（例如 A→B→A）时，标记 `NON_CONVERGED`。这表示当前修复路径没有收敛，不能继续以同一结构消耗预算或上下文。

### 6.6 换方向

同一 state chain 两次独立 FAIL；`NON_CONVERGED` 已触发；修复成本超过新 5–8 秒单元的完整验证成本；需要同时改三项以上变量；或 reference/permit/source identity/故事状态无法重开时换方向。旧片标记 `diagnostic_only`，保留证据，重新进入 S0。

## 7. 优化过程中必须做的停止/合并/降级/删除判断

优化不是把所有步骤都执行一遍。每完成一个阶段或收到一份新证据，必须做一次流程决策，并记录 `decision`、`reason`、`evidence`、`next_action` 和 `removed_steps`。

### 7.1 继续（CONTINUE）

只有在新增步骤会产生新的 exact MP4、新的 required receipt、或能解除当前明确 blocker 时才继续。

### 7.2 合并（COMBINE）

两个步骤检查同一输入、给出同一结论、失败后走同一路由时合并为一个 owner 和一个 receipt。典型例子是逐镜 video-analysis、state 和单元级音频，统一为 Unit QC。

### 7.3 降级（ADVISORY）

步骤只提供评分、观察、建议或模型解释，却不会改变 next_route 时，降为 Advisory。Advisory 可以失败，但不能阻断真实媒体，也不能升级为 PASS。

### 7.4 停止（STOP）

出现以下任一项，停止当前步骤链并切换到明确 next_route：

- 两次运行没有产生新媒体或新证据。
- 同一 state chain 连续两次独立 FAIL。
- 新步骤只增加 Agent、queue、receipt 模板或审计文字。
- 结果依赖 stale、跨 SHA、unknown 或不可重开的输入。
- 当前步骤无法改变生产状态，却继续消耗时间、预算或上下文。
- 继续执行会绕过 asset、permit、UNKNOWN 或人工验收底线。

停止必须产生一个 `stop_reason`，不能停在无主的等待状态。

### 7.5 删除或退役（REMOVE / RETIRE）

以下对象必须从 active workflow 删除或标记 retired，原始 evidence 保留在 archive：

- 连续两个周期没有改变 next_route 的 Gate。
- 已被另一个 receipt 完整覆盖的重复格式。
- 只服务单个候选、不能跨独立样本复用的特殊规则。
- 已被新 workflow 取代的阶段名、状态名或 queue action。
- 只产生工程 PASS、没有真实媒体或 required receipt 的 Agent 任务。

删除前必须写 `replacement` 和 `removal_reason`。删除的是 active workflow 步骤，不是历史 MP4、失败片或原始回执。

### 7.6 每轮优化的硬问题

每轮结束必须回答：

1. 这轮产生了新 MP4 或新 required receipt 吗？
2. 哪个 Gate 的 next_route 发生了变化？
3. 哪些步骤被合并、降级、停止或删除？
4. 下一条真实媒体动作是什么？

如果四个问题不能回答，优化轮次不计入项目进度。

## 7. 测试要求

每层需要 PASS、FAIL、缺字段、错 SHA、stale receipt 夹具，适用时加入 path drift、source replacement、工具不可用。必须覆盖跨媒体 state、generic reference、compiled drift、手写 GMI、sampled frames 冒充 full playback、伪造 human GO、UNKNOWN retry、queue completed 冒充质量 PASS，以及状态机转换测试。

## 8. Gemini 审查边界与反过拟合

Gemini review 已写入本规范，职责是独立观察观众是否看懂、哪里困惑、哪里存在动作或状态阻断。Gemini 不是导演、不是 Provider、不是修复器，也不是全局 workflow 决策者。

- Gemini FAIL 必须先与当前 UnitBrief、video-analysis、state 或人工观察做根因对照，不能只凭一句观察就改 prompt 或重生成。
- Gemini PASS 不会自动晋级、激活、admit cohort 或替代 human GO。
- Gemini FAIL 不会自动要求做一条“迎合 Gemini”的视频。只有当 finding 对应已批准的 required intent/coverage 时，才进入 bounded repair。
- 同一 Gemini finding 最多触发两次有界修复。两次仍失败就换单元、换结构或 deterministic fallback。
- 单个 Gemini review 不能修改共享 Spec、Skill、Provider profile 或 Gate。共享规则变化必须经过 C1 独立样本和 C2 review。
- Gemini 工具不可用时可以生成 `UNVERIFIED_REVIEW_ONLY` 审看片，但不能把工具缺失变成 PASS，也不能阻止用户仅作方向判断。
- Gemini review 只绑定当前 exact artifact SHA。旧 review、跨 SHA review 和无法重开的 response 一律无效。

## 8. 当前实现边界

以下是 P1 目标，不能写成现网已经自动保护：HumanReviewGo 的 full_av_1x/audio_reviewed/freshness、StateTransitionEvidence/MotionEvidence artifact SHA、GMI provenance、结构化 audio receipt、state NOT_EVALUATED evidence_gap、queue owner/token/lease/CAS、生产入口统一 auto gate。

## 9. 完成定义

DELIVERED_MEDIA 必须具备最终 MP4、canonical manifest、exact SHA、reference/coverage/compile/provider intent/permit 可重开、required shot receipts、assembled GMI、正常速度带声音 human GO、final acceptance 和下一方向/closeout。ACTIVATED 是额外 P2 状态。缺任一项不能称为完成。

## 11. Spec–Plan 联动契约

Spec 和 Plan 是同一个状态机的两个视图，不能各自定义一套阶段。

- **Spec** 定义允许的状态转移、Hard Gate、PASS/FAIL/NOT_EVALUATED、owner、禁止跳转和完成条件。
- **Plan** 只定义当前动作、证据路径、next_action、next_route 和 stop_reason。
- Plan 不能创造 Spec 没有的状态或完成词。Spec 变化后，Plan 必须同步更新。
- Plan 发现缺少规则时，先回 Spec 补规则，再回 Plan 写动作。

### 统一阶段矩阵

| stage_id | Spec 进入条件 | Plan 执行动作 | required output | 允许下一状态 | 缺口路由 |
| --- | --- | --- | --- | --- | --- |
| `A_PREP` | DRAFT，目标/Unit/预算明确 | UnitBrief、assets、coverage、typed refs、compiled request、preview approval | job_spec、approval hash、compiled hash | `B_GENERATE` | 回资产/Director/Reference，保持 PREPARED |
| `B_GENERATE` | APPROVED 且 provider preflight fresh | 提交一个 unit、消费一个 permit、取回 MP4 | submit/fetch receipt、exact MP4 SHA | `C_UNIT_QC` | UNKNOWN recovery；known-no-effect 留档；成功进入 QC |
| `C_UNIT_QC` | GENERATED 且媒体可重开 | 一次绑定 SHA 的 Unit QC，必要时单变量修复，随后由唯一 committer 完成 Shot adoption | unit QC、state/audio receipt、motion advisory、source revision/adoption receipt | `ADOPTED_FOR_COMPOSITION` 或回 `B_GENERATE` | evidence repair；同链两败换方向 |
| `D_ASSEMBLE` | 所有依赖单元已 `ADOPTED_FOR_COMPOSITION` | timeline/HyperFrames、Assemble QC、assembled GMI、1x 人审 | final SHA、assembly/GMI/human receipt | `E_DELIVER` | assembly repair 或 bounded repair |
| `E_DELIVER` | USER_ACCEPTED 或允许的 USER_WAIVED | canonical manifest、closeout；需要发布时再 activation | `DELIVERED_MEDIA` 或 P2 `ACTIVATED` | closeout / publish | canonical recovery |

每次 Plan 更新必须写 `stage_id`、`current_gate`、`current_unit`、`current_artifact_sha`、`required_receipts`、`next_action`、`next_route`、`stop_reason`。

## 10. 审阅依据

本 Spec 合并了成熟生产线事实，以及真实 Agy/Gemini 审阅和 Claude company2 审阅。Claude 审阅实际指出了激活顺序、DRAFT、USER_WAIVED、known-no-effect recovery、用户覆盖出口和 rough-cut/Final 分层问题，均已合并。
