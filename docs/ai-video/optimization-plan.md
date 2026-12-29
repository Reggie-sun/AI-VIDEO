# AI-VIDEO 优化阶段化 Plan

Status: active
Related Spec: `docs/ai-video/optimization-spec.md`
Related Contract: `docs/ai-video/production-operating-contract.md`

## 1. 计划目标

Spec 定义长期规则。本 Plan 只定义最小生产顺序，砍掉重复验证、无效等待和不影响当前 MP4 的工程仪式。

唯一北极星是下一条真实、可观看、正常速度、带声音的 MP4。

## 2.0 测试模型

当前测试和 pilot 默认模型：`Seedance 2.6 Flash`。

它只作为测试执行模型，不代表生产资格或全局质量结论。每次测试仍需当前 capability、quote、reservation、intent、permit 和 exact MP4 Gate。更换模型或版本时，回到 A 定向备料，重新编译和批准。

## 2. 只保留 5 个 Hard Gate

### Gate 1 预览认可

剧情类付费生成前，用户确认实际要用的 reference package 和编译方案。Approval 绑定 package hash、compiled request hash、批准范围和用户原话。

编译顺序是：

`reference package → compiled request → preview approval`

参考包和 compiled request 任一变化，就回到本 Gate。技术 lint 的风格警告是 Advisory，版本/token/order/request drift 仍是 Hard。

### Gate 2 提交安全

一次性核对 profile、capability、quote、budget reservation、durable intent、egress、one-use permit 和 actual request hash。

- 任何缺失或过期都不 submit。
- known-no-effect 永久保留失败记录，使用新 intent/permit 做下一次有界修复。
- UNKNOWN 进入 recovery，禁止 retry、换账号、换模型和重铸 permit。
- 7 张独立凭证在内部可以合并为一个 `submit_intent`，对外不要求 Agent 逐张编排。

### Gate 3 逐镜通过

每个真实 MP4 落盘后，一次性做绑定同一 SHA 的 Unit QC。

Unit QC 包含：

- decode / exact SHA / media metadata
- video-analysis
- 当前 unit 声明的 state transition
- 当前 unit 声明的必要音频和 AV sync
- 必要的 reference/continuity checks

MotionEvidence 通常是 Advisory。只有 coverage 明确声明需要运动证明时，才加入当前 unit required set。

单镜 Gemini 默认移出主流程，只在疑难诊断时调用。GMI 不得和 video-analysis 重复阻断同一个单元。

逐镜通过后，必须由唯一 committer 完成 Shot adoption，封存 source revision 和 `adoption receipt`，进入 `ADOPTED_FOR_COMPOSITION` 后，timeline 才能引用已采用的 `media_sha`。

### Gate 4 成片检查

把已通过的单元组装成 Final Assembly，再做一次：

- ResolvedTimeline / HyperFrames
- 接点、重复、逆向、字幕、声音连续性
- No-regression baseline
- assembled GMI blind review

Rough-cut 可以提前给用户看方向和节奏，但必须标记 `UNVERIFIED_REVIEW_ONLY`，不能称交付。

GMI 工具不可用时只能生成 `UNVERIFIED_REVIEW_ONLY` 供用户判断方向，记录告警，但不能伪造 GMI PASS，也不能进入 `USER_ACCEPTED`、`DELIVERED_MEDIA` 或 `ACTIVATED`。`GMI_REVIEWED` 是 Gate 4 到用户终审和交付之间的必需状态。

### Gate 5 用户终审

用户以正常速度、带声音完整观看最终时间线，对 exact `final_sha` 给出 `GO` 或带具体偏差的 `USER_WAIVED`。

- human GO 是最终质量权威，高于 Advisory。
- USER_WAIVED 必须绑定 exact SHA、具体偏差和用户原话。
- 不能豁免资产真实性、Provider UNKNOWN、permit 账务或 rough-cut 禁止规则。

## 3. 四阶段最小生产流程

```text
A 定向备料
  task card + UnitBrief + asset manifest + typed references
  -> compile job_spec(job_hash)
  -> Gate 1 preview approval

B 逐镜生成
  submit_intent + one-use permit
  -> 生成单元
  -> Gate 2 submit safety
  -> MP4 + exact SHA
  -> Gate 3 Unit QC
  -> FAIL 时单变量修复，同方向两败换路
  -> Shot adoption receipt / ADOPTED_FOR_COMPOSITION

C 连片
  timeline 引用 ADOPTED_FOR_COMPOSITION 的 media_sha
  -> HyperFrames Final Assembly
  -> Assemble QC + assembled GMI review
  -> Gate 4

D 终审交付
  -> 1x 带声全片 human review
  -> Gate 5 GO/USER_WAIVED
  -> DELIVERED_MEDIA
```

