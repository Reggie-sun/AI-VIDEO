# AI-VIDEO 项目优化 Spec

Status: active
Owner: AI-VIDEO production workflow
Related contract: `docs/ai-video/production-operating-contract.md`

## 1. 项目目标

项目要同时完成两件事，但顺序不能混乱。

1. 持续产出真实、可观看、正常速度、带声音的 MP4。
2. 把经过多个独立样本验证的经验沉淀成可复用 workflow、reference 规则和验收规则。

一个视频失败时，项目不能停在审计。一个工程测试通过时，也不能把它当成成片交付。

## 2. 这次优化解决的问题

当前流程出现了四种偏移。

- **候选过拟合**。同一条城市换鞋链被反复修复，单个样本承担了过多能力证明。
- **流程过拟合**。Agent、queue、receipt、SHA 和反证工作不断增加，但没有同步增加新的真实 MP4。
- **目标混合**。知识沉淀、系统修复、视频交付和用户验收没有分成独立工作线。
- **上下文漂移**。上下文压缩后，Agent 只记住局部 blocker，忘记项目首要目标是交片。

优化后的默认行为是先推进下一条真实媒体，再决定是否扩建工程。

## 3. 工作线分层

### 3.1 交付线

交付线只回答一个问题：下一条真实 MP4 是什么，何时能看。

交付线的最小周期是：

`目标单元 → reference package → preview approval → permit → 生成 → exact MP4 → video-analysis → Gemini blind review → 有界修复或接受`

交付线每个周期必须产生以下之一：

- 新的 exact MP4
- 新的明确失败片和失败原因
- 需要用户或账号所有者处理的具体外部 blocker

更多静态审计、更多 Agent 和 queue completed 不算交付线进展。

### 3.2 能力线

能力线只记录跨样本可复用的结论。单个视频的观察不能直接升级成系统能力。

能力结论至少需要三个独立样本，样本不能共用同一条母参考、同一条状态链或同一份 receipt。

能力线不能阻塞当前单元的下一次有界生成，除非它发现的是通用安全或身份错误。

### 3.3 治理线

治理线维护 provider、预算、permit、receipt、queue、activation 和 context recovery。

治理线只修复已经证明影响多个生产单元的缺陷。单个候选的视觉失败不直接触发架构重构。

## 4. 单元选择规则

### 4.1 默认选择最小可证明单元

新方向先选择 5–8 秒、一个核心动作、一个明确起点和一个明确落点的单元。

不要一开始就用完整 16–30 秒故事链同时证明：

- 角色身份
- 道具来源
- 换手或换鞋
- 承重
- 跨门槛
- 湿干状态
- 口型
- 音效
- 整片节奏

### 4.2 单元必须有明确成功问题

每个单元只回答一个主要实验问题，例如：

- 同一物体能否从起点连续到落点
- 双手交接是否能看清承重
- 人物能否完成一次不逆向的跨门槛
- 声音触发和动作反应能否保持因果

### 4.3 单元结束后再扩大

只有核心单元通过后，才加入下一个依赖动作。先通过“取鞋到地面”，再验证“穿鞋”，最后验证“跨门槛”。

## 5. 反过拟合规则

1. 同一个状态链最多两次有界修复。两次独立失败后切换单元、镜头结构或确定性路径。
2. 同一参考包、同一 prompt、同一失败原因不能通过改写回执变成新尝试。
3. 只在至少三个独立样本通过后，才把经验写成共享能力或 cohort 结论。
4. 旧 SHA 的 GMI、state、motion、audio 或 human receipt 不得迁移到新 MP4。
5. 技术 motion PASS 只说明画面在变化，不能说明连续动作成立。
6. 粗剪或 montage 只说明片段可以拼接，不能说明连续动作成立。
7. 单个候选的视觉失败不触发全局 queue、activation 或 renderer 重构。
8. 失败后先问“下一个最便宜的有效实验是什么”，不能先问“还要增加多少工程”。

## 6. Reference package 规则

### 6.1 Reference package 必须回答职责

每张参考图或参考视频必须标明职责，例如：

- character identity
- scene environment
- prop identity
- opening state
- action pose
- motion or camera path
- terminal state

只有 generic identity/space reference 的包，不能证明动作和状态职责。

### 6.2 Reference approval 必须绑定 exact bytes

