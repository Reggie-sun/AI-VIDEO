# Awesome Seedance Canonical Replacement Specification

状态为 proposed。本文定义“完整替代”的工程含义。它不把第三方运行时搬进 AI-VIDEO，而是让 awesome-seedance 成为唯一创作编译入口，之后继续使用现有 canonical owners 和即梦 CLI。

## 1. Goal

把固定版本的 awesome-seedance 创作工作流完整消费到现有 AI-VIDEO canonical 链路，使每个上游创作输出都能落到已经存在的 Character、Scene、Shot、Registry、Manifest、ProviderBoundVideoRequest、JimengCliTransport、ProductionStateCommitter 和 QA owners。

完整替代必须满足以下结果。

- 新创作默认从 pinned awesome-seedance package 进入
- brief、reference-map、shot plan、prompt、deliverables 和 QA intent 都可被 canonical adapter 解析
- 参考素材的 bytes、SHA-256、职责、顺序和 rights/source 绑定到唯一 Registry
- Shot 和 Storyboard 绑定到真实 project/registry revision
- ProviderBoundVideoRequest 的 hash 与编译输入一致
- 真实执行只走 `JimengVideoProvider → JimengCliTransport → VideoGenerationService → ProductionStateCommitter`
- 结果可通过现有 Manifest、dispatch、submit、status 和 fetch receipts 重开

## 2. Source Pin

上游源固定为以下版本。

- repository `https://github.com/LearnPrompt/awesome-seedance`
- commit `67df3707a4f25f860088790fb0a74d8f99a50cbb`
- license MIT
- local source directory `.agents/skills/open-video/references/awesome-seedance/`
- source manifest `.agents/skills/open-video/references/awesome-seedance/SOURCE.json`

`SOURCE.json` 是唯一逐文件 pin 清单，覆盖 UPSTREAM.md、LICENSE、editable template、deliverables、provider-capabilities 和 qa-rubric。

Adapter 必须在编译前验证 commit、逐文件 SHA-256、许可和文件集合。source drift 直接阻断。

## 3. Ownership

| 领域 | 唯一 owner | 适配规则 |
| --- | --- | --- |
| 创作方法 | `open-video` + pinned awesome-seedance | 上游输出先经过 canonical adapter |
| 剧情事实 | `ProductionBrief`、Story、Character、Scene、Shot | 不由上游 runtime 直接写入状态 |
| reference bytes | Asset Registry | 不建立第二份 upload map owner |
| reference duties/order | `ReferencePlanningIntent`、reference strategy、Jimeng authored prompt | 保留上游顺序，最终 provider order 由 canonical binding 决定 |
| provider request | Shot Router、`ProviderBoundVideoRequest` | 由现有 compiler 产生和封存 |
| Provider 执行 | `JimengVideoProvider`、`JimengCliTransport` | 即梦 CLI 是唯一 native execution path |
| 外部效果 | Paid Provider gate、permit、budget | 不由上游计划或 validator 授权 |
| 生命周期 | Manifest、`VideoGenerationService`、`ProductionStateCommitter` | 不引入第二状态机 |
| 剪辑时间 | `ResolvedTimeline` | 不使用上游 run-manifest 取代它 |
| QA | quality gate、Gemini audio/video evidence、HUMAN | 上游 rubric 只映射观察项，不能自动放行 |

## 4. Canonical Input Package

Adapter 消费一个 project-local package。package 可以由上游文档模板生成，也可以由人工编写，但必须保留原始 bytes 和 source hash。

Required inputs

- brief
- reference-map
- ordered shot plan
- authored final prompt for each Shot
- deliverables and QA intent

Optional inputs

- storyboard grid
- keyframe or endpoint declarations
- speaker timeline
- continuity notes

每个 Shot 的输入至少要能表达以下信息。

- stable shot ID
- entry state and exit state
- one primary action
- camera intent and axis policy
- ordered references with stable IDs
- reference duties and must-not-control fields
- dialogue timeline and speaker roles when audio is required
- exact authored prompt
- output duration and aspect ratio

## 5. Mapping Contract

### Brief and story

上游 brief 映射到现有 brief、Story、Character 和 Scene。剧情事实、人物身份、场景条件和关系目标进入现有模型。Adapter 不创建第二套剧情数据库。

### Shot plan

上游 shot plan 映射到一个 canonical Shot 和 Storyboard entry。每个 Shot 必须只有一个主动作。相邻 Shot 的 entry/exit state 需要满足现有 continuity contract。总时长、镜头顺序和 Shot IDs 必须通过本地 preflight。

### Reference map

reference-map 的每一项必须映射到一个 Registry asset 或被明确阻断。

Required fields

- stable asset ID
- source and rights metadata
- reference role
- controls
- must-not-control fields
- ordered position
- exact artifact path or source bytes