## 4. 哪些步骤砍掉或合并

| 原步骤 | 处理 | 说明 |
| --- | --- | --- |
| P0/P1 基线与工作流恢复 | 合并 | 变成一张任务卡 + `project_state.json`，只保留 `goal/current_unit/last_sha/next_action` 四字段，不作为生产阶段 |
| 读取 Spec/Contract 的独立阶段 | Advisory | 新会话读取即可，不阻塞媒体动作 |
| 历史候选逐个贴标签 | 删除 | 只核对本次要用的素材 |
| 资产 path closure | 保留 Hard | 首次入库核对，后续按 manifest/SHA 引用，不重复全量导入 |
| 故事层和 Director 双重 open/close | 合并 | 项目级故事放 UnitBrief，单元动作放 Director/Coverage |
| Reference 独立 approval 与 Compile 断开 | 合并边界 | reference package 先准备，compiled request 后生成，approval 同时绑定二者 |
| 7 张 Provider 前置凭证 | 合并 | 对 Agent 暴露单一 `submit_intent`，内部仍保留预算和 permit 证据 |
| video-analysis、state、audio 多次重复读片 | 合并 | 一次绑定 SHA 的 Unit QC |
| MotionEvidence 硬门 | 降 Advisory | 只有 coverage 明确要求运动证明时才阻断 |
| 单镜 Gemini | 删除默认调用 | 只用于疑难诊断，不阻断常规出片 |
| Shot adoption receipt / adopted 阶段 | 保留 Hard | 由唯一 committer 封存 source revision 和 adoption receipt，只有 `ADOPTED_FOR_COMPOSITION` 才能进入组装 |
| P5 三样本 cohort | 移出主线 | 只约束共享能力采纳，不阻塞单片交付 |
| P7 系统优化 / 回归测试 | 移出主线 | 只有修改共享代码、Skill 或 Gate 时走 PR/CI |
| Queue、claim token、lease、CAS | 移出当前出片主线 | 只有真实批量并发出现后再建设 |
| Activation | 移出创作主线 | 视频交付止于 DELIVERED_MEDIA；入库/发布时才走 P2 activation |

## 5. 阶段进入和退出

### A 定向备料

进入条件是用户目标、输出规格、验收方式和预算边界明确。退出条件是 UnitBrief、assets、typed references、compiled job_spec 和 Gate 1 approval 完成。

### B 逐镜生成

进入条件是 Gate 1 通过和 fresh submit_intent。退出条件是所需单元全部通过 Gate 3 并完成 Shot adoption，或有明确失败片和下一条 bounded repair。

### C 连片

进入条件是所有依赖单元均为 `ADOPTED_FOR_COMPOSITION`。退出条件是 Final Assembly、Assemble QC、assembled GMI 和 Gate 4 完成，或明确的 assembly blocker。

### D 终审交付

进入条件是 Gate 4 完成。退出条件是 Gate 5 human GO/USER_WAIVED 和 `DELIVERED_MEDIA`。

## 6. 失败与换路

- FAIL 和 NOT_EVALUATED 分开。FAIL 优先，不用缺证掩盖已证实失败。
- Evidence 缺口先补证，不重生成。stale、跨 SHA、手写或无法重开的 receipt 记为 `INVALID_PROVENANCE`。
- 一次同时改变多个变量导致无法归因时记为 `CONFOUNDED`，不把结果写成单变量结论。
- 同一 state chain 连续两次独立有界修复仍未改变失败模式，连续两轮 `NO_NEW_ARTIFACT`，或两次修复出现失败模式震荡或退化时记为 `NON_CONVERGED`，换单元、换镜头结构或 deterministic fallback。
- 修复成本超过新 5–8 秒单元的完整验证成本时换方向。
- 新方向保留旧片和失败 receipt，标记 `diagnostic_only`，重新从 A 开始。
- 旧 SHA、旧 permit、跨媒体 receipt、UNKNOWN 结果不能迁移。它们不能作为新结论的证据。

## 7. 过拟合、证据无效、归因不足和未收敛

四类状态都可以阻断晋级，但原因必须分别记录。`LOCAL_ONLY` 是范围标签，表示结论不能外推到独立样本。使用以下 reason code 记录具体原因：

