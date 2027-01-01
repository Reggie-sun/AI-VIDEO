# Awesome Seedance Canonical Replacement Plan

目标是在保留即梦 CLI 唯一执行 owner 的前提下，把 pinned awesome-seedance 从“文档默认路由”推进到“canonical creative adapter”。计划按阶段推进，每阶段都有独立验收，不把未完成的 runtime 伪装成完全接入。

## P0 — Freeze and Inventory

任务

- 冻结 `SOURCE.json` commit、许可和逐文件 hash
- 收集上游 brief、reference-map、shot plan、prompt、deliverables、QA 输入样例
- 定义 supported fields、unsupported fields 和 typed blockers
- 保留现有 `open-video` pin tests 作为回归基线

验收

- source pin 可重开
- 无网络自动更新
- 依赖和第三方脚本没有被执行
- 形成 package fixture 和 field inventory
- 形成 keep/drop inventory，明确保留文档/数据文件，排除 runtime、scripts、CLI wrappers 和 `validate_plan.py`
- 记录唯一 upstream allowlist，SOURCE.json 是唯一逐文件 hash 清单
- 固定 upstream allowlist，并加入 CI guard 检查 import、subprocess 和 lifecycle write

## P1 — Adapter Input Contract

任务

- 新增内部 canonical adapter 输入模型
- 解析 brief、reference-map、ordered shot plan、authored prompt、QA intent
- 绑定 source bytes/hash 和 source path
- 验证 IDs、duration arithmetic、shot order、entry/exit state、reference order、rights/source
- 输出 typed validation errors，不写 Manifest/Registry

建议文件

- `src/ai_video/production/awesome_seedance_adapter.py`
- `src/ai_video/production/awesome_seedance_contracts.py`
- `tests/test_awesome_seedance_adapter.py`

验收

- malformed package fail closed
- unsupported field fail closed
- same package replay 产生相同 mapping hash
- dry-run 零 Provider calls
- valid golden fixtures、malformed fixtures、unsupported/lossy field fixtures 和 idempotency tests 全部通过
- canonical Registry/Manifest 在 adapter dry-run 前后字节不变

## P1.5 — Canonical Ingestion Boundary

任务

- Adapter 只输出 immutable Compiled Plan 和 Mapping Receipt
- 新素材先由现有 asset ingestion/Registry owner 预注册
- 通过 `ProductionStateCommitter` 原子提交 Registry/Manifest
- 失败时验证没有半写入状态

验收

- adapter dry-run 前后 Registry/Manifest 字节不变
- ingestion 与 Manifest transition 可重开
- symlink、越界 path 和 package schema 错误 fail closed

## P2 — Canonical Creative Projection

任务

- brief 映射到现有 brief/Story/Character/Scene
- shot plan 映射到 Shot/Storyboard
- reference-map 映射到 Registry identities 和 `ReferencePlanningIntent`
- ordered marker map 映射到 provider marker order
- speaker timeline 映射到现有 dialogue/performance/audio requirement fields
- authored prompt 原文保存为 evidence

验收

- mapping receipt 绑定 exact Shot/Registry/project hashes
- source rights/controls/must-not-control 全量保留
- entry/exit continuity 和 one-primary-action 通过 preflight
- 无第二 reference owner
- deliverables/QA 只作为规格和 rubric 输入，不得写运行状态
- unsupported、ambiguous、duration/aspect/reference-slot/camera 字段全部 fail closed

## P3 — ProviderBoundVideoRequest Bridge

任务

- 让 adapter output 进入现有 open-video/Shot Router
- 复用现有 compiler 和 `JimengVideoProvider.resolve`
- 对比 authored prompt、compiled prompt、ProviderBoundVideoRequest
- 检查 exact reference bytes/order/hash
- 对 CLI node ID 和 selected profile 做 preflight

验收

- ProviderBoundVideoRequest hash 可重开
- prompt 不被静默改写
- marker order mismatch 失败
- asset hash drift 失败
- fake transport 证明没有直连 CLI
- golden request fixtures 证明 ProviderBoundVideoRequest、reference order 和 mapping hash 可重开

## P4 — Canonical CLI Dry Run

任务

- 通过 `JimengCliTransport` fake runner 验证 account、upload、create、quote、confirm、admit、run 顺序
- 验证 one-submit 和 no-retry
- 验证 malformed node ID、wrong account、quote over ceiling、invalid create/quote/confirm
- 验证 `OUTCOME_UNKNOWN` 和 `KNOWN_NO_EFFECT`

验收

- 现有 CLI transport suite 通过
- 新 adapter integration tests 通过
- 不出现 upstream runtime call
- 不产生第二份 state machine
- fake runner 断言 zero external CLI/network execution，且输出 request 与 expected ProviderBoundVideoRequest 完全一致

## P5 — Fresh Jimeng CLI Smoke

任务

- 新建独立即梦画布
- 使用新 CLI profile 或现有已授权 profile
- 绑定一张 Registry reference
- 运行一个 5 秒 `seedance_2.6_flash` Shot
- 只走 canonical `VideoGenerationService.submit_once`
- refresh/fetch exact MP4

验收

