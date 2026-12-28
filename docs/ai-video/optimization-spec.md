# AI-VIDEO 项目优化 Spec

Status: active
Owner: AI-VIDEO production workflow
Related contract: `docs/ai-video/production-operating-contract.md`

## 1. 目标和适用范围

本 Spec 给所有后续 Agent 使用。它规定每一层要检查什么、什么证据才算通过、失败后走哪条路，以及什么时候可以说项目完成。

首要目标是交付真实、可观看、正常速度、带声音的 MP4。工程、Agent、queue、receipt 和本地技术 PASS 都是证据，不能替代成片。

项目分三条线。交付线负责下一条真实 MP4。能力线只从多个独立样本提炼可复用能力。治理线负责身份、预算、permit、receipt、恢复和激活。能力线和治理线不能吞掉交付线，任何会话都必须有明确的下一条真实媒体动作。

## 2. 分层 Gate 矩阵

每层只能返回 `PASS`、`FAIL` 或 `NOT_EVALUATED`。每层必须记录 input、required receipt、owner、PASS condition、FAIL condition、NOT_EVALUATED condition、FAIL route 和 NOT_EVALUATED route。

| 层 | 必需输入和回执 | Owner | PASS | FAIL | NOT_EVALUATED | FAIL route | NOT_EVALUATED route |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 项目/会话 | 用户目标、production unit、exact candidate、状态摘要 | Parent | 目标和下一真实媒体动作唯一可恢复 | 目标冲突或执行禁止动作 | 缺状态摘要或上下文漂移 | 回用户方向，纠偏 | 补摘要，停止扩展 Agent |
| 资产 | Registry、Manifest、path、bytes、mime、size、SHA | Registry/Asset owner | canonical path containment 且 bytes/SHA 一致 | 错字节、篡改、非法路径 | 缺文件、来源不明、identity drift | 资产隔离与修复 | evidence repair / 重新导入 |
| 故事/状态意图 | approved story、角色、道具、open/close state | Parent + ProductionProject | 因果目标明确且封存 | 故事因果与目标冲突 | 缺批准意图或状态定义 | 回 story/intent | 补 authoring |
| Director/Coverage | 剧情 coverage 或电商 `AdCreativePlan`、objective、open/close、visible change、camera、transition、constraints、rationale | Director | 对应领域结构可执行且 validator 通过 | schema、unit 或领域分支不成立 | 缺 coverage/AdCreativePlan 或创作判断 | 回 Director/Plan | 补导演证据 |
| Reference | typed roles、asset SHA、shot/unit binding、package、approval hash | Reference owner | identity、space、prop、action、performance、motion、terminal 职责完整 | 错 asset、角色绑定错、输入漂移 | 缺职责、approval、bytes、package | reference repair | evidence repair，停在 PREPARED |
| Prompt/Compile | model/version、reference order、native prompt、compiled request | Selected adapter | compiled request 与实际 request 一致 | compiled drift、版本/token 错 | 缺编译、能力或实际 request | compile repair | 补编译预检 |
| Provider/执行 | profile、capability、quote、reservation、intent、egress、one-use permit | VideoGenerationService/Committer | 所有证据 fresh，同一 attempt 一次消费 | provider 明确拒绝或 known-no-effect | 任一前置项缺失或过期 | 保留失败并有界修复 | 停在 PREPARED |
| Provider UNKNOWN | submit outcome、task id、permit 消费状态 | Committer/Recovery owner | 明确 known outcome | 明确 known-no-effect | 提交是否发生无法确认 | 进入 canonical recovery，禁止 retry | 进入 UNKNOWN_RECOVERY_REQUIRED |
| 媒体 | exact MP4、fetch receipt、duration、fps、resolution、audio | Fetch/Media owner | bytes 可解码且 fetch receipt 与 SHA 一致 | 解码失败、媒体损坏 | 缺 fetch、SHA、工具不可用 | 停止承接镜头 | evidence repair |
| 逐镜 video-analysis | exact MP4、Shot intent/rubric、required IDs、前序 end-state | Project-local video-analysis MCP | 每项 required analysis PASS 且绑定同一 SHA | 当前镜头已证明违反要求 | MCP 不可用、缺证、过期、SHA 漂移 | bounded repair 或 deterministic fallback | EVIDENCE_REPAIR_FIRST |
| 状态/运动/音频 | transition refs、MotionEvidence、semantic audio receipt | QA/Continuity owner | transition 绑定 SHA，required motion/audio 全 PASS | 当前媒体已证明不满足 | 缺 refs、过期、identity drift、工具不可用 | 单变量 bounded repair；同链两次后 deterministic | EVIDENCE_REPAIR_FIRST |
| GMI assembled | isolated exact video、assembled scope、context=false、model/seat/run provenance | GMI owner | SHA、来源、observations、verdict 全完整且 PASS | Gemini 明确 FAIL | runner 失败、缺 provenance、scope 不明 | agent repair；两次后 deterministic | EVIDENCE_REPAIR_FIRST |
| 组装 | ResolvedTimeline、CompositionSpec、HyperFrames、assembly receipt | Composition owner | 接点、重复、逆向、字幕、声音连续 | 已证明组装错误 | 未渲染、receipt 缺失、工具不可用 | assembly repair | evidence repair |
| 人工终审 | final MP4、reviewer、viewed_at、full_playback、1x、audio、GO | User review owner | fresh human GO 绑定 final SHA | 人工 NO-GO | 缺回执、过期、未完整观看 | bounded repair 或回 Director | 补人工 full playback，停在 REVIEWED |
| 激活/交付 | all upstream receipts、Manifest、final acceptance | Unique committer | wrapper 通过且 canonical state 完整 | validation/activation 拒绝 | 上游任一证据未齐 | canonical recovery | 禁止直调 activation |