- `SHARED_INPUT`：多个样本共用同一 source bytes、母参考或状态链，不能证明独立复现。
- `N=1`：只有一个候选或一个 exact MP4 通过，结论只限于该 artifact。
- `CONFOUNDED`：一次尝试同时改变多个变量，无法归因。
- `INVALID_PROVENANCE`：依赖 stale、跨 SHA、手写或无法重开的 receipt。
- `PROXY_METRIC`：用运动量化、montage 或 rough-cut 代替连续性、承重、状态闭合或声画语义。
- `NO_NEW_ARTIFACT`：没有新 MP4 或 required receipt，只增加 Agent、审计、queue、代码或模板。
- `NON_CONVERGED`：同一失败链连续两次独立有界修复仍未改变失败模式，连续两轮 `NO_NEW_ARTIFACT`，或两次修复出现失败模式震荡或退化（例如 A→B→A）。

#### Reason-code mapping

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

### 7.1 过拟合

只有在已见样本成功的规则、参数或工作流换到独立、未见的镜头或状态链后失效，并且失败可以归因于依赖了已见样本的特殊特征时，才称为真正的过拟合，reason code 使用 `OVERFIT`，verdict 为 `FAIL`，scope 为 `LOCAL_ONLY`。其他 reason code 先阻断外推或推进，不能单独证明已发生过拟合。

### 7.2 证据无效

证据无法绑定当前 exact artifact、当前输入 hash 或可重开的状态时，记为 `INVALID_PROVENANCE`。先走 evidence repair，不生成新片，也不把技术 PASS、queue completed 或 Agent 报告当成质量结论。

### 7.3 归因不足

样本共用输入、一次改变多个变量、只有一个候选通过，或只使用代理指标时，分别记为 `SHARED_INPUT`、`CONFOUNDED`、`N=1` 或 `PROXY_METRIC`。结果可以作为诊断记录，不能升级为策略或能力结论。

### 7.4 未收敛

没有新 MP4 或新 required receipt 时记为 `NO_NEW_ARTIFACT`。同一失败链连续两次独立有界修复仍未改变失败模式，连续两轮 `NO_NEW_ARTIFACT`，或两次修复出现失败模式震荡或退化（例如 A→B→A）时记为 `NON_CONVERGED`，停止当前修复链并按第 6 节换路。

能力采纳另走 C1/C2。必须有至少 3 个独立 artifact SHA 通过同一能力 rubric，覆盖至少 2 类 `shot class`，其中至少 1 个通过 artifact 来自未参与参数或 prompt 选择的 held-out `shot class` 或状态链。每个 artifact 使用独立 source/reference/state chain，并保留同一能力标准下的失败基线或负例对照。回归测试通过、Spec/Skill 更新、独立 review、用户 exact confirmation 和 owner 验证全部完成后，才可更新共享 Spec/Skill 并标记 `ADOPTED`。能力支线不能阻塞单片交付。

失败基线或负例对照可以来自同批实验或既有 exact experiment，不计入 3 个通过样本的数量。至少保留 1 组同一能力标准下的失败基线或负例，不要求每个通过样本都配对失败样本，但不得只保留成功样本。

#### Machine enforcement

`src/ai_video/production/optimization_policy.py` 是 C1/C2 的唯一机器策略 owner。cloud 生成、Gemini 盲审和 Codex/owner 只能写入候选证据，不能绕过 validator 直接采纳。

标准执行入口是 `python scripts/quality_cohort_admission.py <matrix.json> --required-styles 3 --required-shot-classes 2 --c2-evidence <c2.json>`。省略这两个参数时，CLI 仍使用 `required_styles=3` 和 `required_shot_classes=2` 的运行时默认值。只有输出中的 `can_adopt=true`、匹配的 `capability_id`、`change_digest`、`policy_version`、`policy_digest` 和当前 `cohort_digest` 同时成立，并且五类 C2 receipt hash 都存在，才可以更新共享 Spec/Skill。缺字段、artifact 或 source/reference/state chain 复用、没有 held-out 样本、rubric 不一致或没有失败基线时，validator 必须 fail closed。

Gemini 继续只看隔离的 exact assembled MP4。它的结果由外部 control plane 绑定 SHA 后再进入 C1/C2 validator，不能把 Gemini 的 PASS 当成能力采纳。

assembled 主链的 `run_assembled_gmi_gate.py` 和 live `auto_production_gate.py` 都会自动开启 single-candidate policy gate。缺失、错 SHA、非 assembled scope 或 context 泄漏时，主链停在 `evidence_repair`，不会继续到 `user_review`。

