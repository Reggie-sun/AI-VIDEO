# AI-VIDEO 优化阶段化 Plan

Status: active
Related Spec: `docs/ai-video/optimization-spec.md`
Related Contract: `docs/ai-video/production-operating-contract.md`

## 1. Plan 的作用

`optimization-spec.md` 定义长期规则、Gate 和完成标准。本 Plan 定义执行顺序、每阶段产物、依赖、退出条件、停机条件和当前下一步。

Plan 不能放宽 Spec。缺少退出证据时，阶段保持原状态。

## 2. 阶段总览

```text
P0 基线与目标锁定
  -> P1 工作流可恢复
  -> P2 单元准备与 Provider preflight
  -> P3 第一条真实 MP4
  -> P4 单元 Gate 与有界修复
  -> P5 独立复现
  -> P6 Final Assembly 与用户验收
  -> P7 能力采纳与系统优化
```

P5 是能力支线，可以在 P4 有一个稳定通过单元后异步开始。P5 不阻塞 P6 的单片交付。P7 必须等 P5 有独立样本证据。

## 3. P0 基线与目标锁定

### 目标

把项目从“很多历史材料”变成一个唯一当前目标。

### 必须输入

- 用户当前目标
- production unit 或整片目标
- 输出规格
- 用户验收方式
- 预算和 Provider 边界
- 当前已有候选及 exact SHA

### 产物

- current-state summary
- 当前 Spec 和 Contract 版本
- 当前候选清单
- 保留属性和禁止动作
- 第一条真实媒体动作

### 退出条件

- 只有一个 current goal
- 只有一个 next real media action
- 所有历史候选标记为 baseline、diagnostic_only 或 superseded
- 没有把历史 PASS 当当前媒体 PASS

### 停止条件

目标冲突、用户方向不清或 exact source 不可重开时停在 P0。

## 4. P1 工作流可恢复

### 目标

让任何新 Agent 或上下文压缩后的会话都能恢复到同一个下一步。

### 必须完成

- 读取 `optimization-spec.md`
- 读取 `production-operating-contract.md`
- 写出 current-state summary
- 固定 current_stage、current_gate、required_receipt、next_route、stop_reason
- 确认 Agent 只承担当前下一步所需的最小任务

### 产物

- 可重开的状态摘要
- 当前 Gate 记录
- 下一动作和禁止动作

### 退出条件

新会话能够直接定位下一条真实媒体动作，不需要重新跑全仓库侦察。

### 停止条件

状态摘要缺失、多个 Agent 争抢同一写范围或 Project Memory claim 无法建立时停在 P1。

## 5. P2 单元准备与 Provider preflight

### 目标

只准备一个最小可证明单元，不准备整部作品的泛化系统。

### 单元要求

- 5–8 秒优先
- 一个核心动作
- 明确 open state
- 明确 close state
- 一个 success question
- 一个 stop condition

### 必须完成

- Registry/Manifest asset identity
- 项目级 story/intent
- Director/Coverage
- typed reference package
- compiled request
- 用户 preview approval
- current provider profile/capability
- quote、reservation、durable intent、egress、one-use permit

### 退出条件

状态进入 `APPROVED`，所有 request/reference hash 可重开，Provider preflight 全部 fresh。

### 停止条件

缺 preview approval、permit、quote、reservation、intent 或能力 profile 时保持 `PREPARED`，禁止提交。

## 6. P3 第一条真实 MP4

### 目标

生成第一条真实 exact MP4，验证链路而不是验证整套基础设施。

### 执行规则

- 只提交一个有界单元
- 一次只消费一个 permit
- 不批量提交
- known-no-effect 保留并停止盲重试
- Provider UNKNOWN 进入 recovery，不 retry、不换号、不换模型

### 退出条件

- MP4 落盘
- fetch receipt
- exact SHA
- duration/fps/resolution/audio metadata
- 状态转为 `GENERATED`

### 停止条件

结果 unknown、媒体损坏、SHA 漂移或 fetch 不可重开时停止。

## 7. P4 单元 Gate 与有界修复

### 目标

