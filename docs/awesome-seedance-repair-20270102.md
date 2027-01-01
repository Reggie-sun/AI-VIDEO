# Awesome Seedance Fresh Repair Attempt

用户要求根据 GMI 的定格、动作力度、声音匹配和结尾问题创建 fresh repair。
本轮确实创建了新的 repair root，并且没有复用失败 MP4。

## Direct verification

Repair root `runs/awesome-seedance-repair-20270102` 通过
`ProductionStateCommitter.bootstrap_initial_state` 写入了新的 Shot authoring
bytes。repair prompt 增加了从第一帧开始的眨眼、呼吸、肩颈、前臂和腕部运动，
比例匹配的链条动作，以及动作后的 reaction hold 和渐隐黑场。

随后执行了公共 dependency bootstrap 验证。它在验证 dependency graph 时停止，
因为旧 graph evidence 仍指向旧 project snapshot，而 repaired Shot 已经有新的
content hash。系统在付费提交前 fail-closed，未创建新的 canvas/node/attempt，
也没有生成第二个 MP4。

阻塞证据在
`runs/awesome-seedance-repair-20270102/evidence/repair-preflight.json`。

## Current gate state

旧 fresh smoke 的 exact MP4 保持 `NO_GO`，GMI 仍是 `FAIL`。本轮没有把旧 MP4
复用成 repair 结果，也没有把旧失败媒体标记为通过。下一步必须先为 repaired
Project 重建 dependency graph，再由 canonical owners 创建新的 attempt，之后
才能进行新的付费 submit、semantic review、GMI 和 HUMAN 观看。