Adapter 将 reference-map 的职责投影到 `generation_intent.reference_planning` 和 Registry owner。实际上传顺序由 canonical `jimeng_ordered_bindings` 决定。Marker order mismatch、asset hash drift、role mismatch 和 missing rights/source 都必须 fail closed。

### Authored prompt

上游 authored prompt 原文和 SHA-256 必须保存为 source evidence。`seedance-authoring` 只做 selected model 的语法、reference token、版本和实际输入核对。它不能二次改写导演意图。

最终 ProviderBoundVideoRequest 必须由现有 Shot Router 和 compiler 生成。Adapter 不直接构造 CLI payload。

### Speaker timeline

问答镜头必须表达 speaker、start/end、text、on-screen 状态和 delivery intent。

- 画外审问者可以是 off-screen speaker
- 可见回答者需要 `lip_sync_required`
- 音频内容和声线观察由 Gemini audio-understand 提供
- analyzer evidence 不等于 HUMAN acceptance

## 6. Execution Contract

唯一执行链如下。

```text
awesome-seedance package
  → canonical adapter
  → open-video Character/Scene/Shot + Registry + reference planning
  → Shot Router
  → ProviderBoundVideoRequest
  → JimengVideoProvider
  → JimengCliTransport
  → VideoGenerationService
  → ProductionStateCommitter
```

Adapter 不得执行以下操作。

- 不 import 或运行上游第三方 runtime
- 不运行上游 `scripts/validate_plan.py`
- 不调用 `dreamina-canvas` 直连生成
- 不写第二份 `run-manifest.json`
- 不创建第二份 Registry、Manifest 或 lifecycle state
- 不在 upstream score 上自动 PASS
- 不从失败的 open-source workflow fallback 到另一 Provider

## 7. QA Contract

awesome-seedance QA rubric 的观察维度映射到现有 owners。

| 上游维度 | canonical evidence |
| --- | --- |
| shot sequence | open-video coverage + assembled sequence review |
| identity lock | Registry identity + continuity evidence |
| state handoff | continuity bindings + sequence gate |
| motion/physics | director preflight + exact MP4 review |
| spatial continuity | axis/coverage + continuity evaluator |
| audio | Gemini audio-understand + lip-sync + HUMAN listening |
| output hygiene | ffprobe + decode + output validators |

每个 required 维度只能是 PASS、FAIL 或 NOT_EVALUATED。上游 `N/A` 不能投影为 NOT_EVALUATED。只有 authored brief 明确声明该维度无关时，才能生成独立 EXEMPT 记录并从 required 集合移除。缺证据始终是 NOT_EVALUATED。

任何 required FAIL 或 NOT_EVALUATED 都阻止最终放行。评分只保留为观察字段，不成为 activation authority。

## 8. Receipts

Adapter 必须产生一个 hash-bound mapping receipt，至少包含以下字段。

- upstream repository and commit
- SOURCE manifest hash
- input package paths and hashes
- mapped project/Shot IDs and content hashes
- Registry revision and selected asset hashes
- ordered reference mapping
- authored prompt hash
- ProviderBoundVideoRequest hash
- unsupported fields and typed blockers
- adapter version

该 receipt 是 evidence，不拥有 Manifest lifecycle，不授权付费调用。

## 9. Acceptance Criteria

完整替代通过必须满足以下条件。

1. pinned source、许可和逐文件 hash 可重开
2. malformed package 在任何 Provider call 前失败
3. brief/reference-map/shot plan 能映射到唯一 canonical models
4. reference bytes、roles、rights/source 和 order 可重开
5. authored prompt hash 与 ProviderBoundVideoRequest 输入一致
6. adapter 不写第二份 run-manifest、Registry 或状态机
7. fake transport 测试证明 JimengCliTransport 是唯一执行入口
8. one-submit、UNKNOWN、known-no-effect、strict reopen 和 no-remint 测试通过
9. fresh canvas 上完成一次真实 5 秒 Flash CLI smoke
10. dispatch、submit、status、fetch receipts 和 MP4 SHA 可重开
11. Gemini audio/video evidence 已写入当前 QA owner
12. HUMAN 1.0x 观看和聆听仍保留为最终边界

## 10. Non-goals

- 不把 awesome-seedance 的 runtime scripts 搬进仓库
- 不建立 100-agent 或常驻 agent pool
- 不由上游 validator 取代现有 validators
- 不由上游 run-manifest 取代 AI-VIDEO Manifest
- 不把单条 Shot PASS 当作整片 PASS
- 不用技术 decode 代替创意验收

## 11. Mechanical Safety Boundaries

这些边界必须由代码和测试执行，不能只靠文档约定。