- one accepted submit
- resource ID、dispatch、canvas、submit、status、fetch receipts 完整
- account/project/node/model identity 一致
- MP4 SHA、ffprobe、decode 通过
- 额度变化可解释
- smoke 必须证明 exact chain 和 post-commit state integrity，不能使用缓存结果或 Provider fallback

## P6 — QA and Creative Gate

任务

- 按现有 QA owners 映射 awesome rubric dimensions
- Gemini audio-understand exact MP4
- dense frame review、continuity review、sequence review
- HUMAN 1.0x 观看聆听
- 保留 PASS/FAIL/NOT_EVALUATED，拒绝 numeric auto-pass

验收

- required dimensions 全部 PASS
- analyzer evidence 与 human boundary 分离
- Shot PASS 后必须继续 assembled sequence review
- final acceptance 不由 adapter 或 upstream score 授权

## P6.5 — Semantic Parity Gate

本阶段同时验证 per-Shot input hash、package provenance hash、partial regeneration 和 rollback 后旧项目可读。

任务

- 复用 Registry asset 的 exact bytes/hash
- 覆盖 multi-reference reference planning、marker order 和 role duties
- 覆盖 Shot-level edit、repair、rerun 和 bounded partial regeneration
- 在现有项目上 reopen adapter output，并验证 Manifest/Registry 没有迁移

验收

- parity fixtures 全部通过
- adapter 失败不写 canonical state
- 每个未覆盖字段都有 typed blocker
- P7 前完成 rollback drill

## P7 — Default Route Switch

任务

- 只有 P0–P6.5 全部完成后，才把 open-video 默认入口从 docs-only pin 切到 canonical adapter
- 保留旧 run、Manifest、Registry 和 receipts
- 增加 feature flag 或显式 adapter version
- 记录迁移版本和 rollback route
- 先执行一次 rollback drill，证明旧 route 可以继续读取和运行现有项目/Manifest

回滚

- 关闭 adapter route
- 恢复 open-video 原有 pinned docs route
- 不删除任何旧状态
- 不重写历史 receipts
- 不向其他 Provider fallback

## Test Matrix

### L0 static

- pin、SOURCE hash、MIT license
- vendor file set
- no nested skill entry
- no upstream script execution

### L1 unit

- package schema
- reference role/order/rights
- exact bytes/hash
- shot entry/exit and duration arithmetic
- prompt mapping
- speaker timeline

### L2 canonical integration

- adapter → Shot/Registry/ReferencePlanningIntent
- adapter → ProviderBoundVideoRequest
- fake JimengCliTransport
- paid gate and one-submit
- UNKNOWN recovery and strict reopen
- no direct CLI/upstream runtime

### L3 real smoke

- fresh canvas/profile
- one 5-second Flash submit
- refresh/fetch
- SHA/ffprobe/decode
- Gemini audio/video review
- human acceptance boundary

## Definition of Done

- 上游创作流程对新任务是唯一默认输入方法
- 所有输出进入现有 canonical owners
- 即梦 CLI 仍是唯一 Provider 执行路径
- 无第二 Manifest、Registry、run-manifest、状态机或 fallback
- adapter mapping、ProviderBoundVideoRequest、receipts 可重开
- focused、related 和 smoke tests 通过
- 所有未验证边界和 human acceptance 条件写明
- upstream allowlist、no-runtime guard、semantic parity 和 rollback drill 都有新鲜测试证据

## Current implementation evidence

P0/P1 adapter work is implemented in
`src/ai_video/production/awesome_seedance_contracts.py`,
`src/ai_video/production/awesome_seedance_loader.py` and
`src/ai_video/production/awesome_seedance_adapter.py`. The focused suite is
`tests/test_awesome_seedance_adapter.py` and
`tests/test_awesome_seedance_integration.py`, with a replayable fixture at
`tests/fixtures/awesome_seedance_minimal/`. A generated mapping receipt is
`docs/awesome-seedance-mapping-receipt-20270101.json`.

The adapter is intentionally dry-run only. P2/P3 canonical Registry ingestion,
Shot Router binding, P4 fake CLI recovery, P5 fresh Jimeng smoke, P6 Gemini
evidence, parity gate and P7 route switch remain pending until their own fresh
receipts exist. This status does not claim a real MP4 or HUMAN acceptance.

## P2/P5 evidence update

P2 now carries explicit authored marker IDs, Registry asset IDs and provider
reference order. The adapter preserves the authored prompt in canonical
`Shot.intent` and emits both authored and provider marker mappings.

P5 completed on a fresh root, canvas, node and attempt. The exact smoke receipt
is `docs/awesome-seedance-p2-p5-smoke-receipt-20270101.json`, with detailed
evidence under `runs/awesome-seedance-p5-smoke-20270101/`. The submit was
accepted through `JimengCliTransport`, the MP4 was fetched through
`VideoGenerationService`, and Gemini audio-understand succeeded for the exact
MP4 SHA.

The default route remains blocked. The fresh technical and audio evidence is
complete, but semantic review is advisory with a low-resolution issue, GMI blind
review is `FAIL` on visible motion/physics and action-audio mismatch, and HUMAN
1.0x acceptance is still pending.

The P2 parity receipt now passes the exact sealed Shot content-hash check by
reopening the canonical Shot bytes through the package. Prompt bytes, Registry
hashes, provider order and ProviderBoundVideoRequest hash match the live request.
