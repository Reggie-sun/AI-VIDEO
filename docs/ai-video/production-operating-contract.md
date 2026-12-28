# AI-VIDEO 生产工作契约

## 目的

本项目的首要交付是可正常观看、正常速度、带声音的真实 MP4。Agent 数量、队列状态、工程测试、回执和本地技术 PASS 都是支撑证据，不能代替成片交付。

项目同时有两条线。

- 交付线负责生成下一条真实 MP4，并把它推进到用户验收。
- 学习线负责从有界尝试中提炼可复用经验，不能取代交付线，也不能在下一条真实媒体出现前扩建无关工程。

当两条线冲突时，下一条真实媒体优先。

## 固定生产顺序

1. 锁定一个创作目标和一个有界单元，写清下一步要生成什么，以及哪些内容不得改变。
2. 读取已批准的故事、coverage、参考职责和所选模型适配层。修复任务不能顺手重写整部作品。
3. 准备有角色、有职责、有 exact bytes 的 reference package 和 coverage。
4. 把真实 reference package 和编译后的 request 交给用户预览认可。认可必须绑定 package hash 和 request hash。
5. 封存 provider profile、quote、reservation、egress、durable intent 和 one-use permit。任一缺失或 unknown 都停止提交。
6. 只生成一个有界单元，或只并行生成已确认独立的单元。失败片、exact SHA 和失败 receipt 必须保留。
7. exact MP4 落盘后立即运行逐镜 video-analysis。结果必须绑定 MP4 SHA。缺失、过期或 SHA 不一致都记为 `NOT_EVALUATED`。
8. 对同一 exact MP4 做 state、motion、audio 和 continuity 检查。任何结论都不能跨 SHA 迁移。
9. 对 exact candidate 做 assembled Gemini blind review。Gemini 只能看到隔离视频。Gemini 结果是质量证据，不能伪造人工审片回执。
10. 根据结果选择一个有界修复、确定性回退或下一个独立单元。重复同一 prompt 不能算进展。
11. 所有依赖单元有证据后才组装。粗剪只用于审看，不能称为 Final Acceptance。
12. 通过项目要求的最终人工验收后，才能 activation 或 promotion。

## 失败和修复边界

- 证据失败先走 evidence repair，不用重新生成媒体掩盖证据缺口。
- 同一状态链连续两次独立失败后，停止相同 prompt 方向，切到确定性路径或新单元。
- 每次修复只改一个可归因变量，同时保留已经满足的效果。
- `FAIL` 或 `NOT_EVALUATED` 不得授权依赖它的下一镜。
- 新创作方向必须重新做 coverage 和 reference package，不得把旧 receipt 微调成新方向。
- 技术 PASS 不等于视频质量 PASS，也不等于用户接受。
- provider unknown、旧 SHA、旧 permit、路径漂移和 stale receipt 一律停止，不重试或重铸。

## 上下文压缩恢复规则

每次新会话、上下文压缩后或用户说“继续”时，先读取本契约，并写出一份短状态摘要，固定包含以下字段：

- 当前目标
- 下一条真实媒体动作
- 当前 exact candidate 和 SHA
- 必须保留的已满足属性
- 当前 blockers
- 最近一次用户方向
- 下一步明确禁止做什么

用户说“继续”时，直接执行状态摘要里的下一条真实媒体动作。不得重新开启大规模侦察、重新扩充 Agent 队列或重建基础设施，除非状态摘要把它列为下一步。

## 一个生产周期何时结束

只有以下情况可以结束一个周期：

- 新 exact MP4 已生成，并记录了下一道 Gate
- 候选已被接受，并排入下一方向
- 具体外部阻塞需要账号所有者或用户处理，而且所有不依赖该阻塞的离线工作已经完成

更多审计、更多 Agent、queue completed 和 engineering PASS 都不算周期完成。

## 已完成生产线留下的可复用经验

- 付费生成前先做实际 reference preview approval。
- 每个单元生成后先过逐镜 Gate，再生成依赖它的下一单元。
- known-no-effect 上传失败要保留并停止盲目重试。
- 粗剪是审看工具，不是最终验收。
- 用户认为剪辑变差时，用户判断优先于本地指标。
- 方向改变时回到故事、coverage 和 references，不在旧剪辑上无限微调。