- adapter 的上游 allowlist 只允许 `UPSTREAM.md`、editable template、deliverables、provider-capabilities、qa-rubric 和 `SOURCE.json` 等文档或数据文件
- `.py`、shell、CLI wrapper、runtime module 和上游 `scripts/validate_plan.py` 永远不进入 adapter import 或 subprocess allowlist
- adapter 必须是 deterministic read-only compiler。它可以读取 package，不能直接写 Registry、Manifest、run-manifest 或 Provider state
- `deliverables` 和 `qa` 输入只能提供 schema、rubric 和 acceptance intent，不能提供新的运行状态、artifact record 或 lifecycle state
- unmapped、ambiguous、lossy 或 Jimeng-unsupported 字段必须 typed fail closed，不能静默截断、降级或 fallback
- CI guard 必须检查 upstream path 没有 import、subprocess、CLI invocation 或 filesystem lifecycle write

## 12. Semantic Parity Gate

默认 route 切换前必须通过 parity gate。它证明新 adapter 没有丢失现有 canonical 语义。

- Registry asset reuse 仍然支持 exact bytes/hash 和 source revision
- multi-reference `reference_planning`、provider marker order 和 role duties 保持一致
- Shot-level edit、repair、rerun 和 bounded partial regeneration 保持现有 request lineage
- existing Manifest/Registry projects 在 adapter route 下可 reopen
- adapter 失败时不会污染 canonical state
- upstream plan 的每个未覆盖语义都变成 typed blocker 或明确的 canonical field

Parity gate 未通过时，P7 不能切换默认 route。

## 13. Contract Clarifications

### Adapter write boundary

Adapter 只产生不可变 Compiled Plan 和 Mapping Receipt。它不直接写 Registry、Manifest、run-manifest 或 Provider state。新素材的 bytes 由现有 canonical asset ingestion/Registry owner 预注册，再由现有 `ProductionStateCommitter` 原子提交 Registry/Manifest。中途失败不得留下半写入状态。

### Package format and path safety

Package 根目录必须有 `package.json` 和固定 `schema_version`。JSON 使用 canonical serialization，Markdown/YAML 同时保存原始 bytes hash 和规范化语义 hash。所有 path 必须 project-relative、无 `..`、无绝对路径、无 symlink，并通过 no-follow contained-path 检查。

### Prompt and reference hash invariants

同时保存 `authored_prompt_hash` 和 `compiled_prompt_hash`。两者的差异只允许来自 reference marker/token 绑定，必须保存 controlled transform diff 和 mapping hash。动作、对白、节奏和普通措辞不得静默改写。reference-map order、canonical provider order 和 authored marker order 必须逐项对齐，任何 mismatch fail closed。

### Shot-level lineage

每个 Shot 保存独立 `per_shot_input_hash`。`package_provenance_hash` 只描述 package 来源和集合，不能替代 Shot lineage。单镜头 repair/rerun 只改变受影响 Shot 及其后续 request lineage，未修改 Shot 的 hash 必须保持。

### Mechanical no-runtime guard

CI 必须检查 upstream allowlist 之外的文件不能被 import、subprocess、CLI wrapper 或 lifecycle writer 调用。`deliverables` 和 `qa` 只能作为 schema/rubric intent，不能提供运行状态或 artifact record。

## Implemented adapter surface

`src/ai_video/production/awesome_seedance_adapter.py` now provides a read-only
`AwesomeSeedanceCanonicalAdapter` and `compile_awesome_seedance_package`. It
verifies the pinned `SOURCE.json`, the six-file allowlist, each SHA-256 and the
MIT license before reading a package. Package paths, symlinks, runtime files,
unknown fields, reference bytes, rights, roles, order, authored prompt bytes,
shot timing and prompt marker order fail closed.

The output is an immutable `AwesomeSeedanceCanonicalPlan` containing existing
`ProductionBrief`, `Story`, `Character`, `Scene`, `Storyboard`, `Shot` and
`GenerationIntent.reference_planning` / `ReferencePlanningIntent` projection,
lossless Registry binding evidence and a
`awesome-seedance-mapping-receipt/1`. It never writes Registry, Manifest,
`run-manifest.json`, provider state or lifecycle state. The helper
`attach_provider_bound_request` accepts a request already produced by the
existing Shot Router and checks the exact Shot content hash before attaching it.

QA intent remains evidence. `NOT_EVALUATED` is preserved and `EXEMPT` requires
an explicit irrelevant-dimension declaration in the brief. Upstream scores do
not become canonical PASS.

## P2/P5 route gate

The adapter accepts a stable authored marker ID such as `image:0`, an explicit
canonical Registry asset ID and an explicit provider marker order. This keeps
the authored prompt bytes unchanged while allowing the existing Jimeng compiler
to emit native reference slots. The P5 smoke recorded the mapping, request,
dispatch, canvas, submit, poll, fetch, MP4, technical media and Gemini audio
receipts in a fresh root.

The default `open-video` route must remain unchanged until semantic video review,
assembled sequence review and HUMAN acceptance are complete. A real accepted
submit and a Gemini audio observation do not satisfy those final gates.
