# AI-VIDEO 项目优化 Spec

Status: active
Owner: AI-VIDEO production workflow
Related contract: `docs/ai-video/production-operating-contract.md`

## 1. 目标和适用范围

本 Spec 给所有 Agent 使用。它规定各层输入、证据、PASS/FAIL/NOT_EVALUATED、下一路由、owner，以及生产阶段如何前进、何时切换、何时算过拟合和完成。

首要目标是交付真实、可观看、正常速度、带声音的 MP4。工程、Agent、queue、receipt 和技术 PASS 都是证据，不能替代成片。

项目有三条线。

- **交付线**负责下一条真实 MP4。
- **能力线**从多个独立样本提炼可复用能力，不阻塞单次交付。
- **治理线**负责资产、预算、permit、receipt、恢复和激活。

交付线永远优先。没有下一条真实媒体动作的会话，不得开始泛化审计或 Agent 扩容。

## 2. Gate 分类

### 2.1 Hard Gate

Hard Gate 失败会阻断后续依赖动作。包括资产身份、故事/状态意图、Director/Coverage、Reference Approval、Prompt/Compile 核心绑定、Provider 前置、媒体落盘、单元内容连续性、Final Assembly、assembled GMI、人审和 P2 activation。

### 2.2 Advisory

Advisory 提供诊断和选择依据，不单独阻断交付。包括会话摘要、MotionEvidence 运动量化、native style lint、单镜 Gemini 观察和 Rough-cut 审看。Advisory 仍必须保留结果，不能升级成 PASS。

### 2.3 Recovery Gate

Recovery Gate 只处理异常态。Provider `UNKNOWN`、工具不可用、receipt 漂移和 durable state 不一致都进入 Recovery，不能混入普通 PASS/FAIL 流程，也不能自动 retry。

## 3. Gate 矩阵

每层只能返回 `PASS`、`FAIL` 或 `NOT_EVALUATED`。每层必须记录 input、required receipt、owner、PASS condition、FAIL condition、NOT_EVALUATED condition、FAIL route 和 NOT_EVALUATED route。

| 层 | 输入与 required receipt | Owner | PASS | FAIL | NOT_EVALUATED | FAIL route | NOT_EVALUATED route |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 会话协议（Advisory） | 用户目标、production unit、exact candidate、状态摘要 | Parent | 目标和下一真实媒体动作可恢复 | 目标冲突或执行禁止动作 | 缺摘要或上下文漂移 | 回用户方向 | 补摘要，停止扩展 Agent |
| 资产 | Registry、Manifest、path、bytes、mime、size、SHA、source closure | Registry/Asset owner | canonical containment 且 bytes/SHA 一致 | 错字节、篡改、非法路径 | 缺文件、来源不明、identity drift | 资产隔离修复 | evidence repair / 重新导入 |
| 故事/状态意图 | approved story、角色、道具、项目级因果和跨镜状态 | Parent + ProductionProject | 项目级目标和状态封存 | 故事因果与用户目标冲突 | 缺批准意图或状态定义 | 回 story/intent | 补 authoring |
| Director/Coverage | 剧情 coverage 或电商 `AdCreativePlan`、objective、open/close、visible change、camera、transition、constraints、rationale | Director | 对应领域结构可执行且 validator 通过 | schema、unit 或领域分支不成立 | 缺 coverage/AdCreativePlan 或创作判断 | 回 Director/Plan | 补导演证据 |
| Reference Approval | coverage 声明的 required typed roles、asset SHA、shot/unit binding、package、approval hash | Reference owner | 所需职责齐全，禁止 generic 冒充 typed，bytes/approval 一致 | 错 asset、角色绑定错、approval 输入漂移 | 缺职责、approval、bytes、package | reference repair | evidence repair，停在 PREPARED |
| Prompt/Compile | model/version、reference approval hash、reference order、native prompt、compiled/actual request hash | Selected adapter | 核心版本、token、order、request hash 一致 | compiled drift、版本/token/order 错 | 缺编译、能力或 actual request | compile repair | 补编译预检 |
| Provider/执行 | profile、capability、quote、reservation、intent、egress、one-use permit | VideoGenerationService/Committer | 所有证据 fresh，同一 attempt 一次消费 | 明确拒绝或 known-no-effect | 任一前置缺失或过期 | 留档后 bounded repair，新 intent/permit | 停在 PREPARED |
| Provider UNKNOWN（Recovery） | submit outcome、task id、permit 消费态、recovery receipt | Committer/Recovery owner | 已核清 known outcome | 已核清 known-no-effect | 是否提交/是否扣费无法确认 | 进入 canonical recovery，禁止 retry | `UNKNOWN_RECOVERY_REQUIRED` |
| 媒体落盘 | exact MP4、fetch receipt、duration、fps、resolution、audio metadata | Fetch/Media owner | bytes 可解码，fetch receipt 与 SHA 一致 | 解码失败、媒体损坏、规格不符 | 缺 fetch、SHA 或工具不可用 | 保留失败片，停止承接镜头 | evidence repair |
| 单元内容与连续性 | exact MP4、Shot intent/rubric、required IDs、前序 end-state、video-analysis、state、单元级关键 audio | Project-local video-analysis + QA owner | required 内容、状态、关键音频均 PASS | 当前媒体已证明动作/状态/音频不满足 | MCP 不可用、缺证、过期、SHA drift | 单变量 bounded repair；同链两次后 deterministic 或换单元 | `EVIDENCE_REPAIR_FIRST` |
| MotionEvidence（Advisory） | exact MP4、motion receipt、artifact SHA | QA owner | 量化结果可解释且绑定 SHA | 量化指出运动不足 | 工具不可用或证据不完整 | 作为诊断输入，不单独决定生成 | 保留 advisory，不能阻断无动作声明的静镜 |
| Final Assembly | ResolvedTimeline、CompositionSpec、HyperFrames、assembly receipt、baseline | Composition owner | 接点、重复、逆向、字幕、声音连续且无回归 | 已证明组装错误或 PASS→FAIL 退化 | 未渲染、receipt 缺失、工具不可用 | assembly repair | evidence repair |
| GMI Assembled | Final Assembly exact MP4、isolated scope、assembled、context=false、model/seat/run provenance | GMI owner | final assembled SHA、来源、observations、verdict PASS | Gemini 明确 FAIL | runner 失败、缺 provenance、scope 不明 | agent repair；同链两次后 deterministic | `EVIDENCE_REPAIR_FIRST` |
| 人工终审 | final MP4、reviewer、fresh viewed_at、full playback、1x、audio、GO | User review owner | fresh human GO 绑定 final SHA | 人工 NO-GO | 缺回执、过期、抽帧冒充全片、未听音频 | bounded repair 或回 Director | 补 full playback，停在 USER_ACCEPTED 之前 |
| P2 激活 | all upstream receipts、Manifest、final acceptance、activation binding | Unique committer | wrapper 通过且 canonical state 完整 | validation/activation 拒绝 | 上游任一证据未齐 | canonical recovery | 禁止直调 activation |