## 8. 完成定义

`DELIVERED_MEDIA` 需要最终可播放 MP4、canonical manifest、exact SHA、关键 reference/coverage/compile/provider 证据、Unit QC、Shot adoption receipt、Final Assembly、assembled GMI review、1x 带声 human GO/USER_WAIVED 和 final acceptance。

`ACTIVATED` 是额外的发布/入库状态，不是创作主线完成的前提。

## 9. 优化运行中的停止与删除规则

阶段完成时不默认继续。先做一次流程决策：

| 决策 | 触发条件 | 处理 |
| --- | --- | --- |
| CONTINUE | 会产生新 MP4、新 required receipt 或解除明确 blocker | 执行 next_action |
| COMBINE | 两个步骤输入、结论和 next_route 相同 | 合并 owner 和 receipt |
| ADVISORY | 只产生诊断，不改变 next_route | 降级，不阻断交付 |
| STOP | 两次没有新媒体/证据，或同链两次 FAIL/UNKNOWN | 记录 stop_reason，切 bounded repair/deterministic/新 unit |
| REMOVE | 两个周期没有影响 next_route，或被另一 receipt 完整覆盖 | 退役 active 步骤，保留历史证据 |

任何新增 Gate、Agent、queue 状态或测试，必须先回答它会阻断什么真实失败、产出什么新证据、何时可以删除。无法回答就不加入 active workflow。

每轮优化必须记录 `decision`、`reason`、`evidence`、`next_action`、`removed_steps`。没有新 MP4或 required receipt 的轮次不计入项目进度。

## 10. Spec–Plan 同步规则

本 Plan 不拥有独立阶段。所有 stage ID、状态转换、Hard Gate 和完成状态均引用 Spec 的统一阶段矩阵。

| stage_id | 执行动作 | 证据/产物 | next_route | 完成状态 |
| --- | --- | --- | --- | --- |
| `A_PREP` | 建立 UnitBrief、资产、coverage、typed refs、compiled request、preview approval | job_spec、approval hash、compiled hash | 缺项回资产/Director/Reference；齐全进 `B_GENERATE` | `APPROVED` |
| `B_GENERATE` | fresh preflight、submit 一次、fetch exact MP4 | submit/fetch receipt、media SHA | UNKNOWN recovery；known-no-effect 留档；成功进 `C_UNIT_QC` | `GENERATED` |
| `C_UNIT_QC` | 运行绑定 SHA 的 Unit QC，必要时 bounded repair | unit QC、state/audio receipt、motion advisory | evidence repair；同链两败换方向；通过后由唯一 committer 完成 adoption | `UNIT_REVIEWED` → `ADOPTED_FOR_COMPOSITION` |
| `D_ASSEMBLE` | 引用 ADOPTED_FOR_COMPOSITION media SHA，Final Assembly、Assemble QC、assembled GMI、1x 人审 | final SHA、assembly/GMI/human receipt | FAIL 回组装/修复；GO 进 `E_DELIVER` | `USER_ACCEPTED` |
| `E_DELIVER` | 写 canonical manifest、closeout；发布需求另走 P2 activation | final manifest、acceptance receipt | closeout 或 publish | `DELIVERED_MEDIA` / `ACTIVATED` |

Plan 不得创建 Spec 未定义的状态、Gate 或完成词。遇到 Spec 与 Plan 不一致，停止推进，先更新 Spec，再更新 Plan。

每次修改 Spec 或 Plan 后运行文档契约检查、stage ID 一致性检查、状态名一致性检查和 next_route 目标检查。

## 11. Gemini 审查边界

Gemini 只提供当前 exact MP4 的独立观众观察。Plan 不得把 Gemini 结果写成自动修复指令。

每次 Gemini FAIL 必须记录 `artifact_sha`、对应的 required intent、独立佐证、是否进入 bounded repair、修复变量、最大尝试次数和 next_route。

Gemini PASS/FAIL 都不能单独触发共享能力采纳。没有新 MP4、没有新的 required receipt 或没有 next_route 变化时，不得因为 Gemini 报告继续扩展 Agent 或审计。

## 9. 当前状态文件

每次会话只维护一份 `project_state.json`，至少包含：

- `goal`
- `current_unit`
- `last_sha`
- `next_action`
- `current_stage`
- `stop_reason`

Agent 交接时只传这份状态和当前 required receipts。没有 `next_action` 时不能开始新的泛化审计。