`FAIL` 表示当前证据已证明要求不满足。`NOT_EVALUATED` 表示缺证、过期、identity drift、工具不可用或无法判断。不能用投票、工程 PASS、旧 receipt 或 queue completed 代替。

## 3. 状态机与完成等级

### PREPARED

具备 asset identity、story/intent、Director coverage、typed reference package、preview approval、compiled request 和 current provider preflight。只表示可以提交准备，不表示已生成。

### SUBMITTED

具备 durable intent、budget reservation、one-use permit、actual request hash 和 provider submit receipt。Provider UNKNOWN 不得进入 GENERATED。

### GENERATED

具备 exact MP4、fetch receipt、MP4 SHA 和 decoded media metadata。生成成功不代表质量通过。

### REVIEWED

具备逐镜 video-analysis、state、motion、audio、assembled Gemini receipt，required 项全部 PASS。

### USER_ACCEPTED

具备完整时间线 exact MP4、正常速度带声音 full-film review、fresh human receipt、`full_av_1x=true`、`audio_reviewed=true`、`decision=GO` 和 final SHA 绑定。

### ACTIVATED / DELIVERED

ACTIVATED 只能由唯一 committer 通过 activation wrapper 产生。DELIVERED 还必须有 canonical manifest、playable final MP4、所有 receipt exact identity、final acceptance 和下一方向或 closeout。

### 阻断状态

`NOT_EVALUATED` 表示缺证或证据身份问题。`BLOCKED` 表示外部前置或权限阻塞。`UNKNOWN_RECOVERY_REQUIRED` 表示 Provider 执行态不明。`FAILED_KNOWN_NO_EFFECT` 和 `REJECTED` 表示已知失败并封存证据。

PREPARED、GENERATED、REVIEWED、USER_ACCEPTED、ACTIVATED 都不能单独被称为项目完成。

## 4. 各层硬标准

### 资产层

必须检查 path containment、无 symlink escape、bytes/mime/size/SHA、Registry/Manifest/fetch reopen、source path closure。桌面镜像只能是 archive，不能成为 repository authority。

### Director 层

必须写清角色选择、动作目的、coverage strategy、open/close、objective、visible change、camera、axis、transition、必须保留和禁止发生的约束。validator PASS 只证明结构，不证明观感。

### Reference 层

每个 reference 必须有 typed role。generic identity/space 图不能代替 character、action、performance、object state、motion/camera、terminal 职责。换图、角色、状态或模型输入必须生成新的 approval。

### Prompt/Provider 层