判断一个单元是否满足动作目标，并把失败转成下一条可执行动作。

### 顺序

1. exact media decode/SHA
2. 逐镜 video-analysis
3. state transition
4. required audio/AV sync
5. MotionEvidence 作为 coverage 声明的 required 或 advisory
6. 高风险单元可做 unit Gemini 诊断
7. 生成 Gate 结果和 next_route

### 退出条件

- required 单元 Gate 全 PASS，状态为 `UNIT_REVIEWED`
- 或生成一个有界修复 brief，状态为 `FAILED_KNOWN_NO_EFFECT` / `NOT_EVALUATED` 并明确 next_route

### 修复规则

- 一次只改一个可归因变量
- 每次修复重新生成 exact MP4 并重跑全部 required Gate
- 同一 state chain 两次独立 FAIL 后切 deterministic 或换单元
- 旧 SHA 结论和旧 permit 不复用

## 8. P5 独立复现（能力支线）

### 目标

判断一个结果是不是单例运气。

### 独立样本要求

至少三个 distinct artifact SHA，并且不能共用：

- 同一 source bytes
- 同一母参考包
- 同一 state chain
- 同一旧 receipt

### 退出条件

同一能力标准在三个独立样本通过，且没有 stale、跨 SHA、手写或工具缺证。

### 失败条件

只有单个样本通过时只能标 `LOCAL_ONLY`。不能写入共享能力、cohort、Skill 或 Policy。

## 9. P6 Final Assembly 与用户验收

### 目标

把已通过的单元组装成可交付成片，并完成整片审看。

### 顺序

1. Shot adoption receipt
2. ResolvedTimeline
3. HyperFrames Final Assembly
4. 接点、重复、逆向、字幕、声音和 No-regression 检查
5. assembled GMI blind review
6. 用户正常速度、带声音、完整时间线审看
7. fresh human GO 或具体 NO-GO

### Rough-cut 规则

Rough-cut 可以提前给用户判断方向和节奏，但必须标记 `UNVERIFIED_REVIEW_ONLY`，不能进入 USER_ACCEPTED、DELIVERED_MEDIA 或 ACTIVATED。

### 退出条件

- `USER_ACCEPTED` 或明确的 `USER_WAIVED`
- final MP4 exact SHA
- human receipt 绑定 SHA
- no unresolved FAIL/NOT_EVALUATED/UNKNOWN
- 状态为 `DELIVERED_MEDIA`

## 10. P7 能力采纳与系统优化

### 进入条件

- P5 三个独立样本通过
- 回归测试已经覆盖 PASS、FAIL、缺证、错 SHA、stale 和关键跨层反例
- P0–P4 的交付节奏稳定

### 允许修改

- workflow/Skill 的可复用规则
- Gate schema 和验证器
- queue/activation 的真实通用缺陷
- Agent 交接模板

### 不允许修改

- 为单个候选硬编码特例
- 为了让一个旧 receipt 通过而放宽 Gate
- 在没有新媒体证据前扩展复杂编排
- 把 Advisory 结果升级成 Hard Gate

### 退出条件

- Spec/Skill 更新
- 回归测试通过
- 独立 review 完成
- 用户或 owner exact confirmation
- 才能标记 `ADOPTED`

## 11. 阶段转换规则

阶段转换必须同时满足：

1. 当前阶段 required receipts 全部存在。
2. Receipts 绑定 exact artifact 或阶段输入 hash。
3. 没有未关闭的 FAIL、NOT_EVALUATED、UNKNOWN 或 stale receipt。
4. `next_action` 是真实媒体动作或明确的用户验收动作。
5. 下一阶段不依赖尚未批准的外部副作用。

测试 PASS、queue completed、Agent 报告 ready 和工程模块完成不能单独触发阶段转换。

## 12. 当前执行状态

每次任务都必须在状态摘要里写出：

- `current_stage`
- `current_gate`
- `current_unit`
- `exact_candidate_sha`
- `required_receipt`
- `next_action`
- `stop_reason`
- `forbidden_next_action`

如果没有 `next_action`，当前计划无效，必须回到 P0/P1 补状态。