统一语义：`FAIL` 表示当前证据已经证明不满足。`NOT_EVALUATED` 表示缺证、过期、identity drift、工具不可用或无法判断。不能用投票、工程 PASS、旧 receipt、queue completed 或 Advisory 结果代替 Hard Gate。

## 4. 状态机与完成等级

### PREPARED

具备 asset identity、项目意图、Director coverage、typed reference package、preview approval、compiled request 和 current provider preflight。只表示准备完成。

### SUBMITTED

具备 durable intent、reservation、one-use permit、actual request hash 和 submit receipt。Provider UNKNOWN 不得进入 GENERATED。

### GENERATED

具备 exact MP4、fetch receipt、MP4 SHA 和 decoded metadata。

### UNIT_REVIEWED

单元内容与连续性 Gate 全部 required PASS。MotionEvidence 可以是 advisory，除非 coverage 明确要求运动证明。

### ASSEMBLED

Final Assembly 已完成，拥有 ResolvedTimeline/HyperFrames 和 assembly receipt。Rough-cut 不属于此状态。

### GMI_REVIEWED

assembled GMI 在 Final Assembly 之后完成，并绑定 final assembly SHA。

### USER_ACCEPTED

具备正常速度带声音 full-film review、fresh human GO、`full_av_1x=true`、`audio_reviewed=true` 和 final SHA 绑定。

### DELIVERED_MEDIA

具备 canonical manifest、playable final MP4、required receipts、final acceptance 和下一方向或 closeout。这个是 P0/P1 的交付目标。

### ACTIVATED

P2 状态，只能由唯一 committer 通过 activation wrapper 产生。系统 activation 不是普通单元交付的前置条件。

### 阻断状态

`NOT_EVALUATED`、`BLOCKED`、`UNKNOWN_RECOVERY_REQUIRED`、`FAILED_KNOWN_NO_EFFECT`、`REJECTED` 都不是完成状态。

## 5. 交付主线与能力支线

### 5.1 交付主线

| 阶段 | 目标 | 进入条件 | 进入下一阶段 | 失败时 |
| --- | --- | --- | --- | --- |
| S0 目标锁定 | 锁定一个 unit 和 success question | 用户方向、输出规格、验收人、预算边界 | 唯一 unit、stop condition、next_action | 回用户方向 |
| S1 单元准备 | 完成资产、故事、Director、Reference、Compile | required inputs 存在 | preview approval、compiled request、provider preflight | 回资产/Director/Reference |
| S2 有界生成 | 得到真实 exact MP4 | fresh profile、quote、reservation、intent、permit | MP4、fetch、SHA、解码齐全 | 留档、known outcome |
| S3 单元评审 | 判定单元动作和状态 | exact MP4 存在 | Unit Review 全 required PASS | evidence repair 或 bounded repair |
| S4 有界修复 | 只修一个可归因失败 | S3 有 FAIL 且 failure 可定位 | 新 MP4重新走S2/S3 | 同链第二次后换方向或 deterministic |
| S5 Final Assembly | 验证整片接点和声画 | required units 已 UNIT_REVIEWED | ASSEMBLED + Final Assembly receipt | assembly repair |
| S6 GMI + Human | 先 GMI assembled，再 1x 带声人工终审 | ASSEMBLED | GMI_REVIEWED + USER_ACCEPTED | evidence repair、bounded repair 或 NO-GO |
| S7 Delivered Media | 完成 P0/P1 交付 | USER_ACCEPTED | DELIVERED_MEDIA | 补 canonical evidence |
| S8 Activated | 只有需要系统入库/发布时执行 | DELIVERED_MEDIA | ACTIVATED | canonical recovery |

