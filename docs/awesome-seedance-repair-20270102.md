# Awesome Seedance Fresh Repair Attempt

修复 prompt 已按 GMI 指出的定格、动作力度、声音匹配和结尾问题重写。
repaired Shot 通过了 public bootstrap、dependency graph、QA final-text mapping
和 canonical prepare。

随后创建了 fresh canvas、fresh node 和 fresh attempt。canonical 提交在
reference upload 阶段停止，`ProductionStateCommitter` 已记录
`paid_provider_known_no_effect`，没有进入 provider generation，也没有生成新的
MP4。旧失败 MP4 没有复用。

- project `361b95f1-66c7-4e81-8990-ce6ef4d612da`
- node `node_a1rep202702`
- attempt `awesome-seedance-repair-20270102`
- request `37fa21c8bbaac6ed73a09f307903f47ec81761da9d07476cbd51c2830c617d27`
- evidence `runs/awesome-seedance-repair-20270102/evidence/repair-preflight.json`

因此新的 semantic、GMI 和 HUMAN receipt 不能生成，默认 route 继续 BLOCKED。