preview approval 必须绑定：

- package hash
- 每个 reference 的 SHA-256
- coverage hash
- compiled request hash
- selected model/profile
- 用户批准的范围

参考包只要换图、换角色、换状态或换模型输入，就必须生成新的 approval。

### 6.3 参考包不是成片

静帧可以说明身份、构图和端点。静帧不能说明动作时序、承重、脚底接触、运镜或声画因果。

动态动作必须使用连续视频或真实生成 MP4 证明。

## 7. Provider 和预算规则

### 7.1 提交前置条件

任何 Provider submit 前必须存在：

- current provider profile
- current model capability
- current quote
- budget reservation
- durable intent
- egress approval
- one-use permit
- exact preview approval
- request compilation
- required reference bindings

缺任一项就停在 prepared，不称为 submitted。

### 7.2 Unknown 不重试

Provider unknown、超时但无法确认是否提交、凭据在提交后失败和结果状态不明，都进入 recovery。禁止自动 retry、换账号、换模型或重铸 permit。

### 7.3 预算以实际结算为准

operator ceiling、quote、reservation 和实际扣费必须分开记录。任何一项无法独立核对，都只能标为待确认。

## 8. 质量验证顺序

每个 exact MP4 按以下顺序处理：

1. 解码和媒体规格
2. exact SHA
3. 逐镜 video-analysis
4. state transition
5. motion evidence
6. audio/AV sync
7. assembled Gemini blind review
8. 用户或项目要求的最终审片

任何一项 `FAIL` 或 `NOT_EVALUATED` 都不得推进依赖它的下一镜。

Gemini 的 FAIL 必须转成具体修复项。Gemini 的 PASS 也不能伪造人工 GO 或最终 acceptance。

## 9. 修复预算和切换规则

### 9.1 Evidence repair

媒体可能已经足够，但 receipt 缺失、SHA 错绑或 review 过期时，只补证据，不重生成。

### 9.2 Content repair

Gemini 或用户指出动作本身失败时，只改变一个可归因变量，并保留原片和原有通过属性。

### 9.3 Deterministic fallback

同一 state chain 连续两次生成失败，或模型持续产生逆向、瞬移、换物体和状态跳跃时，切到确定性编排或新单元。

### 9.4 放弃旧候选

如果修复成本已经超过新单元的最小验证成本，冻结旧候选为诊断样本，开始新单元。冻结不是删除，旧片和失败证据继续保留。

## 10. Agent 使用规则

Agent 数量不作为进度指标。

默认只启动完成当前下一步所需的最小 Agent 集合。Agent 任务必须对应以下之一：

- 真实媒体生成
- exact artifact 核验
- reference/coverage 准备
- Gemini blind review
- 有界修复
- 阻塞定位

同一结论已经被两份独立证据确认后，不继续增加相同审计 Agent。

## 11. 上下文压缩恢复

每次新会话或压缩后，状态摘要必须包含：

- 当前项目目标
- 当前 production unit
- 下一条真实媒体动作
- exact candidate 和 SHA
- 已满足属性
- 当前 blockers
- 用户最近方向
- 禁止的下一步

如果摘要没有下一条真实媒体动作，Agent 必须先补上它，不能开始泛化审计。

## 12. 优化优先级

### P0 立刻执行

- 把真实 MP4 作为唯一交付进度指标
- 单元化生成和限次修复
- 固定 context compression summary
- 禁止旧 SHA 结论迁移
- 把 FAIL 转成下一条有界修复

### P1 需要多个样本后执行

- 三个独立样本的能力 cohort
- receipt provenance 和 state hash 强绑定
- queue owner、claim token、lease 和 CAS
- provider handoff 的 schema 和 scope 校验

### P2 最后执行

- 扩展 Agent 自动编排
- 自动 cohort admission
- 自动 activation
- 跨项目能力推广

P0 没有稳定前，不扩展 P1。P1 没有独立样本证据前，不扩展 P2。

## 13. 完成定义

本项目的一个完整周期必须同时记录：

- 一个真实 MP4 或明确的外部 blocker
- exact SHA
- 失败或通过的具体原因
- 下一条真实媒体动作
- 保留的已满足属性

“审计很多”“Agent 很多”“测试通过”“queue completed”都不能单独标记项目完成。