### 5.2 能力支线

能力支线不阻塞交付主线。它从已交付或已审查的独立样本开始：

- C1 独立复现：至少 3 个 distinct artifact SHA、独立 source/reference/state chain，并使用同一能力标准。
- C2 能力采纳：回归测试、Spec/Skill 更新、review 完成，用户或 owner 明确确认后才可标 `ADOPTED`。

单个样本成功只标 `LOCAL_ONLY`，不能升级共享能力。

## 6. 什么时候进入下一阶段

必须同时满足四项：

1. 当前阶段 required receipts 全部存在。
2. receipts 绑定同一 exact artifact 或明确的阶段输入 hash。
3. 没有未关闭的 FAIL、NOT_EVALUATED、UNKNOWN 或 stale receipt。
4. `next_action` 指向下一条真实媒体动作，不是新的泛化审计。

测试通过、queue completed、工程模块完成、Agent 报告 ready 都不能单独触发阶段转换。

## 7. 什么时候算过拟合

任一项成立，结果标记为 `LOCAL_ONLY`，不能进入 C1/C2：

- 多个样本共用同一 source bytes、母参考、状态链或旧 receipt。
- 一次尝试同时改 prompt、参考、时长、机位和表演，无法归因。
- 只有一个候选通过，没有独立 exact MP4。
- 结论依赖 stale、跨 SHA、手写或无法重开的 receipt。
- 用 motion 量化替代连续性、承重、状态闭合或声画语义。
- 用 montage/rough-cut 证明单镜连续动作。
- 没有新 MP4，只增加 Agent、审计、queue 或代码。
- 同一失败链超过两次修复仍未改变失败模式。

## 8. 什么时候必须换方向

- 同一 state chain 两次独立 FAIL。
- 连续两次出现同类瞬移、逆向、换物体或身份漂移。
- 修复成本超过新 5–8 秒单元的完整验证成本。
- 需要同时改三项以上变量。
- reference、permit、source identity 或故事状态无法重开。

换方向后保留旧片和失败证据，标记 `diagnostic_only`，重新进入 S0。

## 9. 测试要求

每层至少有 PASS、FAIL、缺字段、错 SHA、stale receipt 夹具。高风险回归包括：state 跨媒体复用、generic reference 冒充 typed role、compiled drift、手写 GMI PASS、sampled frames 冒充 full playback、伪造 human GO、Provider UNKNOWN retry、queue completed 冒充质量 PASS。

必须为状态机覆盖：

- PREPARED 缺 approval/compiled hash 时不能 SUBMITTED
- GENERATED 缺 exact MP4/fetch SHA 时不能 UNIT_REVIEWED
- UNIT_REVIEWED 拒绝 stale state/review/motion/audio
- Final Assembly 之前不能 GMI assembled
- USER_ACCEPTED 必须 full 1x 带声 human GO
- FAILED 候选进入 bounded repair 或新 unit
- 同链两次失败触发 deterministic 或换方向
- C1 需要三个 distinct artifact SHA 和独立样本

## 10. 当前实现边界

以下项目属于 P1 目标，不得写成现网已经自动保护：HumanReviewGo 的 full_av_1x/audio_reviewed/freshness、StateTransitionEvidence/MotionEvidence artifact SHA、GMI model/seat/run provenance、结构化 audio receipt、state NOT_EVALUATED evidence_gap、queue owner/claim token/lease/CAS，以及生产入口统一 auto gate。

## 11. 项目完成定义

`DELIVERED_MEDIA` 必须同时具备最终可播放 MP4、canonical manifest、exact SHA、reference/coverage/compile/provider intent/permit 可重开、required shot receipts、assembled GMI、正常速度带声音 human GO、final acceptance 和下一方向或 closeout。

`ACTIVATED` 只在 P2 需要系统入库/发布时追加。缺任一项只能是 `NOT_EVALUATED`、`BLOCKED`、`PREPARED`、`GENERATED`、`UNIT_REVIEWED`、`ASSEMBLED`、`GMI_REVIEWED` 或 `USER_ACCEPTED`，不能称为完成。

## 12. 审阅依据

本 Spec 合并了前面成熟制作线的 reference approval、逐单元生成/Gate、known-no-effect 保留、rough-cut 与 Final Acceptance 区分、用户创作判断优先等事实。Agy/Gemini 真实 CLI 审阅已提出 Gate 合并、顺序、advisory、恢复和交付分层建议。Claude CLI 本轮因账号认证失败未形成真实外部审阅，不把任何空结果冒充成功调用。