必须保存 selected model/version、reference token/role/order、compiled request hash、actual request hash、native lint、profile、quote、reservation、intent、egress、one-use permit。缺一项不得 submit。unknown 不 retry、不换账号、不换模型、不重铸 permit。

### 媒体/状态/运动/音频层

每个 MP4 必须有 exact SHA 和 decode receipt。每个 transition 必须有 source/destination、object identity、frame/time refs、artifact SHA、evaluator receipt。MotionEvidence 必须绑定 artifact SHA。运动量化不证明连续性。AAC 有音轨不证明语义音频。音频还要检查 dialogue、speaker、lip-sync、footstep、object sound、room tone、sound bridge 和 whole-film listening。

## 5. 测试与反例

每层至少有 PASS、FAIL、缺字段、错 SHA、stale receipt 夹具，适用时加入 path drift、source replacement、工具不可用夹具。

必须覆盖：state receipt 跨媒体复用、generic reference 冒充 typed role、compiled request drift、手写 GMI PASS、sampled frames 冒充 full_av_1x、伪造 human GO、Provider unknown retry、queue completed 冒充视频质量 PASS。

测试通过只能证明对应代码路径，不能替代真实媒体和人工观看。

当前实现边界必须显式标注为 P1，而不能写成已存在的自动保护：HumanReviewGo 还缺 full_av_1x/audio_reviewed/freshness 校验，StateTransitionEvidence 和 MotionEvidence 还缺 artifact SHA，GmiBlindReview 还缺完整 model/seat/run provenance，AutoProductionInput 还缺结构化 audio receipt，state NOT_EVALUATED 仍需进入 evidence_gap，continuous queue 还缺 owner/claim token/lease/CAS。


## 6. 反过拟合和修复预算

1. 同一 state chain 最多两次有界修复。
2. 两次独立失败后换单元、镜头结构或 deterministic fallback。
3. 同一 reference、prompt、失败原因不能靠改 receipt 变成新实验。
4. 三个独立样本通过后，才能写入共享能力或 cohort 结论。
5. 单个候选失败不能触发全局 queue、renderer 或 activation 重构。
6. 失败后先选最便宜的有效实验，不能先扩充 Agent 或审计。

## 7. 上下文和 Agent

每次新会话或压缩后必须恢复 current goal、production unit、next real media action、exact candidate/SHA、accepted properties、blockers、latest user direction、forbidden next action、current layer、current gate、required receipt、next_route 和 stop reason。

Agent 数量不是进度指标。每个 Agent 必须属于真实媒体、exact artifact、reference/coverage、Gemini review、有界修复或具体 blocker。同一结论已有两份独立证据时，不再增加相同审计 Agent。

## 8. 优化优先级

### P0

真实 MP4 是唯一交付进度指标，执行单元化生成、限次修复、固定 context summary、禁止旧 SHA 迁移，并把 FAIL 自动转成下一条有界动作。

### P1

补 provenance/state hash 强绑定、queue owner/claim token/lease/CAS、provider handoff schema 校验和生产入口统一 auto gate。

### P2

再做 cohort admission、activation、跨项目能力推广和更大 Agent 编排。

P0 未稳定前不扩展 P1。P1 没有独立样本证据前不扩展 P2。

## 9. 项目完成定义

项目完成必须同时满足：

1. 最终可播放 MP4。
2. canonical manifest 和 exact SHA。
3. reference、coverage、compiled request、provider intent、permit 可重开。
4. 每个 required shot 有 video-analysis、state、motion、audio receipt。
5. assembled Gemini receipt。
6. 正常速度、带声音、完整时间线 human receipt。
7. human GO 绑定 final MP4 SHA。
8. 唯一 committer 完成 activation。
9. final acceptance 和下一方向或 closeout。

缺任一项只能是 `NOT_EVALUATED`、`BLOCKED`、`PREPARED` 或 `GENERATED`，不能称为完成。

## 10. 审阅依据

本 Spec 合并了前面成熟制作线的实际做法，以及 Antigravity/Gemini 的真实 CLI 审阅意见和独立 Claude 视角审阅意见。真实 Antigravity/Gemini CLI 审阅已完成；Claude `work` CLI 本轮因 401 authentication failure 未形成真实外部审阅，不把它冒充为成功调用。最终规范由 root 合并。
