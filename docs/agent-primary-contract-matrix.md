# AI-VIDEO Contract Routing Matrix

## Audio Understanding Evidence

`ai_video_mcp/audio_understanding.py`独占Gemini官方inline WAV request/response、exact source/audio/model/wire fingerprint和secret-safe单次transport；不读ambient credential、不retry/redirect/upload/fallback、不创建Production state或paid operation。
`tools/audio_understand.py`独占configured media root内no-follow exact bytes、临时完整PCM分析derivative、无网络preview与trusted operator injection。真实runtime负责实际qualification/authorization/budget/egress/durable intent/one-use消费；未绑定时无POST，不以JSON/测试permit替代。新工具不自动产生qualified profile或QA authority。
`audio_operator.py`是该injection seam的development-only operator：单一exact intent/reservation/consumption及outcome artifacts、有限一次count/window/内部budget、指定credential supplier；不修改Production Manifest/paid ledger、不借generation permit、不授予Production qualification。supplier先经`ai_video.production.dotenv_source`读仓库根`.env`的exact `GOOGLE_API_KEY`（固定路径、no-follow regular file、64 KiB上限、重复key即fail closed、不展开变量），无值再查exact Secret Service `GEMINI_API_KEY`，均无则fail closed；不读进程环境或其他文件。2026-10-30用户授权修订前的旧规则为"runtime不读`.env`；用户指定私密文件的一次bootstrap只可转存到exact Secret Service，不成为自动fallback"。
`server.py`仍独占serialized MCP注册；`video_analyze`显式opt-in把audio观察放入原response，默认旧调用/输出不变。`generation_feedback`/`analysis_client`只投影exact source与non-secret operator接线，`GenerationAnalysisEvidence`重开同一fetched SHA/size及audio request/result身份；selected evaluator/presentation/committer仍独占finding和Production记录。
用法只归[工具文档](audio-understanding.md)。模型时间戳不代canonical trim/sample，Whisper不代音义，工具与工程PASS不代真实听音或human1.0x；现有Paid owner不支持audio operation的缺口保持，不冒充generation permit。Checks归`mcp_tests`及原generation feedback、reader、state、Architecture验证。

## Grok Subscription Media

`grok_auth` 独占 device OAuth、exact Secret Service、account/expiry 和显式 refresh；未知 rotation
不重试。`grok_subscription` / `grok_billing` 只读 usage，不能证明 included-only；默认阻断 live。
`grok` / `grok_image` 只拥有 native payload、response 和 bounded transport；selection、paid/count
ledger、intent 与 unknown 仍归原 Router/service/committer。`remote_image` / `_remote_image_reader`
重验 paid joins、wire 与 conversion；post-submit activation proof 不授权 POST。
`image_bytes` 独占 exact PNG measurement，原 public imports 保持。remote generated PNG 必须具
所选 image adapter identity、complete egress/cost、strict image/paid lineage；旧 local serializers/hash 不变。
订阅次数单独识别零现金 reservation，不替换同币种既有现金账本。`fps=None` 不允许 frame-count
timing；fixed requirement 不降级为 nominal。协议/live 阻断见 [Grok Provider](grok-provider.md)，
checks 归 `grok_media_provider_tests` 与原 shared suites。
`grok_profile` / `grok_video_controls` 独占不可变模型清单与 keyframe/voice hard controls；
`grok_video_request` 只投影 exact Registry bytes 到三个固定 operation paths。subscription authority
封存 model + operation，edit 不授权 extend。`grok_video_measurement` 在 canonical artifact/reader
重验 requested resolution、pure I2V 比例与 edit/extend 继承 raster/duration；`video_geometry`
重验 adaptive raster 的显式 ratio，不能用 metadata 自我断言代替 probe。
Commercial Planner handoff 完整意图采用已有 v4 并保留 conditioning/voice routing；Router 对
v3/v4 执行同一 approved-first-frame lineage 校验。`_remote_video_product_prompt` 从 sealed product
fidelity 投影 native prose，由 shared remote grammar 重编；无新 approval 或 identity owner。

## Seedream Original Image And Single Reference

`seedream.py` 只拥有已选 `doubao-seedream-5-0-pro-260628` 的单张 T2I/显式单 PNG 参考、exact Ark endpoint、
bounded transport 与原始 PNG response；不注入 Grok identity、订阅资格、自动重抽或素材库准入。
`ImageGenerationRequest /4` 允许该 profile 无参考输入，保留旧 request/preview hash；
`image_candidate.make_image_candidate_preparer` 纯构造原 image activation candidate，
`canvas_image` 只装配既有 P5 inputs，不重算 timeline。remote submit 前必须已注入 preparer。
写入仍由 `ProductionStateCommitter.generate_remote_image_asset` 独占，Paid Provider owner
封存内部 upper bound、exact egress 与一用 permit。reader 核对 `seedream-wire` 原字节、paid join、
request/result/Registry 身份；原 PNG 不转换，unknown 不重试。Canvas 引用 canonical 生成图时，
resource ID 必须是当前严格重开的 output asset ID；该映射不证明 Provider admission 或人类验收。
检查归 `seedream_image_tests` 与既有 image/Registry/Canvas suites。

`image_candidate_frontier` 仅经同一P5 baseline projection辨别未变的既有asset/nonfresh节点；desired已变的无关节点仍拒绝。
`close_remote_image_materialization_failure` 只由显式operator通过唯一committer关闭paid已ACCEPTED且完整retained PNG/result/provenance的local materialize失败；typed `image_materialization_failure` pointer由标准reader/恢复owner重验并保留原图。真正paid unknown、mixed candidate、缺证或stale拒绝；不POST、不激活、不释放原paid reservation，不代表Shot QA。

单参考必须 opt-in `allow_single_png_reference=true` 的新 immutable profile；旧 profile 的
序列化/hash 与纯文字 request `/4`、result `seedream-original-png/1` 保持。新 request `/5`
只允许一个 `scene` binding，`seedream_reference` 独占 exact PNG/bytes/geometry measurement、
reference accounting 与 result version `seedream-single-reference-png/1`；injected resolver 沿
canonical Registry binding 返回原 bytes，adapter不读任意路径/URL、不猜 bbox/mask、不改写prompt。
preview封存图片SHA/bytes/MIME，permit前重验同一preview，原PNG output及其 paid/provenance不变。
坐标编辑接口支持不证明clean plate几何/七倒影保护，也不授权POST；raw MP4逐镜Gate独立保留。

## Canvas Masked Image Workflow

`image_edit_mask` 独占binary PNG mask/geometry/SHA与保护区RGB像素验证；白编辑黑保护，拒绝soft/alpha/全黑/全白或重采样。
新`ImageReferenceBinding.role=edit_mask`绑定Scene的Registry image与creative revision/hash；仅local request `/6`
允许严格`character,scene,edit_mask`三引用，Scene/mask同owner不同asset。原request `/1–5`字节/hash保持。
mask沿既有preview accounting、provenance references和P5 input_artifact_ids进入依赖，不建第二state/ledger。
image intent/activation和标准reader重开相同Registry bytes，保护区像素变化不得activate。

`comfy_image_workflow_contract`独占旧Qwen/FLUX与新增`qwen_image_edit_2511_masked_local`的sealed拓扑；
`comfy_image`仍独占loopback profile/runtime、transport与一用permit。新路线Scene作latent/Qwen image1，
Character作image2，mask经ImageToMask/SetLatentNoiseMask与最终ImageCompositeMasked；禁止交换身份/场景、
旁路noise mask或最终保护合成。旧profiles/templates/bindings不改；没有Pose/Depth ControlNet或云mask扩展。

`canvas_image_workflow`仅从current Character/Scene/Registry准备exact request/preview/profile；
`CanvasProductionService.prepare_image_workflow`和既有CLI同名action无Provider或state副作用，不加载operator runtime。
`production/image_preparation`独占显式pad/crop/binary mask/letterbox像素准备与content-addressed source/operation receipt；
`letterbox`仅把完整原像素居中放入显式纯色画布（每边≤8192、总量≤16Mi像素），禁止缩放或裁掉source；旧pad仍只作右/下最小8像素补齐。
创作修订退役完整render-domain后，reader沿同一成功render attempt成对绑定last-render pointer与exact origin graph，核对四类节点、artifact/fingerprint及完整SUPERSEDED证据后才允许保留历史output；任何active render-domain仍须匹配Manifest pointer，旧输出不计新项目fresh或Final Acceptance。
`CanvasProductionService.prepare_image_assets`返回保留旧assets的Registry候选/PreparedArtifacts，既有
`revise_authoring`和committer才可持久化。标准reader复验同一leaf，不反向依赖Canvas或伪称human/web import。
真实生成仍经已配置candidate preparer的`ProductionStateCommitter.generate_image_asset`，不新建workflow生命周期。
输入/工程PASS不证明mask内剧情质量、clean plate、视频连续性或human acceptance。
checks归现有`production_image_tests`、`canvas_production_workflow_tests`和reader/state/dependency/Architecture gates。

## Character Performance Direction

[导演排演](director-shot-preflight.md)由 `production/director_preflight.py` 读取既有字段，串起 Canvas 草稿、
编译正文、导演证据和构图事件。独立 `scripts/director_preflight.py` 只读本地剧情草案，不能创建请求。
`performance_reference.py` 和 `dynamic_reference_strategy.py` 给出分角色、分职责的参考建议。
显式 `--alignment` 由 `scripts/director_alignment.py` 核对草案、帧角色和文件摘要，
`scripts/reference_landmarks.py` 从已知框定位，`production/reference_alignment.py` 仅比对投影横坐标。
`production/reference_delivery.py` 核对编译槽位与用途，外部发送和成片质量另取实际证据。
`performance_rehearsal.py` 依原相位横向展示逐人动作，`camera_blocking.py` 在作者声明的世界坐标中
投影静态点。两者均无时序、表演质量或媒体验收权。任何草稿片段映射都不能代替选定的 QA 规则。
[离线复核](director-shot-preflight.md#离线复核) 由 `scripts/director_review.py` 核对原片与稿件身份，
调用 `director_timing_review.py`、`director_camera_review.py` 检查源片时差和静点位移。
只读提示不写入 QA、Manifest 或时间线，不授权生成。

`production/video_requirement.py::PerformanceIntent.character_directions`（兼容导出）沿既有 intent 独占逐人物表演输入；
`production/performance_direction.py` 拥有 pure 类型、exact cast coverage、相对阶段顺序与确定性文字表达。
`production/performance_authoring.py` 只检查新生成的显式填写和既有 selected QA acceptance/raw_generation
analyzer/human 覆盖，提供 read-only preview；不默认生成表情、不创建 finding 或质量状态。
`GenerationFeedbackOrchestrator.prepare` 在 GENERATE_ONCE 编译前、`GenerationDecisionExecutionBinding.create`
在 fresh creation 时要求完整参数。使用既有绑定写入新请求时同样重查。历史回放按 Manifest 中的绑定、
请求指纹和实际收据识别。中英文完整原段与片段映射分开验证，逐拍验收覆盖 `phase`。
既有 reader 和缺省序列化保留。
rich remote/local H3 沿原 grammar 表达；preserved source 只承认作者已写入的完整表演段落及 coarse 原句，
原文缺表达拒绝，不自动补写。Canvas preflight/reference-control 读取同一 intent 与验收条目，仍为 model guidance。
角色身份归 Character/Shot，最终时序归 ResolvedTimeline，required finding/裁决归现有 QA；不得另建表演timeline、
人物状态库、renderer、自动 FACS 控制或 Provider fallback，也不得把字面覆盖当作真实表演自然。
Agent 必填操作归[workflow](canvas-production-harness.md#character-performance-authoring)，checks 归现有 generation
feedback/requirement/Canvas suites 与 task Architecture Gate。

## Current Shot Close Expression

`video_requirement.py::GenerationIntent.close_causal_facts` 是existing intent内的optional authored
current-close preimage；复用`video_transition.CausalDimension`，十维必须完整且与唯一
`close_state.state_hash`精确一致。author逐维声明，不从局部action/performance/space/camera推测。
`_causal_state_expression.py`拥有canonical ordering、hash/endpoint验证与deterministic fact rendering；
current close从sealed requirement独立投影，不由sequence opening evidence授权，等digest亦不例外。
remote/local保持独立native grammar；local H3/T8 consumers共用existing sequence opening owner和close
projection，arbitrary hashes unsupported。compiler重编exact grammar，seal仅在verified lexical view中移除。
`generation_evaluation_criteria.evaluation_items`从execution requirement派生完整close问题；selected QA
仍引用exact close hash，question绑定requirement/Shot及raw request/media。presentation/experience/diagnosis
重开同一preimage；新facts不接受hash-only旧问题的PASS。旧无facts serialization与历史证据不重写。
offline scripted bootstrap只证明标准reader/committer/evaluator wiring，不证明real terminal quality。
见[current-close spec](superpowers/specs/2026-10-05-current-shot-close-expression.md)。

## Sequence Authoring Boundary

原文复刻使用 Shot optional `preserved_source_expression` 封存原始 text/reference parts、
implicit first frame、exact imported image IDs/SHA/roles 和有据的 opening/closing 子集。
`production/seedance_source_expression.py` 唯一拥有纯模型/原文到 `图片N` 的机械映射与状态 grounding；
quote 必须字面来自原 text，reference 仅表达 exact selected image 的静态身份，不覆盖动态状态。
`ContinuityTransitionPolicy/3` 只用于 `identity_style_carryover` + `causal_ellipsis` 的叙事切镜：
缺维表示未要求，禁止填假状态；partial column 必须与双方 approved source grounding 完全一致，
opening 仍由现有 sequence owner 在重开 accepted predecessor 后签发，禁止 caller 自证。
跨 stack 的 prior Router seed 可由该 owner 签发静态身份 selection expression；它重开
current snapshot/adjacent accepted media，不能执行。Production execution binding 没有物化
sequence edge 时拒绝 start/submit；selection-only validation 仅归 destination selection owner。
同一 source owner 为 Seedance compiler/3 与 METASO H3 compiler/1 分别重编
`seedance-preserved-source-v1` / `metaso-h3-preserved-source-v1`；精确 compiler allowlist 不开放旧 Seedance/2 执行，旧 prompt-only helper 兼容保持。
原文 text 逐字保留，只有 chips 转图片序号；不代替 v4、voice、conditioned 或 FULL 路径。
`generation_execution` 在 binding 创建与执行前重开封存数据，并由同一 source owner
重验最终 prose、完整 image bindings 及 measured metadata；重新计算 hash 不授权扩写或遗漏引用。
同一 source owner 还重验 typed opening/closing 的 authored facts/hash、subject endpoint 和
common compiler 的 recipe expression coverage；原文及图片正确不允许未表达的 rich intent。
实际执行重验由现有 sequence owner 从 current project 重开 opening authority，
selection-only seed 不获得执行权限，完整 compiler 与执行边界共用原有 coverage 算法。
Canvas subject 的 main/aux 全部保留 IDENTITY，planning 仍要求 exact Character owner；
authoring revision 在 source 校验前使用显式 Registry 或 current `previous.registry`。
旧无 optional field 的 Shot bytes/hash、v2 十维、物理末态/C2/C4 和 QA/activation 约束保持。
partial close QA 从同一 authored preimage派生，原文/字节映射不证明模型身份或视觉连续性。

`canvas_production.CanvasProductionService` 是 application caller：消费 source adapter 的完整 inspection
及显式导演数据，生成既有 creative artifacts 的 identity/hash，经唯一 committer 批准/bootstrap/revise。
`canvas_assets` 仅测量显式本地 PNG 并准备 Registry；source pointer 是导演声明，不证明平台 bytes 或采用。
`canvas_video_assets.prepare_canvas_video_assets` 对显式本地 MP4 做 contained/no-follow exact copy 和
固定 file-only ffprobe 测量，准备既有 Registry 2.2 与 immutable local-selection receipt；
`canvas_source_expression` 重验 snapshot/node/resource、video role、bytes、metadata 和 receipt。
这些不是 Provider probe/provenance 或 accepted predecessor，不替代逐镜 QA 与 accepted-state lineage。
optional generated-source copy由 `canvas_image_provenance` 重验contained外部生成record的原bytes及
实测image身份并准备immutable provenance artifacts；不推断fictional identity或替代Seedance human/egress gate。
`canvas_planning` 派生 current Planner/Router 输入，实际 accepted source/末态/C2 materialization 仍归下列 owners；
缺 boundary 不默认为独立，declared continuity 不允许降级。`canvas_dependencies` 只调用既有 graph/resolver 和
strategy transition；`canvas_composition` 只构建 CompositionSpec，不解释源 ticks 或建立第二 timeline。

`canvas_source_revision`独占上层当前section/旧part处置声明的校验，从canonical authoring input重开baseline；历史不拼入新prompt，不自动改写自然语言或替代原文compiler。`canvas_visual_style`独占显式画风anchor、逐图/owner/current-style SHA覆盖及最终native引用/scope一致性；whole-shot与显式mixed-reference区分，legacy未声明不冒称覆盖。声明随原director provenance保存，仍由`canvas_authoring`准备、唯一committer修订；`CanvasProductionService`在重开/prepare/start复验。两者不拥有Production schema、Provider选择/调用或审美/媒体验收；用法与边界归[当前输入修订](canvas-production-harness.md#current-inputs)，checks归原Canvas workflow suite。
逐镜显式 MCP evaluation 后才 validate/activate/下一镜；resume、unknown、permit、paid 和恢复仍由既有 owners 裁决。
`prepare_repair` / `start_repair` 只把同task的显式 intervention 交给原 GenerationFeedbackOrchestrator，
前序须有 exact terminal quality-rejection；不自动关闭失败或POST。`canvas_recovery` 仅从 canonical binding
（或原committer验证的closed-unsubmitted evidence；必须无任何paid intent/reservation/effect）
与关闭receipt选择无分支的唯一successor，不按日期/Manifest顺序猜当前版本；unknown、未关闭、fork均阻断。
native WAV 提取仍归 `generated_video_audio`，其 Manifest 能力判断复用 `manifest_schema`；不降低 Registry/源 bytes/预算检查。
render replay 重开原始 begin identity，deliver 只读 exact final target，不签 human acceptance。
`canvas_project_data` / `scripts.canvas_production` 是共用数据入口；sealed input 由
`production.authoring_input` 验证，经 bootstrap/committer 存入 immutable evidence，reader 重开。
可选 `videos` 沿既有 `prepare_canvas_video_assets` 导入，ffprobe 由 API/CLI operator 显式注入；
PNG/MP4 合并保留全部 Registry 记录并拒绝重名，普通视频仅接受 `existing_video` / `video_reference` 职责。
首次本地测量不接触 Provider；resume 使用 immutable 项目输入，不重测或重新批准源文件。
`canvas_preflight` 只投影已校验 source/Director/Registry 的全序列参考职责、来源与待提取状态；
共享 CLI 在 author validation 后输出，resume 沿上述 immutable reader，不实例化 operator runtime。
它保留语义 owner、实测媒体规格、同字节组及生成/采用时序，不自动去重、选路或判断白模合格。
`production.video_reference_controls` 只解释既有 `PreparedGeneration` 的选中 request：
semantic evidence/native index、控制限制及原 QA 要求；参数复用 selected adapter 的实际 payload builder，
不物化 URL、lookup credential、调用 transport 或 mint permit。CLI 不序列化运行时 Provider。
它不拥有 Provider admission、paid permission 或 QA acceptance；未产生状态不伪装为真实输入。
逐目标输入声明由原 `RequirementExpression.input_control` 独占，引用角色/id/SHA/owner 与职责、
原生片段和 scope 沿原 recipe/compiler 校验；启用后须覆盖全部 raw 非 diagnostic 目标。
`generation_input_control` 是同一 compiler 的纯校验 helper，preview 复用问题码，不另建目标、选路或验收 owner。
`generation_feedback._expressions` 保留新映射的 authored native fragments；legacy bytes/hash/投影保持。
Compiler unsupported 仍保留候选目标与输入失败证据，不能冒充 actual route；普通视频不自动取得白模职责。
`canvas_handoff` 只准备 accepted source 的实测普通中间帧及 selected-state MCP Gate；
中间交接必须有 approved `state_reference`，缺计划/缺证均阻断后镜，不能制造 terminal/semantic acceptance。
`canvas_target_gate` 只投影/核验同一后镜的 selected generation QA rows 与原 generation findings，
source-frame Gate 不能代替后镜；不新增 acceptance store 或 review lifecycle。
`composition_order` 只投影到 CompositionSpec；native WAV 匹配 exact request 并用 canonical trim。
`canvas_review` 从 ResolvedTimeline 构建接点材料，沿既有 P6 与 final-output policy，
没有第二 QA lifecycle。操作见 [Canvas Production Harness](canvas-production-harness.md)。
验证归 `canvas_production_workflow_tests` 与原 production/audio/voice checks，scripted PASS 不证明制作效果。

Development-only入口`scripts/canvas_sequence_packet.py`保留显式节点/原timeline顺序、完整原文、
共享引用和typed boundary authoring；缺边界BLOCKED，不推断生成间state。旧rich packet入口不变。
`scripts/canvas_sequence_handoff.py`重验source/selection、Shot identity及Storyboard顺序后调用既有adapter；
原文冲突/缺证阻断，计划引文不是实际末态；边界组合校验复用`production/video_transition.py`。
该包不写Production、不授权submit或验收，现有sequence adapter仍唯一拥有accepted source materialization；
操作见[Continuous Canvas Production](canvas-continuous-production.md)。Focused checks归既有canvas_reference_packet_tests。

顺序 owner：selected `Storyboard.beats[].shot_ids`；authoring/revision 与 mutable acceptance
仍由 `ProductionProject`、Registry、Manifest 和唯一 `ProductionStateCommitter` 管理。
`planning/sequence_continuity.py::build_sequence_video_planning_request` 是唯一通用 typed edge
adapter，复用 `PreviousShotState` constructor 和 `ContinuityTransitionPolicy v2`；
source accepted execution/close state 与 target sealed open state按完整 causal column核验。
`prepare_sequence_shot_for_existing_production` 经 Planner/Readiness，feedback handoff重开source
activation及authoring seal。缺证不得降NONE；独立/reset/carryover显式分类。
`production/_sequence_source.py`共用只读accepted proof，public resolver/execution重验activation、
adjacency、intent及stack；FULL source close要求exact hash-bound analyzer/human PASS，技术PASS不足。
C2 keyframe preparation仍属既有image/committer owner，adapter不生成或伪造图。
same-stack destination route从accepted source execution binding唯一派生，supplied route/stack仅作
exact assertion。cross-stack不得消费裸route/candidate作为selection：必须由既有
`GenerationDecisionExecutionBinding`证明exact neutral seed已经经canonical Router选择；
既有route binding additive保存该type的canonical JSON，Production reopen重算decision并重验
current target/intent/snapshots/lifecycle/stack，并以既有authoring seal核对prior selection的seed hash，
public resolver/execution不能跳过此关联。先前selection不授权最终sequence requirement；
binding保存既有materialized `VideoPlanningRequest`的canonical preimage；reopen校验实际final
requirement的source request hash、内嵌policy及prior neutral seed，禁止完整policy/proof移用于另一个request。
同seed hash的自洽projection仍须经`VideoPlanner.plan` / `require_current_video_plan`重新验证。
`production/generation_preflight/`独占这套pure derivation/readiness，序列读回重算exact neutral seed与
sealed final request。`planning`和`quality_gates`保留原公开入口。`ARCH103`覆盖共享preflight并阻断
Production到上层Planning/QA/Q0的依赖。原有到期例外已移除，历史证据见[修复方案](superpowers/specs/2026-11-21-planning-preflight-boundary.md)。
最终仍经Planner/Readiness/Router，不允许循环使用自身continuity route完成初始selection。
当前 sequence API 另有上方共享 application caller；它允许真实导演决策点暂停，不是无人值守创作或自动验收。
测试不证明真实画布媒体已接通。
禁止prompt推断、第二state/schema/sequence writer、legacy state token代替v2事实，或把工程READY
当真实媒体PASS。验证由existing Harness `video_planner_tests`、Readiness/Router/feedback suites路由；
具体scope见[bounded spec](superpowers/specs/2026-10-04-sequence-continuity-materialization.md)与
[route authority amendment](superpowers/specs/2026-10-04-sequence-route-authority.md)。

## Agent Rule Migration

`.agent/harness/agent-rules.yaml` 只拥有 migrated rule 的 existing check references、offline
proof boundary 与 guide/context budgets，不复制 surface owners、argv 或 changed-path patterns。
`scripts/agent_rules_gate.py` 是只读 Development Governance owner，校验非空 registry、known/routed
checks、context registration、UTF-8 bytes/lines 与 contained Markdown links/anchors；
`agent_rules_check` 每轮执行，control-plane/Harness delta 另跑 `agent_rule_invariants` 的 existing
CLI/reader/timeline/dependency/replay tests。Mutation/failure evidence：`tests/test_agent_rules_gate.py`。
全部 argv/routing 仍由 policy 独占；不 import Product Runtime、不读 credential、不 intercept arbitrary
Agent commands、不代替逐 Shot MCP、外部授权或成片 human acceptance。Host recipe 的未自动化部分明确保留。

## Overall Visual Quality

`visual_quality.py` 只提供视觉 authoring 与 evidence 叶类型；五项要求进入原
`FinalOutputContract`，`final_output_review.py` 在现有 SEMANTIC 路径检查帧引用与
全片观看声明。`ProductionStateCommitter` 继续独占 QA activation、review 和最终验收。
旧 visual_dimension 缺省 bytes/hash 不变；无视觉要求的历史政策不追溯改变。
`scripts/visual_quality_report.py` 仅生成绑定现有 MP4/截图的开发侧 HTML/JSON，
可消费原完整 `FinalOutputContract`，保留非视觉要求并复用同一裁决器；旧视觉专用
packet 不被提升成完整作品验收，报告不自动检测叙事/音频或拦截聊天交付。
不是 Production writer 或人类验收 host。详细使用与边界见
[Visual Quality Gate](visual-quality-gate.md)；focused checks 为
`tests/test_production_visual_quality.py`、`tests/test_visual_quality_report.py`，
mandatory routing 由 Harness `visual_quality_tests` 独占。

连续片开发侧交付前的 Harness `prepare-assembly-review` / `verify-assembly` 由
`scripts/agent_harness_assembly.py` 适配既有 `junction_review.py`；仅重开当前MP4、唯一
ResolvedTimeline、HyperFrames report与逐刀观察绑定，严格要求重复动作、状态连续性、节奏和声音证据。
不生成媒体、推导第二时间线或写Product state；缺失/陈旧/FAIL/NOT_EVALUATED不能签接点PASS。
它不自动识别动作或证明人实际观看，旧visual-review默认语义保留，具体用法归
[Assembly Harness Entry](visual-quality-gate.md#assembly-harness-entry)。

## Creative Goal Development Binding

`scripts/creative_goal_binding.py` 是 development-only 的只读引用检查 owner，显式加载既有
Director v4 validator，消费 exact UTF-8 source、coverage 和 `FinalOutputContract`。它只校验
intent→constraint→unit→requirement 关系及 contained file identities，不提取用户意图、推断
自然语言 scope、裁决创意或写 Production state。v3 与合法空 v4 inventory 的旧 validator
行为保留；新链要求有效 inventory 和完整 user bindings。

`scripts/visual_quality_report.py` 消费相同 preflight，`/3` packet 保存四份 original-byte
snapshot，reopen 只读封存文件，拒绝 drift/escape；`/1`、`/2` 仍按旧范围可读。
`final_output_review.py::adjudicate_final_output_details` 独占共用有效逐项计算和全局 gaps，
原 `adjudicate_final_output` 仅投影 aggregate，FAIL 优先/incomplete 阻断语义保持不变。
报告分开展示 raw answers、有效结果和引用来源，不新增 persisted schema/acceptance truth。
Product Runtime 禁止反向 import `scripts` 或 Skill；源引用与结构 PASS 不证明语义充分、
实际观看、用户满意或 Production acceptance。

Focused verification：`tests/test_creative_goal_binding.py`、`tests/test_visual_quality_report.py`、
`tests/test_production_final_output.py`、`tests/test_open_video_skill.py`、
`tests/test_runtime_skill_boundary.py`；新 helper 与报告 mandatory routing 由 Harness
`creative_goal_binding_tests` 独占。创作操作细节由
[Creative Completion Practice](../.agents/skills/open-video/references/creative-completion.md) 维护。

## Voice Source Routing

`voice_routing_contracts.py` 拥有可选 `voice-routing/1` authoring；`voice_routing.py` 只读构造
feasibility 和 exact handoff observations。Planning 投影同一 canonical Shot 要求，既有 candidate
builder 枚举 NATIVE/SEPARATE，`generation_decision.py` 保持唯一 selector，硬要求优先、native
仅同等候选 tie-break。旧 `AudioNeed.REQUIRED` 仍为 native required；AUTO OPTIONAL 不取消对白。
旧字段缺省序列化/hash不变；voice route 的稳定 fit scope 不携带 mutable budget/readiness state。

`voice_routing_handoff.py` 在调用既有 `ProductionStateCommitter.generate_voice_asset` 前验证
当前视频/声音布局与 exact MiniMax / ElevenLabs request、preview、credential reference 和 materializer；
不拥有 lifecycle、Provider 选择、购买、预算、activation 或 recovery。缺能力/证据、失败与
unknown 必须停止，不能静音、切路线或混用 count-based voice / monetary video ledger。
`voice_routing_execution.py` 只拥有 immutable envelope；`ProductionStateCommitter` 在既有
voice R+1/R+2 与 paid intent 锁内重验 route、QA、lineage 和 exact previews，仍是唯一 writer。
Envelope 随 voice attempt 持久化并进入 receipt/hash；标准 reader 重开，缺省旧 receipt 不变。
同 task voice/video submit 依据 canonical receipts 合计去重；paid owner 在当前账本核对
voice + video 预算，不引入第二 ledger。已有 routed voice submit 后增加 task ceiling 明确阻断。
generated native audio 继续经原 Registry 派生；`CompositionSpec.voice_sources` 只引用既有
execution binding，`resolve_composition` 在唯一 ResolvedTimeline 上验证 exact fetched video、
selected speech/non-speech tracks、完整音频与对白时间窗，不得 direct mux 或移除 muted。
新 route 的 signal transformation 与 native fixed-speaker control 尚未资格化时明确阻断。

Focused verification：`python -m pytest -p no:cacheprovider tests/test_voice_routing_contracts.py
tests/test_voice_routing_integration.py tests/test_voice_routing_guards.py tests/test_voice_routing_handoff.py
tests/test_voice_routing_execution.py tests/test_voice_routing_p4.py tests/test_voice_routing_binding.py
tests/test_voice_routing_identity.py -q`；既有 Planning/Router/compiler/voice/P4/历史 replay 检查
继续由 Harness 各 category 路由。当前验收状态与限制见 runtime baseline 和
[spec](superpowers/specs/2026-09-12-ai-video-voice-routing-design.md)。

## Development Repair Input Admission

`ProductionStateCommitter.bootstrap_repair_input()` 复用既有 atomic bootstrap，是新开发
bundle 的唯一 writer。`repair_input_admission.py` 只读捕获 exact FAILED remote fetch、
原 Manifest、request/submit/status/binding、quality rejection 与原 QA/experience closure；
Registry 独立重开 immutable receipt，不依赖外部 root。保留路径与 tool marker 必须一致。
该输入固定 `NOT_EVALUATED`，绑定 target Project hash，禁止作为 Production Shot 素材绑定；
不导入 history、不迁移预算、不建立 source-use PASS、不生成媒体或 activation。
旧 Manifest schema、普通 imported assets 和 bootstrap replay/recovery owner 不变。
旧 `development-repair-input/1` 无编辑用途；`/2` 额外封存exact target Shot/role/trim/time map/transform
及原request/fetch绑定的VideoProbeReceipt，只允许muted本地composition preview。资产仍UNBOUND，
`composition`按receipt派生 `ResolvedTimeline.usage_scope=development_preview`，原render activation
owner拒绝该scope；不建立第二renderer、timeline、许可或quality state。
`/6`的`replacement_audio_preview`允许正常速度source window配独立P4 BGM/SFX/ambience及有据的静态Shot旁白；
同源原声对白可作为显式derived DIALOGUE音轨配CaptionTrack，必须精确绑定captured MP4身份和样本窗口、保持0增益且无fade/ducking。
连续审看允许多个已捕获Shot，每Shot仅一条原片视觉和一条同源对白，需要字幕的区间逐Shot绑定各自音轨，无台词区间可不绑定字幕；逐一核验来源与完整样本窗口，画面区间连续覆盖全片，拒绝跨Shot字幕绑定、错源、缺口、重叠或额外音轨。
已绑定required role、无对白/旁白、显式MUTE并说明原因的正常IMPORTED/EXISTING_VIDEO可作为无声B-roll加入；禁止captured/generated素材借此免除同源原声验证，仍使用单一时间线和development_audio_preview，不授予Production资格。
receipt中的V1 map必须为identity，layer不得携带retime map，voice_sources仍禁止；字幕沿既有音轨绑定与样本校验，不能以字幕接入取得Production资格。
`_composition_visual`按exact admission限制音轨，resolver产生`development_audio_preview`，
HyperFrames消费同一时间线混音；所有非Production scope与captured bytes仍由原activation fence拒绝。
此扩展不改变旧`/2,/3`行为，不资格化失败素材，不推进原Shot barrier或Final Acceptance。
`development-qualification-preview/2` 在原正常速度 `replacement_audio_preview` 上显式封存 `captioned_music`：唯一 global MUSIC/BGM 音轨、exact 音讯 SHA 与样本裁切，以及每条字幕的 asset ID、bytes SHA、script/transcript hashes。外部歌曲保留真实 IMPORTED/GENERATED 来源，record 与 audio metadata 的 kind、tool、input fingerprint 必须一致，不冒充原片 DIALOGUE。reader 仅对匹配该已验证 receipt 的歌曲字幕接纳无 voice script 的 MUSIC，其他 BGM/SFX 与旧 speech script 检查保持；所有参与捕获须同一歌曲和字幕 binding。resolver 要求实际选用这些 `/2` 视觉、字幕精确绑定封存音轨，并保持歌曲完整覆盖成片样本窗口；沿原 P4 CaptionTrack 核验字词、trim、style，由唯一 ResolvedTimeline 产生 `development_audio_preview`，不建立新时钟或绕过 activation fence。此契约仅证明明确选定的歌曲和字幕身份，不证明听写、对嘴、真人观感或 Production 验收。
`video_cleanup_contracts.py` / `video_cleanup_pixels.py` 独占显式逐帧clean-plate recipe、仿射采样、羽化与foreground保护；
`video_cleanup_media.py`只用注入的本地工具准备同帧数/PTS的lossless RGB派生源，重解码验证像素并比较原声PCM/时间。
它不拥有剪辑顺序、trim/speed或最终renderer；无自动tracking/生成填补。
`video_cleanup_admission.py`经同一`bootstrap_repair_input(cleanup_plan=..., cleanup_tools=...)`准备`/4`：
保留原`/2,/3`捕获资产和Provider probe，另封存派生bytes、local measurement、recipe和tool/protection/audio proof。
Registry/validation重开原资产关联；派生保持UNBOUND/NOT_EVALUATED，原Production绑定与render fence覆盖它。
`video_cleanup_viewing.py`仅接受H.264 `gbrp`/`rgb24`母版输入，生成独立H.264 `yuv420p` BT.709 limited-range有损观看代理，
以`video-cleanup-viewing-proxy/1`封存两份媒体测量、逐帧PTS、原音频PCM及stream签名、工具hash和实测色彩标签；
代理不继承母版的逐像素证明。`video_cleanup_viewing_admission.py`只追加`development-repair-input/5`，
严格保留原捕获与`/4`母版并验证代理到母版的bytes/receipt lineage；既有`video-clean-plate/1`、`video-cleanup/1`和`/4`不改写。
`CanvasProductionService.bootstrap_video_cleanup`默认`viewing_proxy=True`；低层`bootstrap_repair_input(cleanup_viewing_proxy=False)`默认不生成代理。
`CanvasProductionService`及同名CLI action只编排canonical committer入口；所有资产和receipt仍由唯一committer写入。
`provider_console.py`显式投影`source_kind=viewing_proxy`及`source_master_sha256`，`provider-console/src/library-contract.js`
将观看代理作为默认可见角色并把`cleanup_master`留给高级筛选。目录发现保留扫描上限；受限relative workspace加exact SHA深链
可经既有strict detail读取被目录遗漏的目标，但不扩大文件权限或宣称索引完整。
正常浏览器播放及人工色彩/画面检查仍是独立验收；播放成功、颜色标签、`/4`像素证明或`/5`回执均不自动产生质量通过。
纯职责预览展示开发侧素材准备，不将MASK_COMPOSITE/TRACKING自动升级为已资格化Production operation。
Focused verification：`tests/test_repair_input_admission.py`、`tests/test_video_cleanup_*.py`；reader/state/feedback检查组合
由Harness policy独占。旧版本不变，派生源不改写原失败或带来新的生成许可。

## S01 Read-only Recovery Observation

`scripts/s01_strategy_regression.py` 是私有诊断 caller；Strategy/Feedback、strict loader
和既有 committer read seams 保留原 owner。它不得生成 source-use PASS、写 Production
state、提交 Provider 或把历史授权快照宣称为当前许可。候选与原 disposition 原样输出；
无 authoring 是 integration gap，不是已证明的 executor gap，workflow acceptance 恒为
`not_evaluated`。CLI 的 transport、credential 和媒体获取均为拒绝实现。
Focused verification：`tests/test_s01_strategy_regression.py`、
`tests/test_production_planning_service.py`、`tests/test_generation_feedback.py`；
具体检查组合由 Harness policy 的 `s01_strategy_regression` category 独占。

## Final-output-first / No-regression

Review / Repair 的 `final_output_contracts.py` 与 `final_output_review.py` 独占通用成片
要求、已知违规方案拒绝和修复前后比较；不拥有媒体执行或 lifecycle。
`QaPolicy.final_output` 是可选的 immutable `FinalOutputContract`，固定 `goal_id`、
`goal_version`、原文 `user_goal` 与完整 `requirements`（ID、observable、human/evaluator proof）。
配置后必须启用 required SEMANTIC 与 selected authority；与 domain acceptance 同时配置时
两者都必须通过。旧 policy 未声明的成片要求不能由技术层推断为已满足。

`ReviewEvidence.measured_payload.final_output` 绑定 `contract_hash`、exact
`review_request_content_hash`、逐项 finding/verdict/observation；human 要求必须有
HUMAN strength 与 `viewing_speed_milli=1000`。原 request/receipt/evidence chain 继续绑定
exact MP4、timeline、graph、QA 与工具身份。`record_review_receipt()`、strict active reader
与 Final Acceptance 重开并重算该判断；缺项、错 proof、陈旧或错 identity 均不产生 PASS。
这验证证据契约，不证明 evaluator 说真话，也不运行或伪造人类观看。

新 `RepairRequest.baseline_review_receipts` 必须等于全部 current review pointers；
approval 冻结该列表、原片、QA、scope 与证据，execution freshness 重验相同 baseline。
`record_repair_outcome()` 重新读取 baseline 与新 review chain；QA 版本不得替换，全部
required 和 baseline layers（包括 optional 原 PASS）都需新片 current PASS。
PASS→FAIL 或原目标仍 FAIL 拒绝成功关闭；遗漏、PASS→NOT_EVALUATED 或陈旧同样阻断。
失败后的新 review 保留，不能靠更换基线将失败修复记成成功。`RepairOutcomeReceipt.verdict`
可显式记录经重算的 `fail` 终局；缺失/不确定证据不允许成功关闭。后续 repair 保留原目标
全部 review 层，不得用 R2 的产物为 R1 写成功。Final Acceptance 要求同目标旧 repair 均有
终局、最新 repair 为 PASS；显式新目标版本可独立验收，不改写旧失败或补写旧成功。
`ProductionStateCommitter` 仍是唯一持久 writer。

`RepairAction` / `Intervention.known_requirement_violations` 保存 requirement ID、证据 hash
与 reason；任何非空已知违规均在执行选择/批准前拒绝，包括 preview，和操作名称无关。
generation decision policy `/3` 保留 exact latest history、rubric、baseline request 与完整
inventory，拒绝删减 protected PASS、原目标下替换 rubric 或已知违规；prediction supported 必须
完整适用要求均有 PASS。raw-generation 观察不构成 whole-output 或 Final Acceptance。
policy `/1`、`/2` 仍可重开；当前新 begin/submit 必须 `/3`，不借历史兼容获得新执行资格。
空新增字段省略，旧 artifact hash 不变；历史缺少 baseline 的 approval 不获得新 repair 执行资格。
`GenerationCandidate.final_output_goal` 由 `for_project()` 从当前 QA 供给、current execution
重验；历史 candidate 保留原目标，只有显式不同的 `(goal_id, goal_version)` 可作为新目标
分流。仅变更 rubric `profile_version` 不构成目标变化，历史无目标证据不能推断该例外。
未绑定 source 的历史 import 不得凭事后评价伪造原 generation-time 目标。
QA activation 拒绝同目标版本删改或移除完整要求；显式改目标需新 goal 版本。
旧 repair 的失败与历史证据保持独立。新增空字段和默认 PASS outcome 不改变旧序列化。

Focused verification：`python -m pytest -p no:cacheprovider
tests/test_production_final_output.py tests/test_generation_no_regression.py
tests/test_production_repair.py tests/test_generation_execution.py -q`。
Harness `final_output_no_regression_tests` 验证现有入口契约，不收集媒体或裁决真实观感；
machine-readable changed-path routing 仍由 `.agent/harness/policy.yaml` 独占。

## Production Strategy

### Footage Salvage

`QaPolicy.production_salvage_reviews` 保存 immutable Take 观察、完整源身份、半开帧窗口、七维裁决、缺陷及候选修复依据；`production_strategy_salvage_contracts.py` 只拥有该合同，Registry 仍拥有素材身份。
`production_strategy_salvage.py` 仅为原 `ProductionStrategyResolver` 提供 eligibility、逐维风险偏序和解释投影，不能选择第二条执行链、赋予 paid 权限或签媒体 PASS。未审动作/声音、陈旧素材、保护区被删除、仍在使用的结构性失败、未评估替代 Take 均阻断；十类操作标签不扩张现有 executor 能力。
`ProductionPlanningService.prepare(include_salvage_report=True)` 与 Canvas 同名参数输出所有候选及原因；物化沿原 committer，把 review/plan identity 放入已有 component lineage，原 composition 与 generation 准入重验。闭合质量修复必须先有该评估；本地 timeline render 与 Provider generation 独立核算。重复失败只读 canonical GenerationExperience，保留旧计数与 UNKNOWN recovery。
转场/Scene 要求沿原 assembly allocation 和 `FinalOutputContract`，P6 `FinalOutputObservation` 对这些要求必须有 full_playback、1000 速度及 audio_reviewed；before/after 沿原 repair baseline/outcome 重开。报告 `VERIFIED` 只投影 standard loader 已重验的同方案 current FinalAcceptance，不以计划、测量或单镜 PASS 替代成片审看。
研究与局限见 [Footage Salvage Audit](research/2026-10-27-footage-salvage.md)，实现入口见 [Footage Salvage](footage-salvage.md)；checks 归 Harness `footage_salvage_tests` 和原 ProductionStrategy/P6 suites。

`planning/production_strategy.py::ProductionStrategyResolver` 是 Director intent 到生产手段的唯一选择
owner；从 selected Shot 的 `ProductionIntent`、QA allocation、Registry 与 exact source-use evidence
枚举 coverage/source/generation 候选。候选持平、证据不足、范围禁止和 capability gap 均显式返回。
Application caller `production_planning.py::ProductionPlanningService` 使用 standard loader，在 materialize 前
重新解析并比较完整 decision；只将缺失的动态组件交给原 generation owner。
默认policy `production-strategy/2` 在qualified_reuse下对更少生成次数、仅缺用途评估的候选先返回
evidence_required；明确FAIL与NOT_EVALUATED区分。显式 `/1` 保持旧fallback，任一版本均不授权POST。
Canvas仅薄接prepare/materialize/composition；闭合质量修复先回此owner，缺intent明确停止并补authoring。
材料化source-backed族由原materialization builder按validated lineage及当前source-use资格重开P3，
Canvas标准compose/render与cut evidence消费此结果；不伪造原Decision、不拼接第二timeline，动态组件仍归原generation owner。

`production_strategy_contracts.py` 只保存 immutable authoring/handoff；`domain_acceptance.py` 的
`ProductionRequirementAllocation` 与 QA-owned `source_use_evidence.py` 分别拥有组件验收分配和
精确 bytes/window/role/transform/requirement/evaluator 的用途证据。正向证据必须符合当前
acceptance inventory 的 proof 与 source/raw stage；Registry 技术有效不等于用途 PASS。
`domain_acceptance.py::production_allocation_issues/require_production_responsibilities` 独占新发布/当前使用的
分工完整性：声明 raw 的 hard IDs 始终有 component 承担；组件 raw rubric 覆盖其 raw 目标及未交给
assembly 的 hard IDs，并保持已声明 raw 的 observable/proof/tolerance/measurement；required 条目必须为 raw acceptance。
assembly 不豁免 raw，绑定既有 FinalOutputContract；已声明 hard goal 的 observable 与 post proof 共用
`requirement_semantics.py::final_requirement_matches` 校验。raw 原证明保留，额外 final proof 可不同；
不以同 ID 冒充同一结果；source-only
与历史反序列化不强加生成 rubric。
`production_responsibility.py` 仅投影上述合同和原 Planner 选择，供 Canvas preflight、制作准备和
exact input preview 解释职责/自由度/缺口；不得推断放宽、重分 stage、资格化素材、复制策略状态或 timeline。
`production_strategy_reader.py` 按 Manifest 保留的 origin Project snapshot 重开 parent，验证 lineage、
完整 coverage 与历史 allocation policy pointer；合法 QA revision 不妨碍历史项目重开，但执行必须
满足当前 allocation 和用途证据。`production_strategy_composition.py` 校验实际 CompositionSpec 的
window、transform、图层、音轨、字幕与有序 coverage，禁止仅凭旧 lineage 证明新用途。
`production_strategy_materialization.py` 仅构造原 committer 的
`StateCommitRequest` 或原 CompositionSpec。不得写入第二个 strategy lifecycle、timeline 或 quota。
`ProductionUnit.preserved_source_expression` 是显式的生成输入 handoff：只把 unit 声明原样物化到
generation child Shot，不推断继承 parent 整镜；source-backed use 拒绝此字段，未声明时旧 hash 不变。
其 exact materials、原文和 Provider 准入继续由现有 compiler/Registry 核验，不新增输入或授权 owner。
Canvas 修订沿 retained parent 的 exact ref 保留 revision ancestry；物化后 Storyboard 的旧 authoring provenance 不能豁免当前 beats 校验。
Recipe 对照 QA inventory 时按唯一 requirement ID 比较完整字段，保留原 QA payload/hash；排序不免除缺项、改义或重复项拒绝。
MP4 的不同实测画幅只有显式 `FixedTransform.video_fit=cover` 才允许固定居中填满裁切；
默认 `exact` 保持同画幅校验与历史序列化。用途证据绑定该 transform，旧全幅证据不资格化新裁切；
此选择不修改 raw generation 历史或证明其 activation。
`video_retime.py`拥有严格整数 `VideoTimeMap`；source option、用途证据与CompositionLayer共用exact
map。EDIT_EXISTING_VIDEO仅当存在可执行map；CompositionSpec/ResolvedTimeline2.3把它解析为同Shot
顺序source/output spans；非一比一段按每输出帧floor源坐标解析为一帧窗口，HyperFrames消费一比一帧窗口。旧schema/hash不变；mute范围、source边界及耦合
audio/caption/voice拒绝由现有composition/visual_media owner核验，旧raw PASS不资格化新map。
保留同源原声使用显式`video-time-map/2`和CompositionSpec/ResolvedTimeline2.4；
`_composition_native_audio.py`从同一VIDEO身份/map派生内部P4 native spans；generated/captured源
重开exact probe，普通imported源沿Registry实测metadata；新native render在begin前用共享stream checker
核验held bytes的唯一音轨，materializer重读验证，已有attempt保留原replay；输出samples沿全局frame边界，
`_hyperframes_native_audio.py`处理explicit FFmpeg/ffprobe、音频正偏移、分段变速和有界尾部修正；
`audio_retime_contracts.py`固定sample mapping/proof，原mixer/HyperFrames消费且reader核验exact proofs。
CompositionLayer封存source_audio_policy与reason；`composition_source_audio.py`在唯一resolver出口核验已验证原声的同源、trim和覆盖，默认KEEP；MUTE/REPLACE须显式原因，无关配乐不能替代原声。缺字段旧bytes/hash保持，缺少原生stream证据不伪造来源；详见[源音频组合契约](source-audio-composition.md)。
原P4 mixer/WAV校验归`_hyperframes_audio.py`，audio binding类型归`renderer_audio_contracts.py`，
source/timeline track校验归`_render_source_validation.py`；原public imports兼容，不保留双实现。
旧静音capture不授权A/V，failed-source需`development-repair-input/3`且仍禁止activation；
任意额外同镜/全局audio/caption/voice无sample映射仍拒绝，不增加timeline或直接mux路径。
`production_strategy_dependency.py` 通过既有 P5 resolver/transition 将 authoring revision 交回唯一
committer；保留未受影响的 authoring→asset edges、fingerprint 和 lifecycle。受影响的旧 render
domain 退出当前图，新 render graph 仍需由原 dependency builder 消费新的 CompositionSpec 构建。

`ShotVisualResolver.resolve()` 已退役并明确报错；历史 proposal 类型、sealed request 与 recovery
仍可读取。`VideoGenerationResolver` 继续独占**决定生成之后**的 exact generation selection；
组件 generation acceptance 来自 `selected_shot_generation_acceptance()`，禁止直接复制父 rubric，
也禁止以新 component/task 名重置家族历史和预算。Product 不反向 import Planning。
Focused verification：`python -m pytest -q tests/test_production_strategy_contracts.py
tests/test_production_requirement_allocation.py tests/test_production_source_use_evidence.py
tests/test_production_strategy_resolver.py tests/test_production_strategy_materialization.py
tests/test_production_strategy_reader.py tests/test_production_strategy_dependency.py
tests/test_production_planning_service.py tests/test_production_planning_generation.py`；
mandatory changed-path routing 仍由 `.agent/harness/policy.yaml` 独占。

## Generation Decision Loop

`generation_authored_retarget.py` 封存既有 supersession `/5` 的 R2V 目标；`_generation_authored_prospect.py` 与 `_qualification_authoring_revision.py` 分别核验 prospective candidate 和 canonical closure/submit-lock。同模型修订仅允许 known fetched FAIL、原 task/Shot/Provider、原 exact media/output/capability/compiler；旧 image binding 对象须全部保留，新增图必须恰好匹配 sealed `additional_image_reference_ids`。QA仅可修订 sealed `revised_requirement_ids` 列出的既有 raw required rules，复用 `/4` 的字段边界并保持全部IDs/proof/stage/dimension/owner及其他规则；空声明保持原exact QA/参考限制且省略序列化，旧目标hash不变，模型切换分支不消费这些新增声明。完整Goal内容不变，仅Goal version前进，Project恰好+1；保留全部历史、paid quota n→n+1、零resample、remote/budget authorization与新permit，UNKNOWN不进入此分支。不新增writer或执行链，准入不证明表演质量。针对性验证见 `tests/test_generation_authored_retarget.py` 与 `tests/test_generation_authored_prospect.py`。

`generation_coverage_revision.py` 是 authored coverage target 与准入predicate的无writer叶模块；`generation_visual_revision.py` 的supersession `/2` 与原committer复用唯一关闭/严格重开路径，`/1` 历史hash不变。`GenerationIntent` 既有语义camera/framing字段承载已批准切镜文字，不新增runtime镜头枚举或第二timeline；具体切镜仍须exact MP4逐项验证。新target只允许有界摄影/物理调度修订，保护对白、声音、身份、原首帧及未失败QA；budget/quota/permit/QA acceptance原owner保持。

`generation_resolution_revision.py` 仅拥有typed输出分辨率升级目标、纯qualification准入与锁内原`/3` lineage核验；不写state或操作Provider。`generation_visual_revision.py`沿既有唯一committer/reader封存旧known fetched result，旧`/1`、`/2`序列化不变；exact prompt、参考、intent、非分辨率output与原raw QA保持，NE不签PASS。新规格仍经selected profile/compiler、累计paid/count与原permit执行，新MP4重新审片，不赋予activation/qualification。

`generation_authoring_revision.py` 仅封存用户明确授权的同任务、同Shot、同Provider/model创作修订目标与prospective Project pointer；`_qualification_authoring_revision.py` 在既有qualification入口及submit锁内核验单次继承。原supersession `/4` 诚实保留旧multimodal输入没有first-frame endpoint的状态，严格重开旧媒体与评价；新first-frame、intent、output、QA及后续active Project必须匹配sealed target。旧QA requirement不得删除或降级，改写项须逐项声明，未改项保持原文；历史计数、Budget Guard、quota、permit和新媒体验收仍由原owner负责。

用户明确改变既有目标时，authored target 的可选 `goal_requirement_revisions` 逐项封存旧/新 requirement 与 exact closure 授权引用，仅允许改 observable，旧 IDs、proof 和未声明项保持；空字段不写入历史payload，旧 `/4` hash保持可重开。纯前瞻检查不冻结已被用户修订的 `user_goal` 原文，submit锁仍核对 exact target/Goal/Project。一次续作按已消费n→n+1封存，全部retained同task调用须与durable paid集合精确相等，不能将证据条数或新task名称当作重置消费的依据；其他visual/coverage/resolution目标冻结规则不变。

Authored 续作可以保留正确首帧而修订表演文字；由旧 multimodal 转为唯一 first-frame 时允许移除旧 media bindings，目标仍禁止新增 media。仅当 sealed 输出时长与未变 authored pacing 确实矛盾、尚无任何 successor video request、当前 Project/QA/原授权均精确匹配时，`ProductionStateCommitter.correct_unsubmitted_authored_timing` 可把输出及 profile 校正到原意图时长；`previous_supersession` 保留旧 immutable target，最多一次校正，严格 reader 重验两者。不得改变意图、QA、Goal、首帧、Project、Provider/model 或历史消费；不创建 paid side effect，不替代新 preview、quota、budget 和 permit。

未提交的 `/5` target 若仅遗漏既有动作图的人物归属，`ProductionStateCommitter.correct_unsubmitted_retarget_references` 可在正常 authoring 后追加一次引用归属恢复。`unsubmitted_retarget_references` 校验原角色、造型、Shot及所有其他Project字段不变，只补回旧exact source中同角色拥有且新target仍选用的图片；原身份母图不得移除。`previous_supersession` 保留原target和一跳Project修订，strict reader与submit锁均重开该关系；禁止任何successor video request之后修订、改intent/QA/Goal/输入bytes/model/output或历史消费，重复链拒绝、exact replay零写入。preflight仅识别候选，第二个Project修订不能独立授权submit；新preview、累计预算/quota、一用permit和逐镜媒体Gate不变。

`generation_visual_revision.py` 独占已 fetched 版本的 typed supersession receipt 与 exact lineage 校验；唯一 writer 仍为 `ProductionStateCommitter.supersede_video_generation`。`_lifecycle_schema` 绑定 terminal reason / pointer，原 feedback reader 重开历史 QA / request / selected candidate / projection / media，封存后的观察只允许 exact replay。`_qualification_visual_revision.py` 仅验证同任务的新视觉版本及 submit-lock predecessor，不拥有选择、预算、quota、permit、activation 或质量结论；正常 authoring revision、Router、原 Paid owner 与逐镜 Gate 保持独占。

`VideoGenerationResolver.resolve_requirement()` 是新 generation 任务 selection/fit 的唯一 public owner，
消费 `generation_decision.DecisionInputs` 的候选、当前 projection、rubric、执行范围和显式
advisory evidence；不接收外部 `selected_capability_id`。`inspect_capability()` 只提供无
bound request 的兼容性观察；`_bind_requirement()` 是 Router 内部 exact binder。
`generation_diagnosis.py` 比较 exact attempts、proof layers 与 intervention；
`generation_recipe.py` 定义 immutable recipe/seed/阶段与 compiler expression coverage。
`planning/generation_difficulty.py` 暴露组合事实和 `generation_experience.py` 的版本化特征；
后者仅拥有 Provider/model/mode、可比 rubric 和特征 cohort 的观测估计，不把 confidence 当成功率。
`generation_feedback.py` 是共同 input/intervention producer；从重新打开的 authoring/context、
registered variants 和 durable experience 构造 `DecisionInputs`，Router 仍独占选择。
`prepare(..., interventions=())` 与 `start` 可加入 author 封存的 typed `Intervention`；
默认仍自动推导，不重建或替换当前 history。显式输入同样经过原 Router 的证据、
protected requirements、known violations、semantic experiment 去重和实际编译 delta 校验，
本身不授权 submit、接受质量或改写 QA。未声明变化、陈旧引用或重复实验仍阻断。
Vidu 纯 operator upper bound 时间续期由 `vidu_profile.py::ViduProfileReaffirmation` 验证
旧/新完整 profile 非时间字段相同和新窗口最多六小时；实际 preview/submit 仍校验
当前时钟，内部上限确认不产生市场报价或调用授权。共同 feedback 只在 proof 与
exact baseline、当前 Vidu candidate 同时匹配时声明 `provider_profile` + `seed` 的真实
resample delta；`generation_decision.py` 独占其准入，并跨 profile pointer 保留同 Shot、
同 Provider/model/mode 已提交 resample 计数。Compiler 仍检查完整 native request delta；
`ProductionPlanningService.prepare_generation()` 透传 typed proof；baseline 已到当前 pointer
后同一 feedback orchestrator 不再注入已消费 proof。proof 不是费用事实、submit quota、
permit 或质量结论，旧无 proof 输入的 bytes/hash 不变。
`generation_evaluation.py` 保存 Review 边界的 raw-generation evaluator document 并投影 Finding；
committer 必须重验 document hash、request/artifact/rubric/current QA identity、selected evaluator，
不能只保存 caller 手填的 Finding/source hash。该契约不替代真实 analyzer/human 调用或 Gate。
`requirement_semantics.py` 是原 QA inventory 的无 I/O 类型与校验叶模块；selected QA 的
`requirement-semantics/1` marker 决定版本，不新增 inventory 或选择 owner。
新 QA publication 与新 generation readiness 额外调用该叶模块的 semantic admission：
Director choice 升为 hard 必须由 QA author 给出可解释的独立 narrative/continuity/quality
necessity；不得以 observable 或原 framing quote 的复述自证。代码仅拒绝空白与规范化后
完全重复，不用 NLP 判定艺术必要性，也不把通过此检查当作语义正确证明。
`activate_qa_policy()` 在 exact replay 返回之后、任何新 artifact write 之前校验全部
QA inventories；`require_generation_evaluation_authorities()` 在共同 planning 与 submit
入口检查选中的 rubric。历史 parsing/hash/verdict/replay 不追加此新 admission。
S02 prospective policy v2 与 FinalOutput goal v2 将 shoulder-only/no-face 留为 preference，
身份、服装、耳机、求证因果、主体、空间连续性与实体质量仍 hard；不改选历史 Manifest。
Focused verification：`tests/test_requirement_semantics.py`、
`tests/test_requirement_semantics_replay.py`、`tests/test_s02_prospective_review.py`。
Director 相邻 multi-shot 的 beat/scale/camera 类别变化只作 warning/guidance；
结构、枚举、source binding、transition 和 duration 校验仍由原 validator 独占。
`generation_evaluation_criteria.py` 从封存 predicate 与 fetched SHA/size 派生 immutable items，
有限 event-time 区间按 canonical 窗口判定，不从 Provider prompt 增加标准。
`generation-evaluation/2` 将 acceptance、advisory 与 unresolved quality 分开；两个 feedback
录入入口、committer 与 strict reopen 共用 exact projection 校验。追加 PASS 不能抹掉原
unresolved refs；真实 hard FAIL 与 refs 并存时仍按失败统计，不降成 incomplete。
`ai_video_mcp/generation_feedback.py::ControlledPresentationVerifier` 拥有受控 technical/analyzer
问答 capture；首次写入另需 one-use presentation proof，原 analysis proof 不能替代它。
未接入可信 human host 时 fail closed；旧 `/1` serialization/hash/verdict 原样保留。
Marked final 项仍引用原 FinalOutputContract；纯 shadow helper 不产生 Production 权限。

QA owner 的 `generation_evaluation_authorities` 显式绑定 evaluator 与 proof kind；旧 policy 的
空字段保持原序列化，新 generation 缺少适用 authority 时必须在 submit 前拒绝。
同一 `QaPolicy` 可通过 `generation_acceptance` 保存独立生成阶段 rubric，而 `domain_acceptance`
继续拥有 whole-output 验收。`selected_generation_acceptance()` 独占选择：显式生成 rubric 优先，
旧 combined policy 仅在已含 sealed inventory 时保留兼容；不得从 whole-ad 要求猜测 raw 投影。
空新增字段不进入旧序列化；新选择会改变 QA content hash，使旧 policy-bound evidence 失效。
`generation_execution.py` 将可重算 decision 绑定实际 native compiled request；普通新 v2 start
必须提供该 binding，旧 request shape、空 lineage 或 run script 不能成为 submit 例外。
`_state_commit_video.py` 在一次锁内 submit admission 严格重开当前 project、核对 Manifest/QA 后，
将同一次派生的 family IDs 传给额度/历史校验；不为同一集合再次完整重开项目。
该复用只在当前 guard 内有效，新动作仍重新核验；无跨调用缓存、caller 自证快照或跳过 history/unknown/permit 的入口。
`generation_runtime_repair.py` 的 one-use grant 只对最新已知 `RUNTIME_FAILURE` 的同 Shot
re-execution 生效；committer 在 replacement submit intent 的同一原子写入中消耗 grant，
unknown outcome、旧 evidence 或耗尽的 per-Shot ceiling 不获得 retry 权限。
`PaidNoEffectRetarget` 只在 canonical paid `KNOWN_NO_EFFECT` 的 exact latest failed receipt 上登记；
`runtime-repair/3` 绑定失败 receipt 与唯一目标 candidate scope，与 local extension 互斥。
显式 `PaidNoEffectRepairExtension` / `runtime-repair/6` 在同 task/Shot/actor 两份 `/3` grant 已消费后，可将默认 ceiling2 有界扩为3；ceiling4另须前述两份和一份 `/6` ceiling3 均已消费。重验最新 canonical no-effect、failed binding 和 Manifest revision，qualification 第四/五次调用分别另须3→4/4→5 quota extension，不改变历史计数或积分预算；已核验历史关闭独立于 grant 消费，未消费状态仍独占新恢复权限。
允许同 Provider model/profile/compiler/raster 适配，但冻结 intent、rubric、duration/fps/audio、seed、
voice route 和 FinalOutput goal；新 submit 仍独立经过 preview/budget/egress/permit，不改历史消费。
显式跨 Provider 的 `runtime-repair/5` / `PaidCrossProviderNoEffectRetarget` 另封存旧 paid no-effect receipt、
两端 provider/candidate scope/requirement identity及原生分辨率适配；仅允许既有输出规则的480p→768P token 与受控几何差异，其他剧情、QA和声音不变。
decision、committer 登记及一次消费、Canvas lineage 都重验同一 scope；不释放历史消费或授权未知结果重试。
候选 owner 对最新 runtime_failure 保留已封存 baseline seed，quality resample 才推进 seed。
`seedance_source_expression.py` 的 preserved-source `/2` 保留重复 chip 和 tray-only ordinary image
参考；重复表达必须绑定一致的 slot/material role/bytes，native input 由同一 compiler owner 去重。
Canvas source owner 逐份核对 implicit materials 与原始 reference tray；旧 `/1` 行为与 bytes 不变。
默认per-Shot runtime-repair ceiling仍2；显式`LocalRuntimeRepairExtension.ceiling`仅允许3、4、5或6，default3；
分别在两个、三个、四个或五个同task/Shot local/unmetered grants已消耗后增加一份，封存source binding、当前Manifest revision与同runtime actor。
`_state_commit_video_runtime_repair.py`拥有完整registration transaction和submit前scope重验；仍为
唯一committer的同一lock/atomic writer。Receipt `/2`携带exact extension，`/1`省略新字段，保留旧bytes/hash/read/replay；
Manifest pointer/layout不变。paid/remote、unknown、scope mismatch、跳过prior grants或第七份grant拒绝；intent写入和grant消耗保持原子。

`generation_runtime_repair_revocation.py` 仅由 `ProductionStateCommitter.revoke_runtime_repair_authorization` 在同一锁内注销原 actor 的未消费、未被 pending successor 保留的授权；immutable revocation receipt 与原 grant 均保留，Manifest pointer 绑定注销事实。旧 pointer 省略新字段保持原 bytes；严格 reader 重验身份和字节，注销后旧 binding 在 submit 前拒绝，同 evidence 不得重签。注销只移除未用恢复权限，不回退 paid intent、消费、quota 或已消费 grant；新的恢复继续走原登记、qualification 和 paid gate。
新ceiling4/5/6沿用`/2`，不支持对应ceiling的旧runtime不具备forward compatibility并fail closed；旧ceiling3/4/5和`/1`序列化不变。
strict local/unmetered 的当前 selected capability 可以设置新的有限 batch bound，
`local_total_limit=None` 表示本地无累计 quota；旧 local ceiling 不永久锁定后续请求。
same-task durable submit/intent counters 不归零，当前 finite limits仍执行，
remote/metered 与 paid quota扩张保持原receipt gate；one-use permit、runtime repair与unknown规则不变。
`ProductionStateCommitter` 通过既有 video mixin 和 `_state_commit_generation_feedback.py`
独占 binding/evaluator projection 持久化与 permit 前重验；`_generation_feedback_reader.py`
重开 exact binding/experience/qualification receipts，video reader 复用它。Qualification 仅由原
source/M0 caller 的独立验证路径进入；历史 recovery 不重新 submit。
permit 从 Manifest 顺序推导同 Shot 的最新有效结果，优先实际提交结果；prepared-only、换 task
名称或选择更早的记录不能抹去 FAIL。完整持久历史必须与 decision inputs 一致，不接受遗漏或注入。
`abandon_video_generation()` 通过原 quality-rejection transaction 显式放弃已 fetch 的
`QUALITY_FAILURE + EVIDENCE_GAP` 结果；actor 必须说明同 bytes 补证已耗尽，所有适用
requirement 必须已有对应 proof 的观察，未知项仍为 `NOT_EVALUATED`。原 `/1` 收据与
`reject_video_generation()` 的完整质量失败条件不变；`/2` 绑定放弃理由和重算的未知项，
不改变 Manifest schema、原评价、付费预留、activation 或 recovery。标准 reader 重验全部 joins。
组件拒绝/放弃按目标 lineage 选择 exact allocation/component rubric，并与绑定 recipe 核对；历史重开使用 receipt 封存的 QA，不以父镜 rubric 或当前新 QA 替代。
Feedback 只将绑定当前 selected QA 的 exact latest `/2` 投影到 `DecisionInputs.abandoned_result`；
切换 QA 后仍保留原 experience、latest evidence、baseline 与 terminal receipt，旧 QA 的
abandonment 不成为新 QA 的执行例外。Router
仅据此继续原质量修复评估，保留完整 diagnosis、保护原 PASS，并要求新片完整重验。
新 execution 重验 canonical terminal pointer 与当前 QA；caller 自报、旧片/旧评价/旧 QA
或未知 Provider outcome 不获得例外。终结不发 permit、不追加额度，也不自动 retry。
旧版无binding、已取回的remote媒体通过显式`import_generation_experience()`导入，
唯一writer仍为`ProductionStateCommitter`；`generation_history_import.py`独占历史收据
及保留的source Manifest/request/submit/status/fetch/MP4和事后评价来源校验，不伪造原始execution binding。
Manifest的可选`imported_generation_experiences`只适用于具备video-generation能力的版本，
字段与校验由`_generation_history_schema.py`的Manifest mixin维护，
空字段不进入历史序列化。导入必须在目标任何video attempt之前，按原fetch时间排序，
同源request不能重复；exact replay不再写入。标准loader重开保留证据，提交校验同时比较
导入历史与新attempt历史，不能用新目录或未持久化评价隐藏旧FAIL。事后QA policy与rubric
显式保留；原付费状态不变，历史所属task的调用不能冒充新task的submit授权。
原始评价必须从显式evidence root按contained path/hash读取并保留evaluator attribution；
原文到typed findings的语义对应由retrospective evaluator负责，不能由hash检查推断。
导入不接受新MCP analysis evidence或无binding来源凭空声明的受控intervention。
`VideoGenerationService` 在 effect 前重验当前真实 adapter compiler/resolve，Ecommerce facade
传递同一 execution binding。Commercial identity 由既有 lifecycle→compiler 保真传递。
Production 不 import Q0/Dev records/RAG/Skills；Planning依赖仅限上述sequence proof只读校验例外，
不增加 quota ledger、Gate 或 activation owner。
重复失败可触发有界 resample、Provider 建议或 authoring feasibility；不宣称学习策略的质量收益。

`planning/generation_feedback_context.py` 只校验当前 plan/context，不 import execution service。
`scripts/generation_feedback_driver.py` 拥有私有 Seedance 配置与执行入口；两个当前 run 的
prepare/live wrappers 委托该入口，历史 bootstrap 不授予新 submit 权限。
`ai_video_mcp/generation_feedback.py` 拥有 exact fetched bytes → MCP → selected evaluator 的桥接；
`analysis_client.py` 复用独立 MCP Python，无 production runtime 新依赖。MCP raw response 不能
代替 required verdict，evaluator 必须显式关联相同分析证据。首次写入需要桥接签发的进程内
一次性 proof，不能导入自称调用过 MCP 的 JSON；持久证据由 committer/reader 原子保存与重验。
这些约束不构成远程 tool attestation，也不自动激活或签发 P6/Final Acceptance。

Focused verification：`python -m pytest -p no:cacheprovider tests/test_generation_feedback.py
tests/test_generation_evaluation.py tests/test_requirement_semantics.py
tests/test_generation_evaluation_binding.py tests/test_requirement_semantics_replay.py
tests/test_generation_execution.py tests/test_generation_execution_guards.py
tests/test_generation_runtime_repair.py
tests/test_generation_provider_wiring.py tests/test_generation_local_wiring.py
tests/test_generation_historical_replay.py tests/test_production_generation_decision.py
tests/test_generation_history_import.py tests/test_generation_history_import_receipt.py
tests/test_generation_quality_rejection.py
tests/test_generation_feedback_driver.py tests/test_generation_feedback_review.py -q`。
实际 changed paths 还必须执行 Harness 的 production state/provider、requirement、Ecommerce 与 control-plane checks。

新 recipe 不接受 generic neutral-field prompt 作为完整表达；adapter 必须提供 native prompt，
recipe 必须与 selected `DomainAcceptancePolicy` 的 sealed `generation_requirements` inventory
和 required IDs 完全一致；stage、proof、observable、tolerance 与 canonical paths 由该 owner
投影。compiler 检查 raw prompt expression 的 canonical value/native text 和未表达 authored
text；非文本控制必须由 native grammar owner 提供 `expressed_control_paths`。output/audio
native controls 使用既有 request 检查，不要求重复进入 prose。不支持时 typed unsupported。
Verified sequence opening `TYPED_HASH` 仅由 `_sequence_source.py` 重开 current canonical source、
policy/columns、target/intent、final Planner preimage与bound seals后签发 ephemeral
`_causal_prompt_context.py` evidence；`_remote_video_native_prompt.py` 是唯一 prose owner，
只表达 `target_open`，逐次重算两列 hash，不把 seal当文本。新hash coverage不能仅由caller
自报，recipe digest只从已验证的临时lexical projection移除；原recipe/QA seal不变。
previous source-close不证明current close；后者hash缺独立事实、arbitrary hash和TYPED_REF
均继续 unsupported。adapter仅传输入，FULL capability/route/QA gates不变。
此 conservative lexical coverage 不是语义理解或模型遵循证明。历史无 recipe 的 bound/request
序列化保持原 hash。显式 fixed/paired/randomized seed 与 lifecycle identity 分离；repair 的
comparison 由 Router 从 validated exact baseline request 导出，compiler 再检查实际 delta；
如 intervention 声明 target variable hashes，必须与实际编译值一致，不能作为未经核验的重试新身份。
两端未经控制的随机性必须披露。最终字幕不作为 raw finding，
seed-capable Provider 的当前 `DecisionInputs.candidates` 必须显式控制 seed；
`historical_recipes` 可如实保留当时未指定的 seed，但不能声称 Provider 不支持的受控 seed。
human FAIL 不被 technical PASS 覆盖；所有新 bytes 重新验证。Scope、reference、compiler、
rubric、facts 或 policy 的改变产生新审计 identity；只有实际 recipe/request 变化进入生成语义。

P7 image 被后续视频保留时，`_image_video_lineage.py` 只验证 reader 的后继关系：succeeded video
attempt、exact input image bytes、video 输出所在 role、immutable candidate Shot 与完整 video
evidence 必须一致；P7 原 receipt 仍需完整重开，不增加 activation 或 lineage writer。
已提交的 authoring revision 保留同一生成图时，reader 逐边重开 succeeded
`commit_project_registry` 的 base/candidate 文件哈希、Shot 与完整 AssetRecord，保留同 Shot/role/asset
placement 并追溯到原 P7 或已核验 video successor。单个新 Shot receipt 不构成来源证明；
缺边、错 bytes、错身份及未经证明的 Registry 历史前缀改变仍拒绝。
原P7 base→candidate严格append-one不变。active前缀改变仅可由同一只读owner
`has_exact_registry_authoring_successor`从exact active Project/Registry沿连续、递减chronology的
SUCCEEDED `commit_project_registry`边证明；先检查exact candidate匹配边唯一，不能先过滤非法时间分支；
每边base revision不得早于原P7 activation，且完整commit的+2 revision不越过后继下界。
每边重开pointer file hash/identity，全部旧
AssetRecord逐字段保留，新增限被candidate Character/Scene/Shot引用的IMPORTED/DERIVED IMAGE，
直到仍有原P7精确前缀的base。普通集合membership、非authoring变更、未引用新增、删改旧record
不构成此证明。原receipt、placement、activation与全部bytes检查仍独立执行；无writer/回滚。

Harness owner：`production_shot_router`（新纯模块与测试）、`video_planning`（Planner）及已有
compiler/provider categories。Focused verification：
`python -m pytest -p no:cacheprovider tests/test_production_generation_decision.py tests/test_production_shot_router.py tests/test_production_provider_neutral_adapters.py -q`。

## Vidu Cloud Adapter

`_video_requirement_routing.py::requirement_output_matches` 允许 `content_driven`
映射既有 `nominal_seconds` output；声明的秒数、fps、geometry、MIME 和 audio
仍须匹配。`fixed` 和 `voice_driven` 不因此接受 nominal timing；实测时长仍由
`VideoFlexibleOutputRequirement.matches_timing_measurement` 独占，最多允许一个终点帧。
Focused regression：`tests/test_production_provider_neutral_adapters.py`。

验证所依赖的既有文件也必须有明确路由：`image_import_video_frame.py` 归属 image import，
由 `production_image_tests` 验证原始视频帧 provenance；
`paid_provider_no_effect_reconciliation.py` 归属既有 paid video recovery，
由 `paid_reconciliation_tests` 与 `production_video_provider_tests` 验证。
本映射不扩展 reconciliation 至广告请求，不改变现有 writer 或 recovery 授权。

Whole-ad source creation：`ad-one-click` 是显式独立 operation，`vidu.py` 将协议工作
委托给 `vidu_ad_wire.py` / `vidu_ad_provider.py`。`vidu_ad_contracts.py` 独占 sealed
request 和待验收素材 metadata；`_provider_manifest_fields.py` 负责显式 Provider 字段
的 schema admission。`_StateCommitAdMixin` 属于唯一 writer `ProductionStateCommitter`。
既有 paid mixin 独占 reservation、Gate、one-use permit 和 unknown 封存；当前广告请求
尚无解除 unknown 的 reconciliation 入口。`vidu_ad_reader.py` 经既有 paid reader 验证
registered inputs、profile、request、paid joins 和下载 bytes。素材不会激活 Registry、
Project、timeline 或 QA state，也不会注册成普通 Shot capability。Focused check：
Harness 的 `vidu_ad_tests`；使用与兼容边界见 [Vidu ad source](vidu-ad-provider.md)。

`src/ai_video/production/vidu.py` 独占 Vidu payload/status/download mapping，
submit 在 one-use permit 的 durable 校验及 consume 完成后、POST 前重新核验实际时钟，
授权或 profile 到期则零 POST，并由既有 service 封存 `KNOWN_NO_EFFECT`、保留 consumed permit。
`_state_commit_paid_provider.py` 在耗时 execution-binding guard 后、首次 durable write 前
重新核验授权，拒绝到期后写入 paid intent 或 reservation；历史 evidence 不追改。
`paid_provider_submit_quota.py::_extend_paid_provider_submit_quota` 在全部 binding/history 和
next Manifest 准备后、首次 durable write 前重新核验 extension 有效期；合法已应用 entry
的只读 replay 与 inherited ceiling 不重放发行时授权、不追溯取消历史额度。
`_vidu_prompt.py` 独占 Vidu version `2` 的自然语言 prompt 与 version `4` named grammar，
完整 requirement `/4` 的 version `3` 消费既有 remote native prose；新编译不接受 version `1`，
历史请求恢复保留原始 bytes。无法表达的语义与 native hard control 必须拒绝，不能静默丢弃。
`video_subjects.py` 独占 immutable named binding、partition 与兼容序列化，
`_vidu_subjects.py` 只从 canonical Character / Scene / Shot 与 Router owner-bound references
推导映射。`video_compiler.py` 仍独占 request construction；compiler / execution binding 重算
exact subject 与 prompt。`shot_router.py` 检查 named capability 与 compiler v4 配对。
空字段保留历史 hash；Q3 voice ID 不声明 supported，不创建 clone 或放宽 voice qualification。
`video_request_models.py` 保存 request fingerprint 投影，`video.py` 保持 public constructor 与 validator，
请求 hash 的新主体字段接入不能继续增长 oversized module。
`vidu_profile.py` 独占 dated profile、能力与 per-call monetary ceiling；旧下载策略字段只作兼容 metadata。
`src/ai_video/download.py` 独占 credential-free HTTP(S) 下载（`vidu_download.py` 保留兼容导出）与正常 CDN redirect（HTTPS 保留原域名 TLS）；`vidu_source.py`
只验证延长输入的 canonical submit/fetch/probe receipts，不拥有 lifecycle。显式 registry 注入，
沿既有 `VideoGenerationService` / `ProductionStateCommitter` lifecycle；不得自动选路、
fallback、重试 POST 或 activation。Profile hash、task/model、creation ID、exact egress、
one-use permit 均 fail closed。结果 URL 来自 exact task 认证查询，不再设置域名/IP/端口、MIME 或大小准入；
每跳 GET 不携带 API credential/cookie，完整传输后核验字节/容器/hash。旧 profile hash 保持，
`RemoteMediaMaterializationReceipt` 如实绑定起始 locator 的 HTTP(S) origin/协议与实际 bytes。
Focused verification：`python -m pytest -p no:cacheprovider tests/test_production_vidu.py tests/test_production_vidu_download.py tests/test_production_vidu_prompt.py tests/test_production_vidu_subjects.py -q`；
Harness 路由为 `production_video_provider`，包含 `production_vidu_tests` 与既有
Provider / neutral requirement / Architecture checks。配置边界见 [Vidu Provider](vidu-provider.md)。

Source-preserving Canvas只给秒数而没有明确timing mode时，`canvas_planning.py`
默认使用既有 `content_driven` need，可选Provider的 `nominal_seconds` 有界标称输出；
普通复刻不要求生成原片精确帧终止。显式 `fixed` / `frame_count` 和legacy路径保持原语义，
最终使用帧数与source trim仍归 `ResolvedTimeline`。
`production._composition_source_duration` 是 composition owner 的辅助解析器：已有
`content_driven` Shot 从唯一采用主视频的真实帧区间解析时长，保留显式 min/max；
`seconds` 仅作为标称生成提示，`fixed` 与其他视觉策略的契约不放宽。
`seedance_capabilities.py` 为 Fast 2.0 同时声明 `exact_seconds` 和 `nominal_seconds`；
native payload 均保持整数秒 `duration`，nominal 仅调整有界落盘验收。
既有 exact-only immutable profile 保持可重开，新选择使用新的 profile hash，禁止改写旧调用。

`video_timing_recovery.py` 独占显式 `VideoNominalEndpointRecovery` 的有界 timing exception：
普通无conditioned/commercial/approved-endpoint绑定的 flexible `exact_seconds` 请求，只能经
`ProductionStateCommitter.recover_nominal_video_endpoint` 准备 inactive candidate。
既有 `VideoProbeReceipt` 嵌入不可变恢复记录，绑定original output、unchanged request/fetch、
真实完整measurement、actor/reason和original exact mismatch；仅使用既有 `nominal_seconds`
一至两帧末帧容差，默认exact、其他media契约、paid/permit及QA不变。
Registry/provenance/candidate artifacts、strict reader、recovery与activation/replay重开同一probe链，
不增第二accepted-state owner，不改原片或历史请求，不自动activation或生成。
验证见 `tests/test_video_nominal_endpoint_recovery.py`，路由 `production_video_provider`。

`metaso_h3.py` 显式提供 METASO `MiniMax-H3` Ref2VA，复用既有 request/receipt、paid guard、Service/committer 和无凭据 HTTP(S) download；唯一默认 credential source 为环境 `METASO_API_KEY`。Exact reference bytes、profile/context flag、egress 与 one-use permit 绑定；禁止自动选路、POST retry、activation 或持久化 key/signed URL。公开 contract 与 focused tests 见 [METASO H3 Provider](metaso-h3-provider.md)，changed paths 路由 `production_video_provider`。

`minimax_h3_max.py` 显式提供官方 `MiniMax-H3-Max` 多参考路径：默认国际站 `api.minimax.io`，sealed `api_region="cn"` 选择国内站 `api.minimax.cn` 及独立 credential reference，禁止自动跨站 fallback，旧 profile hash 保持。复用上述 reference/paid/committer/download owner；独立封存 model、origin、5–15秒、480P/768P、prompt expansion 和 operator bound，不发送 METASO context flag、不复用其凭据或 permit。原文编译必须使用 allowlisted `minimax-h3-max-preserved-source-v1`，不将不同模型的旧输出当 accepted source。供应凭据仅显式注入；入口、限制和测试见 [Official MiniMax H3 Max Provider](minimax-h3-max-provider.md)。

本文件是修改代码前使用的契约路由索引。它回答四个问题：谁拥有该行为、哪些不变量必须保持、哪些替代路径禁止出现，以及最小相关验证是什么。

本文件不是 runtime 状态总账、phase tracker、implementation authorization 或历史验收记录。当前实现真相、阶段方向与 Agent 权限分别由下表中的 canonical source 管理；代码、测试和已验证运行时行为始终优先于文档摘要。

## Document Roles

| Concern | Canonical Source |
| --- | --- |
| Agent authority、工作边界、decision gates、Git 与 completion rules | `AGENTS.md` |
| Changed-path category、mandatory checks 与 local run receipt | `.agent/harness/policy.yaml`、`scripts/agent_harness.py`、`.agent/harness/runs/` |
| Canonical spec metadata、finite status vocabulary 与 static contract anchors | `.agent/harness/docs-contracts.yaml`、`scripts/docs_contract_gate.py` |
| 当前已实现行为、local/origin/release truth、已验证与未验证边界 | `docs/v0.2-runtime-baseline.md` |
| Phase dependency、status、future gates 与 slice direction | `docs/v0.2-agentic-production-roadmap.md` |
| 单个 slice 的 accepted scope、tradeoff 与 implementation detail | active spec / plan |
| Executable behavior | source code、tests 与本轮实际 runtime evidence |

使用方法：根据 task-owned diff 定位受影响的 surface、实际行为与失败风险，确认唯一 owner，保持 `Invariants`，不得引入 `Forbidden Alternate Path`。局部改动按 `AGENTS.md` 选择最小充分验证；需要完整 Harness 时用 `make harness-inspect` 查看保守路径选测，再运行 exact snapshot 验证并保留 passing receipt。下表的 `Focused Verification` 是验证入口；`.agent/harness/policy.yaml` 独占正式 Harness 的 executable routing，不能把路径类别自动等同于本次全部行为影响。

## Cross-Cutting Contracts

### Initial Text-Described Cast With Scene References

`planning._asset_readiness.is_new_text_cast_request()` 限定 `/3`、无前镜、`AUTO`、显式
`SCENE`（可带 video/audio reference）、完整文字 Character 且无已登记或已提供人像，
并要求 `IdentityContinuity()` 未声明任何旧身份继承。`VideoPlanner` 在此路径保留人物
与场景/media 绑定，不追加不存在的 identity reference；reference 可用性仍逐项验证。
已有 canonical portrait、exact/bounded identity、前镜或未声明 reference roles 仍走原检查，
不允许清空 Shot 人物、伪造人像或降为裸 T2V。该路径不保证片内人物一致或平台审核通过。
Focused verification：`tests/test_planning_video_planner.py`、`tests/test_shot_readiness_gate.py`、
`tests/test_production_shot_router.py`。

### Explicit First Text Casting Without References

既有 explicit `TEXT_TO_VIDEO` Planner 输出经 verified requirement 交给 Router；
`_video_requirement_routing.is_first_text_cast_requirement()` 仅放行独立 `/1` requirement、
完整无旧参考 Character、无 Scene/Shot/Registry 输入锚点与身份继承义务的首次文字选角。
只由 requirement binding 派生 private routing proof，裸 capability inspection 不能自报豁免。
既有 portrait、keyframe、continuity 与 exact identity 仍阻断 T2V；人物 QA、预算、permit 和真实
逐镜验收保持原 owner。Focused verification：`tests/test_production_shot_router.py` 的 first-text-cast cases。

### Initial Shot First-Frame Input

`validation.validate_shot_strategy()` 允许 pending generated-video 输出位附带一个已绑定
`first_frame` IMAGE 输入；其余 pending/非图片/多图片输入继续拒绝。
`planning._asset_readiness` 校验 exact Shot ID/content hash 与该输入绑定，
`VideoPlanner._dynamic_decision()` 只对 `/3`、无前镜、`AUTO + FIRST_FRAME` 选择 I2V。
缺失或陈旧首帧阻塞，不转 T2V，不冒充 previous terminal；人物 T2V guard、商业审批、
连续镜头和 activation owner 不变。Focused verification：
`python -m pytest -q tests/test_production_validation.py tests/test_planning_video_planner.py tests/test_shot_readiness_gate.py tests/test_production_shot_router.py`。

| Contract | Invariant |
| --- | --- |
| Product Isolation | Legacy `0.1.x` CLI/Manifest/flat run layout 与 v2 Production Python APIs 保持隔离；除非独立获批，不得借 v2 change 修改 Legacy public surface。 |
| Mutation Ownership | `ProductionStateCommitter` façade及其 private implementation modules 是 v2 project、registry、render、graph、review、repair、image evidence、paid-provider state、generated-video lifecycle、Manifest activation 与 explicit recovery 的唯一 writer owner。 |
| Timeline and Dependency Ownership | `ResolvedTimeline` 独占 order/frame/sample/timing；P5 resolver 独占 desired fingerprint、precise invalidation 与 rebuild frontier。其它模块只能消费，不得复制推导。 |
| Replay and Recovery | Exact replay 不重复 provider、renderer、analyzer 或 Manifest write；unknown outcome fail closed；recovery 必须显式且不得 blind retry、remint permit、猜测 mixed state 或删除 complete orphan evidence。 |
| Local-First and Provider Safety | Legacy 默认只连接 local ComfyUI；v2 local adapter 必须 loopback-only。严格loopback、完全local/unmetered且无cloud egress的ComfyUI lifecycle、generation、retry、variant与benchmark按`AGENTS.md`无需user authorization；该豁免不放宽exact identity、canonical seam、permit、provenance、unknown-outcome、recovery或media gates。任何remote/paid Provider、secret或cloud egress继续受decision gates约束，且不得成为fallback。 |
| Evidence Truth | Immutable evidence 必须 content-addressed 并绑定 exact selected inputs。Plan、console text、Agent memory 或 heuristic 不得升级成 runtime、semantic acceptance 或 quality acceptance。 |
| Error Model | 跨模块失败使用 `AiVideoError` 与 `ErrorCode`；retryability 由 typed metadata 决定，常规 CLI 输出不得泄露 raw traceback。 |
| Development Governance Isolation | Codex、`AGENTS.md`、`.agent/`、`.agents/`、`.codex/`、`.workflow/`、Development Verification Harness、Documentation Contract Gate、Architecture Gate 与 developer-only Agent Memory 只拥有开发治理。`src/ai_video/**` Product Runtime 不得 import、执行或依赖这些 artifacts，也不得把 `.workflow/` session 当作 production session。Harness CLI 的 engineering-completion 检查范围不提供媒体 submit/acceptance 权限；取材、剪辑与交付的执行顺序归现有 Canvas workflow，工程 receipt 不成为每次生成的运行时前置条件。 |
| Agent Session Fact Domain | 当前没有通用 Product Agent Loop、Tool Registry 或 event-sourced Product Session。未来若引入 Product Agent Session，其 append-only events 只能拥有 model-visible conversation、decision context 与 non-authoritative telemetry；Project、Registry、Manifest、Provider effect、activation、review、repair 与 delivery truth 继续由既有 domain owners 独占。 |

## Provider Console Browsing Surface

导演审片通过独立的本机目录读取已经导出的成片。目录来自桌面选择器或启动时的
`AI_VIDEO_DIRECTOR_REVIEW_DIR`，浏览器只使用不透明目录标识与成片 SHA-256。
`provider-console/scripts/director-review-api.mjs` 核对成片字节和剪辑凭据声明的底版。
`src/ai_video/director_review_timeline.py` 从同目录的渲染凭据和 `ResolvedTimeline`
投影已封存的节目帧、源帧和采样。导出目录的旧剪辑报告只支持其声明的底版与修改区间。
播放沿用 `runs-api.mjs` 的本地媒体校验与 Range 传输。导演原话与每次裁决在浏览器按观看版
SHA 分条保存，供人工复看和导出。正式修订、激活与验收仍经各自的 Production owner。
对应检查见 `test_director_review_timeline.py`、`director-review-api.test.mjs` 和 `director-review-ui.test.mjs`。

逐镜问题沿同一入口读取 `.shot-review.json` 和所引用的目录内原始凭据。
`director-shot-review-contract.mjs` 校验范围与来源，`director-review-api.mjs` 重验原报告摘要和
原片字节。原片使用片内毫秒，封存的成片继续使用节目帧。声画观察、转写和同镜采用记录按来源显示。
缺失原片的历史记录可查阅，媒体地址和新增原片裁决要求当前字节可核对。结构化审片经已有
`SalvageReview` 或封存的 `QaPolicy` 导出供浏览。导出材料供剪辑交接，Production 审查与状态写入归原 owner。
使用方式和证据格式见 [Director Shot Review](director-shot-review.md)。

`provider_console_preparation.py` 只读观察既有 runs 扫描范围内 `references/` 的 PNG/JPEG/WebP，
最多 6 组、每组 16 张、单文件 16 MiB／总读取 64 MiB；按文件时间排序，目录名仅作定位。
它不读取任意 JSON/Prompt/凭据，不创建 Project/Manifest，不推断 Shot 绑定或生成状态。
`runs-api.mjs` 沿用 exact SHA/bytes、no-follow、containment 和 opaque token 注册与传输，
`generation-activity.jsx` 明确显示“本地参考准备／未关联生成请求”，与 canonical attempt 分开；
缺失、变更、链接、超限素材不提供可用预览，扫描截断可见。测试归既有 Provider Console checks。

| Surface | Primary Owner | Invariants | Forbidden Alternate Path | Focused Verification |
| --- | --- | --- | --- | --- |
| Module Evidence Map | `provider-console/src/project-modules.html` 说明视图；`scripts/provider_console_evidence.py` / `scripts/provider_console_cases.py` 的只读开发证据投影；`module-evidence-catalog.json` 的有限来源配置；既有 `runs-api.mjs` 经 `module-evidence.mjs` 提供 loopback GET | 工程结果按 receipt seal、artifact bytes、exact commit 与模块 anchor 比较；历史测试不宣称当前完整依赖验证。媒体与 human proof 必须绑定 exact MP4，工程模块显示不适用；首屏结果限于所审案例，数据缺失、错绑、变化或离线显示不可用。仅观察既有开发证据，未建立自主交付比例。 | 写死成熟度 verdict、build-time evidence fallback、把源码存在/测试/播放/用户预览接受提升为 Production qualification、读取凭据或任意客户端路径、Provider/Manifest writes、全历史 Project 递归校验作为页面前置。 | `tests/test_provider_console_evidence.py`、`tests/test_provider_console_cases.py`、`provider-console/tests/runs-api.test.mjs`；desktop/mobile/failure Browser QA 与 exact snapshot Harness。 |
| Unified Video Library | `provider_console.py` 的 strict detail、`provider_console_render.py` 的已验证 active render 投影与 `provider_console_media_index.py` 的 evidence association；`runs-api.mjs` / `external-media.mjs` 的本机 transport；`library-contract.js` / `library-data.js` / `library-browser.jsx` 的临时浏览状态 | 内容按 SHA-256 + bytes 去重并保留来源和角色；成片只消费 strict reader 的 active render，恢复旁证不得提供 render token；版本只来自 verified workspace/project/Shot identity；所有来源使用同一筛选；手动 pin 不随刷新变化；播放与双视频比较只读，实测值来自 exact 视频解码；请求、预览 decoder 与分页有界。新增 library contract/browser/media Node tests 与现有 bridge checks 共用 `provider_console_node_tests`。 | 裸扫 fetch、第二 catalog/state owner、相似标题推导版本、任取歧义 Prompt/verdict、把播放或旁证提升为 P6/Final Acceptance、刷新期间提前删除有效媒体 cache、远端 fallback、Provider/Manifest mutation。 | `python -m pytest -p no:cacheprovider tests/test_provider_console.py tests/test_provider_console_media_index.py -q`；`node --test provider-console/tests/library-contract.test.mjs provider-console/tests/library-browser.test.mjs provider-console/tests/library-media.test.mjs provider-console/tests/runs-api.test.mjs provider-console/tests/external-media.test.mjs`；offline Vite compile 与 exact snapshot Harness；真实本机 A1–A10/browser QA 另验。 |

严格重开的Registry媒体从既有安全`lstat`投影`modified_at`；没有attempt时间时以明确标记的“文件时间”排序，
已知attempt时间优先，不以Manifest时间或当前时间冒充生成时间。可发现性须验证无query默认首页及普通筛选，不能只验exact深链。

视频库“打开所在文件夹”由 `runs-api.mjs` 与 `provider-console/scripts/media-folder.mjs` 提供本机桌面入口。
仅用户点击触发 same-origin、带专用 action header 的 POST，参数只有既有 opaque video token；
服务端重验已登记文件的 no-follow、containment、size 与 identity，再用 GIO 打开父目录。
Browser 不接收 absolute path，不允许任意 path/root，不写 Production state；其他浏览 API 保持只读。
缺失、变化、跨站或 desktop activation 失败均拒绝并显示 sanitized error；验证归入既有
`provider_console_node_tests`，真实桌面打开另经本机 Browser QA。

## Development Control Surface

| Surface | Primary Owner | Invariants | Forbidden Alternate Path | Focused Verification |
| --- | --- | --- | --- | --- |
| Standalone Reference Replica | `.agents/skills/reference-replica/SKILL.md` 与 `scripts/replica/` 管理参考剪辑操作；独立 Agentcut 工程保存 layers 与导出；现有 MiniMax Speech、Paid Provider 与 Audio Understanding 各持对应职责 | 用户确认整稿后经明确授权配音；稳定 episode voice workspace 中重开 canonical WAV。Agentcut 层文件写入显式独立项目；录屏及交付工作规则见 Skill。 | 在 Production 工程写 Agentcut layers 或用其替代 `ResolvedTimeline`/HyperFrames/P6；本地账本代替 committer、开发测试授权代替客户使用许可；保留原录屏于交付包。 | Harness `reference_replica_tests`、`task_architecture_gate` 和 Claude skill symlink 检查。 |
| Drama Authoring Advice | `.agents/skills/drama-authoring/**`；语义沿 accepted `docs/superpowers/specs/2026-08-28-ai-video-drama-authoring-and-acceptance.md`，镜头统筹归 `open-video` | 按需使用 Zenstory 故事/剧本与 Shuohao 制作设定，交接同一 Story/Scene/Character/Shot；开场站位仅提案，动态 blocking 归 Director，continuation 继承实际 accepted state；`runtime_skill_calls = 0`。 | 外部 project_tool/Dashboard/outline→render 第二流水线、平行 active 站位/剧情 schema、擅改批准动机/台词、把 advisory review 当 HUMAN media / P6 / Final Acceptance。 | Skill quick validation、相对引用/许可检查及原生无媒体 forward test；Runtime boundary 沿 `tests/test_runtime_skill_boundary.py`。 |
| Advertising Creative Advice | `.agents/skills/ad-creative/**`；Product Truth/package/Ad QC 继续归 `ecommerce-ad-workflow`，镜头统筹归 `open-video` | 从核实事实提出受众、angle、Hook、形式、文案与单变量假设，返回现有 G0–G7；剧情广告可借共用 craft；原声与必要后期声音统一设计，`runtime_skill_calls = 0`。 | 第二广告 package/投放账号状态、CLI/API 发布/预算操作、伪造评价/功效/表现数据、默认静音原片或删除必要配音、以模板规格覆盖用户时长/创意/媒体验收。 | Skill quick validation、相对引用/许可检查及原生无媒体 forward test；Runtime boundary 沿 `tests/test_runtime_skill_boundary.py`。 |
| Resident Specialist Drafting | `AGENTS.md` Canonical Ownership（创作意图 = 主会话 + 已批准的 Character/Scene/Shot）；付费/远程/账号类提交与既有台账归当前登记的制片 Agent（主会话）；导入、激活（Registry、Manifest、`ProductionStateCommitter`）与 commit/push 归当时唯一写入者（默认制片 Agent） | 团队制作中，主会话是当前登记的制片 Agent（`AGENTS.md` 术语定义）；是否处于团队制作、谁是当前制片 Agent 与写入者，以交接的 7 项材料为准，无法确认即视为身份未知，停止并报告。常驻专业岗（编剧连续性、剪辑字幕、声音音乐、美术资产、成片质检、观众体验评析等）不是主会话，也不是主会话派出的子代理或外部 Agent 委派，与用户直接对话不使其成为主会话。未持写入槽时，专业岗只在项目外目录产出草稿、候选意见与质检/评析报告；草稿只有经主会话导入并由用户批准后才成为创作意图。整个工作区同一时间只有一个写入者，写入槽默认在制片 Agent；专业岗须在项目内执行时，经 7 项材料交接取得写入槽，原持有者停止写入，持槽者只经 canonical owner 执行交接中列明的项目内操作（含该操作产生的 Production state 写入），完成后交回。导入、激活（Registry、Manifest、`ProductionStateCommitter`）与 commit/push 归当时唯一写入者；草稿转为创作意图始终经主会话导入并由用户批准，持槽不改变；专业岗持槽时只做交接中列明的项，commit/push 另须用户本人对该操作的授权。付费/远程/账号类提交与既有台账始终归制片 Agent，持槽不改变。写入槽与登记只是记录，不是锁或权限，不带来付费、生产或 commit/push 授权；写入者未知或冲突即停止。质检与评析报告是 advisory，不代替逐 Shot Gate、HUMAN review、P6 或 Final Acceptance；`runtime_skill_calls = 0`。 | 未经 7 项材料交接取得写入槽即写项目路径、持槽执行交接未列明的操作或绕过 canonical owner、专业岗提交 Provider/付费/远程/账号类调用或操作既有台账、未经用户本人授权由专业岗 commit/push、自称主会话或成为第二提交者/台账、未经导入与用户批准把草稿当已批准意图、多写入者并发、把专业岗自检或评析报告当 Gate PASS/HUMAN review/P6/Final Acceptance、主会话经 `omc ask` 或外部 CLI 调用专业岗。 | `python -m pytest -p no:cacheprovider tests/test_claude_code_adapter.py tests/test_agent_harness.py -q`；原生加载与 Hooks 行为另由对应模型未参与成员在原生 CLI 实测。 |
| Local ComfyUI Supervisor | `scripts/comfyui_supervisor.py`、`.agents/skills/h3-video/SKILL.md` | 本地ComfyUI必须由每次`start`新建且不可复用的user-systemd transient unit `ai-video-comfyui-<32-lowercase-hex>.service`持有，固定loopback listen与health endpoint；systemd strict-namespace unit enumeration是唯一owner discovery，不保存第二套pointer/job state。User runtime advisory mutex串行化完整start preflight、creation与health/final-state确认，使并发caller只能在前一调用结束后重新检查owner/port。`start`仅显式启动且`Restart=no`，存在任一strict匹配unit或端口占用时fail closed，成功前同时确认health、active state、non-zero MainPID、同一systemd `InvocationID`，并从`/proc`确认loopback listener socket由该MainPID持有；创建后的每个failure path只清理本次unique unit。`status`/`logs`只读，多个strict匹配unit时拒绝ambiguous control；`stop`只作用于发现的单一strict unit。Supervisor不自动启动、重启、提交workflow或恢复generation。 | Agent统一exec/nohup拥有长进程、后台shell子进程、固定/可复用unit name、用非exact prefix吞并unrelated service、外置可漂移pointer state、未串行化的check-then-start、仅凭共享port health冒充本unit readiness、端口占用时接管、broad pattern stop、多个owner时猜测、post-create failure泄漏unit、自动restart/start、把service active冒充Provider/media/quality PASS。 | `python -m pytest -p no:cacheprovider tests/test_comfyui_supervisor.py tests/test_agent_harness.py -q && python scripts/comfyui_supervisor.py status`；符合`AGENTS.md` local ComfyUI exemption的真实`start`/`stop`无需用户授权，但用户明确的read-only或禁止media effects仍须停止。 |
| Development Verification Harness | `scripts/agent_harness.py`、`scripts/agent_harness_policy.py`、`scripts/agent_harness_proof.py`、`scripts/agent_harness_audit.py`、`scripts/agent_harness_workspace.py`、`scripts/agent_harness_runtime.py`、`scripts/agent_harness_receipt.py`、`scripts/harness_pytest_guard.py`、`.agent/harness/policy.yaml`、`Makefile`、`.github/workflows/mandatory-gate.yml` | Completion scope只接受non-empty staged delta或commit range，并在detached worktree验证exact snapshot；commands使用argv + `shell=False`、timeout与sanitized env；pytest Python process限制为loopback socket/DNS API，pytest child process及Node/npm command不在OS级network isolation内。Checks按policy priority先执行scope/docs/policy-audit/task Architecture Gate，再执行较昂贵suite；always-selected policy audit在exact detached snapshot发现unmapped、unverified、missing或unreferenced owned/test path时fail closed并停止后续checks。receipt绑定scope/policy/env/check artifact bytes/self-hash，freshness verifier还从exact commit/index policy重算scope、routing、ordered selection、argv/cwd与每条passed/skipped record。Policy-declared coverage只在全部covering checks于同一exact-snapshot run实际通过后抑制covered command；full pytest只能显式覆盖其真正包含的Python suites，不能吞并Node/build checks。Covered check仍保留selected truth并记录same-run skip依据；audit要求tracked Python及声明的JS/MJS tests被check argv直接引用，只有明确记录的broad-selector exemption例外；unknown path fail safe到full tests + task-delta Architecture Gate。Provider Console按bridge、web、Sites/Worker职责分路由：web source另做offline client compile，只有bundle/package/Worker/Sites路径承担完整Sites build。Node dependencies必须先在source checkout按exact lock安装；Harness只在installed lock与snapshot lock一致时将该tree临时链接到detached checkout，本身不安装。显式使用PR时，PR gate先inspect exact event base/head，只有selected checks声明Node workspace dependency时才用pinned Node和`npm ci --ignore-scripts`预置dependencies，并由GitHub runner独立生成receipt/JUnit/log artifacts；当前server enforcement允许直接push，但阻止force push/deletion。 | `--path` completion proof、空scope pass、在shared dirty tree运行checks、把sanitized env误当OS级network sandbox、默认check启动可联网child process、未校验lock就链接host dependencies、让Harness自行安装dependency、用historical baseline debt污染task gate、把policy audit留到expensive suite尾部、只凭`status=passed`或self-hash接受不完整receipt、把stale/tampered或开发者提交的receipt当CI proof、静默忽略policy/routing drift、未通过covering check就跳过covered command、用partial suite反向覆盖full tests、让full pytest静默覆盖Node/build checks、把workflow存在或workflow-only push冒充server enforcement、CI读取Provider secret或运行live/paid smoke。 | `make harness-test && make harness-audit && python scripts/agent_harness.py inspect --path .github/workflows/mandatory-gate.yml && python scripts/agent_harness.py inspect --path provider-console/tests/sites-worker.test.mjs`；staged completion用`make harness-verify`，commit completion用`make harness-verify-range BASE_REF=<ref>`并以`make harness-receipt RECEIPT=<path>`检查exact policy/scope/routing/check records与artifact hashes；远端另验证workflow run/check URL、active ruleset ID/API payload与`main` protection truth。 |
| Documentation Contract Gate | `.agent/harness/docs-contracts.yaml`、`scripts/docs_contract_gate.py`、canonical spec YAML front matter | Registry只属于Development Governance；`surface_id`与active canonical spec唯一，spec metadata exact匹配finite statuses，owner/evidence paths与Harness check IDs存在，Python assertions只做AST/static parsing。`docs_contract_check`是Harness always check且由documentation category显式拥有，因此code-only delta也会运行。Runtime baseline继续拥有动态implementation/evidence状态。 | Product Runtime import gate/registry、执行module读取constant、网络/Provider/credential/write、第二runtime registry、以regex/LLM宣称理解全部自然语言、用full tests或Architecture Gate替代docs contract check。 | `python -m pytest -p no:cacheprovider tests/test_docs_contract_gate.py tests/test_agent_harness.py -q && python -m scripts.docs_contract_gate check && make harness-audit`；arbitrary narrative与architecture semantics仍需human/Codex review。 |
| Creative Request Director Strategy Preflight | `.agent/context/control-plane-playbook.md`是routing owner；`.agents/skills/open-video/SKILL.md`的Step 1拥有来源保留、design、已知失败repair的advisory边界，既有`validate_director_coverage.py`拥有design evidence validation；Seedance actual-input边界归`seedance-authoring`及`authoring-common.md` | 先识别用户任务目的，缺approved项目格式不等于创作未定。已选来源保持原prompt/reference并构造语义不变approved Shot；必要技术适配展示exact diff，不能冒称原样baseline。仅新创作/已授权优化的raw input进入Director design，保留explicit constraints及source→inventory→coverage review；已知失败repair只对应失败项、保留完整目标和已满足部分。所有分支保留canonical Shot、selected Provider capability、authorization/budget/egress/permit与media Gate。Validator仅验证declared结构/来源锚点/coverage，不证明完整提取、语义保真或生成质量。 | 仅因来源未导入Shot就自动优化、借技术适配新增创作、无证据编造必填字段、内部enums/完整contract机械进入模型prompt、保存原文或validator PASS冒充实际输入保真/Shot approval/paid授权/媒体质量；来源保留旁路canonical gates、unknown盲重试、design伪造user evidence或让Product Runtime依赖Skill/script。 | `python -m pytest -p no:cacheprovider tests/test_open_video_skill.py tests/test_seedance_authoring_skill.py tests/test_runtime_skill_boundary.py tests/test_agent_harness.py -q` |
| Seedance Authoring Skill | `.agents/skills/seedance-authoring/**`；`AGENTS.md`只存durable routing summary，`.agent/context/control-plane-playbook.md`是detailed routing owner | 只消费approved Shot/Generation Requirement、preselected exact Seedance model/profile identity、version/mode/runtime surface和semantic reference roles；shared authoring knowledge加exactly one version overlay。Mode是profile，不拆Skill；output仅为advisory prompt/reference expression，必须回到existing AI-VIDEO contracts，`runtime_skill_calls = 0`。 | 第二router/capability registry、asset manifest/provider tag compiler、runtime/API/ComfyUI执行或validation、Provider selection/lifecycle、continuity/P6/Final Acceptance/Harness ownership，或让`src/ai_video/**`依赖Skill。 | `python -m pytest -p no:cacheprovider tests/test_seedance_authoring_skill.py tests/test_runtime_skill_boundary.py tests/test_agent_harness.py -q` |
| AI-VIDEO Session Record Hook | `.codex/hooks.json`、`.agents/skills/record-ai-video-session/SKILL.md`、`.agents/skills/record-ai-video-session/scripts/session_record_hook.py`、`docs/record_for_agent/2026-08-21-session-evidence-automatic-recording-and-rag-boundary.md` | `SessionStart`初始化session-local `ACKED`空scope；`PostToolUse`只从本session的`apply_patch`或simple exact `git add <specific-files>`登记task-owned paths，并排除`docs/record_for_agent/`。checkpoint fingerprint只绑定这些path的当前bytes/type，不绑定全仓`HEAD`、index或unrelated dirty/untracked state；task-owned content变化进入`PENDING`。每个session state的load/update/write与ACK由同目录mode-`600` file lock串行化；显式path list达到bounded cap后，以event-scoped overflow digest继续保证后续归因事件重开`PENDING`，不得静默丢失。`PreCompact`对同一pending fingerprint最多注入一次strong reminder，`Stop`只对未ACK的session-owned checkpoint返回同一`capture_request_id`的`decision: block`；recursive Stop不ACK。`recorded` ACK必须携带`learning_outcome=no_candidate|pending_candidate`，`no_record`只接受`not_applicable`，随后才回到`ACKED`。是否达到stable boundary、durable record写入与distillation outcome本身继续由对应Skill独占；hook state只写`.git/ai-video-session-record-hook/`且Product Runtime不得依赖。 | hook使用全仓fingerprint猜session ownership、解析chained/broad/glob Git command扩大ownership、无锁覆盖并发path attribution、达到path cap后静默丢ownership、因unrelated HEAD/index/untracked变化重开checkpoint、recursive Stop自动ACK、record artifact/commit触发自身、伪造或猜测`capture_request_id`、`recorded`但无learning outcome就ACK、直接写`docs/record_for_agent/`、注册global hook、运行Provider/tests/network/media、读取transcript/raw secret、把hook request当作runtime truth或制造无ACK出口的Stop loop。 | `python -m pytest -p no:cacheprovider tests/test_record_ai_video_session_hook.py tests/test_agent_harness.py -q` |
| Experience Learning And Confirmation | `.agents/skills/distill-ai-video-learning/**`、`docs/record_for_agent/learning/**`；`record-ai-video-session`只拥有classification/Evidence Index capture与automatic handoff/ACK enforcement，Agent Memory只拥有authority-preserving retrieval和allowlisted metadata projection | stable record后automatic evaluation；`recorded` ACK必须携带`no_candidate|pending_candidate`。Opt-in empirical record以`evidence_index_version: "1"`声明identity spine；distillation唯一按`independence_key`去重support/counter，保留same-attempt technical/human等proof layers，并以typed relation区分new attempt、new proof、conclusion supersession与input reuse。Admission只接受`TWO_INDEPENDENT_ATTEMPTS`、`CONTROLLED_MULTI_ARM`或`MATERIAL_EXISTING_CLAIM_UPDATE`，由Skill-local read-only validator对显式paths fail closed；legacy/`needs_identity`仍可检索但不自动admit。Agent Memory只投影`record_kind/topic_id/learning_eligibility/evidence_index_version`，不改变ranking、path-owned authority/document kind或count。Active adopted lane与pending candidate lane分离；candidate checkpoint只含claim path，确认绑定exact commit与其中file bytes SHA-256及sanitized actor/time/evidence pointer；`CONFIRMED`不等于`ADOPTED`，只有target owner完成mandatory verification后pending才替换active。 | 用document、record link、RAG hit/chunk、artifact version、proof layer或same evidence多次引用冒充independent units；从path/chunk合成key；`INPUT_REUSE_ONLY`进入support/counter；模糊identity时猜测/fallback；frontmatter伪造learning authority或metadata改变ranking/admission；Product Runtime/Provider自动学习caller、RAG score充当confidence、单case泛化、pending覆盖active、无immutable confirmation preimage、无user confirmation修改Skill/Policy/Preflight/Contract/Gate、generic patch engine、自动Provider selection/retry/media/activation/P6/Final Acceptance/target commit/push/release、Learning Claim成为第二Production truth。 | `python -m pytest -p no:cacheprovider tests/test_distill_ai_video_learning_skill.py tests/test_experience_evidence_identity.py tests/test_record_ai_video_session_hook.py tests/test_agent_memory.py tests/test_agent_harness.py tests/test_runtime_skill_boundary.py -q && python -m scripts.architecture_gate check` |
| Generated-Video Analysis Hook | `.codex/hooks.json`、`.claude/settings.json`、`src/ai_video_mcp/server.py`、`src/ai_video_mcp/serialization.py`、`src/ai_video_mcp/analysis_hook.py`、`tests/test_mcp_analyze.py` | Codex与Claude Code project-local `PostToolUse`复用同一queue，只从structured successful tool result或Claude MCP `content[].text` JSON接受fresh、existing、non-symlink、repo-contained local MP4；relative path按event cwd解析。Queue先跳过existing exact identity再应用单event最多64个new output的cap，多个outputs只启动一个detached batch；overflow必须显式报告且repeated event仍能继续排队。plain-text path、failed result、旧文件、repo外文件与`video-analysis`自身结果均忽略。Hook只以mode-`600` job写入`.git/ai-video-analysis-hook/`，不在hook timeout内运行media work；spawn失败必须删除本batch exclusive jobs使后续event可重试。同repo全部显式MCP tool calls（包括不同Agent的独立stdio processes）与background analysis共用mode-`600` worker lock全局串行；explicit waiter在取得lock前保持async cancellation-aware，已取消的waiter不得随后启动operation；operation启动后的cancellation必须继续持锁直到worker真正结束。等待lock不改变tool schema/output，也不等于共享process-local Whisper/model cache。Worker从held source FD复制mode-`400` private MP4 snapshot，只向现有`video_analyze` core传入该snapshot；写result前必须重验snapshot SHA-256、source SHA-256与queued metadata，随后删除snapshot。result/lock identity绑定exact source SHA-256与automatic analysis-profile fingerprint；automatic profile固定为最多4帧、scene detection开启、Whisper关闭。Claude-compatible client的model endpoint/credential由client config独占；MCP/hook不保存、不选择也不调用语义模型。result只是不进入Product Runtime的advisory raw evidence，`production_verdict=null`。显式MCP调用仍保留，P6 Production review仍只能从durable intent与committer-issued one-use permit进入。 | 扫描工作区猜新视频、从free-form prose提取路径、同步运行ffmpeg/Whisper、无界fan-out或并发media analysis、为显式调用与hook建立不同lock owner、已取消waiter之后ghost执行、operation仍在运行时提前释放lock、把execution串行冒充single process或single GPU-resident model、跳过existing identity前截断导致valid output永久遗漏、直接分析mutable source path、复用不同analysis profile的旧result、让hook/MCP保存或选择Claude-compatible endpoint/model/credential、分析submit/poll/failed/旧artifact、repo外或symlink path、递归消费自身analysis结果、运行Provider/network/paid effect、自动retry generation、写Manifest/Registry/activation/review/repair/final acceptance、把queue/result当作P6 PASS或delivery truth。 | `python -m pytest -p no:cacheprovider tests/test_mcp_analyze.py tests/test_record_ai_video_session_hook.py tests/test_agent_harness.py -q` |

Harness 每项 check 前及结束时核对 exact source scope，drift/读取失败保留已有证据并停止余项。
`scripts/agent_harness_canvas_data.py` 仅将 exact changed paths 交给 existing Canvas read-only
author/preflight，检查后临时 Production 目录必须为空；不建立第二个 schema/identity/lifecycle owner。
数据与 runtime、image 与共享 reader/graph/writer 的 check catalog 只归 policy；README 不触发
Canvas runtime suite，shared-owner 与 unknown-path 的广域验证保持有效。

AOCI project cognition 只是 advisory Development Governance 数据：`aoci.txt`、
`aoci.meta.txt`、`aoci.code.txt` 与 `.aoci/` 白名单文件是项目资产；
`.aoci/` 的 transactions、drafts、previews 仍是本机 runtime history。
Harness `aoci_project_cognition` category 通过
`tests/test_aoci_project_cognition.py` 核对 baseline 路径包含性与 Git 排除语义。
认知条目不得覆盖当前源码、canonical Product state 或 executable tests。

已提交的 Ninebot authoring package 与 visual contracts 仍是
`ecommerce-ad-workflow` 输入，不建立第二套 Production owner。Harness
`ninebot_ecommerce_authoring` category 执行 Skill validator/fixture suite 与
Ecommerce Job contract suite；`tests/test_ecommerce_ad_workflow_skill.py`
核对 exact package/2 与 runtime handoff 的一致性。

## Quality Intelligence Advisory Surface

| Surface | Primary Owner | Invariants | Forbidden Alternate Path | Focused Verification |
| --- | --- | --- | --- | --- |
| QualityExperienceRecord v1 Q0 Passive Capture | `src/ai_video/quality_intelligence/**`、explicit non-Production `pilot_dataset_root/quality-experience/v1/` | `QualityExperienceStore`只写显式dataset root；schema `1.1`以独立`continuity_evidence` binding承载evaluator pointer/fingerprint/hashes并与record artifact/Shot/constraints cross-check，保持`1.0`兼容；P6 observations只承载strict-reopened Review/Repair/Final Acceptance receipts，累积repair outcomes固定`stale`。`capture_post_qa_quality_experience()`只接受exact project/attempt selector与strict Q0 advisory/analyzer/human context；runtime planning/routing/provider/prompt/parameters/inputs只从Manifest 2.10 checkpoint、artifact/probe/provenance/evaluator/Registry evidence strict派生，未持久化lineage为tagged `not_applicable`，caller不得覆盖。Analyzer `analysis/**`与human `reviews/**` documents均no-follow exact reopen；human metadata还绑定fallback hash/evaluation fingerprint。Pure adjudicator派生PASS/FAIL的`continuity_score=1.0/0.0`，`NOT_EVALUATED`及任何stale/incomplete evidence fail closed。prospective record一attempt一deterministic `AttemptIdentityKey`，same key/same bytes为zero-write、same key/different bytes为typed conflict；cohort/roster/index closure、historical import、exact lookup与advisory projection既有contract不变。 | Q0写Manifest/Registry/P6/P8、引入第二Production writer/QA/acceptance truth、caller提交runtime projection、continuity evidence与record artifact/Shot/constraints内部矛盾、历史P6 outcome冒充fresh、把capture插入Provider/committer/evaluator/reviewer/recovery/activation callback、运行Provider/probe/analyzer/evaluator或自动创建Pilot index、mutable `latest`、让`lab_only`进入Pilot index、raw prompt/Provider response/signed URL/credential/private path/reviewer PII进入record/error/repr/fixture/projection、projection写docs或build/search Agent Memory。 | `python -m pytest -p no:cacheprovider tests/test_quality_experience_capture.py tests/test_quality_experience_models.py tests/test_quality_experience_store.py tests/test_quality_experience_dataset.py tests/test_quality_experience_rag_projection.py tests/test_production_continuity_evaluator.py tests/test_production_generated_video_e2e.py tests/test_agent_harness.py -q`；另运行`python -m scripts.architecture_gate check`。 |

## Legacy Runtime Surfaces

| Surface | Primary Owner | Invariants | Forbidden Alternate Path | Focused Verification |
| --- | --- | --- | --- | --- |
| CLI | `src/ai_video/cli.py` | Public commands 保持 `validate`、`run`、`resume`；`validate` 无副作用；typed failure 转成用户可理解的输出。 | 在其他模块解析 CLI、增加隐式 v2 command、绕过 typed error mapping。 | `python -m pytest tests/test_cli.py -q` |
| Config and Paths | `src/ai_video/config.py` | YAML + Pydantic loading；持久化路径为干净绝对路径；non-local ComfyUI 必须 explicit opt-in。 | 在 pipeline/render/client 中重复路径策略或默认放行 remote host。 | `python -m pytest tests/test_config.py -q` |
| Workflow Loading | `src/ai_video/workflow_loader.py` | API JSON 与 UI workflow JSON 都走标准 production loader。 | 裸 JSON/YAML parsing 形成第二条 UI-to-API conversion path。 | `python -m pytest tests/test_workflow_loader.py -q` |
| Workflow Rendering | `src/ai_video/workflow_renderer.py` | Template + binding + shot context 的转换保持纯逻辑、no-network，并提供可定位的 binding path error。 | 在 CLI/pipeline 写死 node ID 或在 renderer 内执行 transport。 | `python -m pytest tests/test_workflow_renderer.py -q` |
| ComfyUI Transport | `src/ai_video/comfy_client.py` | 只负责 HTTP transport、polling、artifact collection 与 typed transport failure；不知道 Shot orchestration。 | 在 client 中实现 Shot order、resume、state activation 或 remote fallback。 | `python -m pytest tests/test_comfy_client.py -q` |
| Pipeline and Resume | `src/ai_video/pipeline.py` | 顺序 Shot execution、bounded typed retry、optional last-frame chaining；resume 从既有 manifest 恢复并跳过仍有效工作。 | 对同一 `run_id` 再调用 `run()` 模拟 resume，或使用 blanket downstream rerun。 | `python -m pytest tests/test_pipeline.py tests/test_resume_e2e.py -q` |
| Legacy Manifest and Output | `src/ai_video/manifest.py`、`src/ai_video/pipeline.py` | Manifest 原子写入；artifact hash 代表已持久化 bytes；flat `runs/<run_id>/` layout、terminal state 与 `final_output` 保持可恢复。 | 非原子终态写入、带 `..` 的持久化路径、无 schema authorization 的 layout mutation。 | `python -m pytest tests/test_manifest.py tests/test_pipeline.py -q` |
| ffmpeg | `src/ai_video/ffmpeg_tools.py` | 负责 probe、clip validation、frame extraction、normalize 与 stitch；stream-copy 不可用时使用既有 re-encode fallback。 | 在 pipeline 复制 ffmpeg policy，或把 v2 renderer ownership隐式并入 Legacy helper。 | `python -m pytest tests/test_ffmpeg_tools.py -q` |
| Architecture Gate | `scripts/architecture_gate/**`、`architecture_gate.toml` | Gate只做deterministic local Python source analysis。Schema v2的`module_sets`、`dependency_rules`与exact dated exceptions是human contracts的唯一machine projection；repository rule values只能来自TOML。LOC/fan-out/cycle继续使用historical baseline ratchet，direct runtime import rules始终对current snapshot绝对求值，`update-baseline`不得豁免；unknown顶层field、错误schema type、active但零匹配的module set与syntax evidence缺失均fail closed。Function-local direct imports进入dependency rules，标准`TYPE_CHECKING` guard不进入runtime rules；Schema v1保持metrics-only compatibility。 | 独立architecture manifest或Skill rule copy、把Harness categories解释为module ownership、在Python source hard-coderepository rule list、通过刷新baseline或wildcard exception隐藏dependency violation、复用Production dependency graph、把static PASS解释为public API、canonical writer、runtime call graph、SDD compliance或media/Production acceptance、机械拆散cohesive transaction lifecycle。 | `PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider tests/test_architecture_gate.py tests/test_architecture_gate_cli.py -q && PYTHONDONTWRITEBYTECODE=1 python -m scripts.architecture_gate check --base-ref HEAD --format json`；dynamic imports、任意`TYPE_CHECKING` alias、re-export、Node/workflow与runtime dataflow仍需其他evidence。 |

## Production Runtime Surfaces

| Surface | Primary Owner | Invariants | Forbidden Alternate Path | Focused Verification |
| --- | --- | --- | --- | --- |
| Ecommerce Production Job M0–M7 | `ecommerce_job_contracts.py`、`ecommerce_job_compiler.py`、`ecommerce_job_projection.py`、`ecommerce_job.py`、`ecommerce_job_execution.py`、`ecommerce_job_repair.py`、`ecommerce_job_assembly.py`、`ecommerce_job_review.py`、`delivery_packager.py`；ordered Shot execution delegates to existing `ecommerce_ad_coordinator.py`；Skill-side `export_runtime_handoff.py` only owns pure authoring export | Four exact immutable visual contracts remain separate and preserve Product Truth/unresolved gaps. Compiler emits existing sealed artifacts plus asset-free Registry；only `ProductionStateCommitter.bootstrap_initial_state()` writes；`inspect()` strictly reopens canonical state. `advance_once()` delegates ordered execution for one projected Shot, maps PASS to canonical activation, FAIL to bounded media repair, NOT_EVALUATED to evidence repair first, and unknown outcome to explicit recovery stop. Same-media evidence replacement retains all prior exact pointers in canonical Manifest and strict reopen verifies them; an unfinished repair under a changed selected QA blocks before effects, while an activated PASS reopens against its original QA pointer. New media repair submit requires exact evaluation and committer-owned quality-rejection closure of its prior attempt; unresolved submit remains stopped after recovery without proof. Provider switching requires new routing/binding/permit/attempt identity. Composition consumes the existing `CompositionSpec -> ResolvedTimeline -> HyperFrames` path；whole-ad review and Final Acceptance consume exact active render evidence；delivery atomically publishes verified bytes without re-encoding or Product-state mutation. Exact replay has zero external effects. | Runtime importing Skill、generic visual defaults、invented protagonist、dropping capability/product gaps、persisted `job.json` lifecycle、copied ordered-Shot algorithm、second Manifest/timeline/renderer/writer/activation/review/delivery truth、blind retry/remint after unknown outcome、packaging an unaccepted or mismatched render、calling the Python Job API a public CLI、or treating offline PASS as rendered-media/human acceptance. | `python -m pytest -p no:cacheprovider tests/test_production_ecommerce_job_contracts.py tests/test_production_ecommerce_job_compiler.py tests/test_production_ecommerce_job_projection.py tests/test_production_ecommerce_job.py tests/test_production_ecommerce_job_repair.py tests/test_production_ecommerce_job_assembly.py tests/test_production_ecommerce_job_review.py tests/test_production_ecommerce_job_e2e.py tests/test_production_delivery_packager.py tests/test_production_ecommerce_post_media_e2e.py tests/test_runtime_skill_boundary.py -q` |
| Generated Video Native Audio Derivation | `generated_video_audio.py`、`_state_commit_generated_video_audio.py`、`ProductionStateCommitter`；[contract](generated-video-audio.md) | strict source request/status/fetch/bytes与已结算remote budget绑定；PCM WAV保留GENERATED provenance，唯一committer登记P4素材；exact replay重验来源与产物且不重复提取/写入。 | 未结算源登记、把operator ceiling当实际扣费、伪装普通音频导入、direct mux、自动激活源视频或把登记当质量验收。 | `python -m pytest -p no:cacheprovider tests/test_production_generated_video_audio.py tests/test_production_audio.py tests/test_production_state_commit.py tests/test_production_state_recovery.py -q` |
| P2 Production Reader | `src/ai_video/production/models.py`、`hashing.py`、`paths.py`、`validation.py`、`registry.py`、`project.py` | Strict/read-only/no-network loading of Manifest-selected exact project/registry revision；semantic hash、reference 和 root containment 必须验证。 | 在 reader/registry/validation 中写入、恢复、激活 state，或绕过 exact selected revision。 | `python -m pytest tests/test_production_models.py tests/test_production_validation.py tests/test_production_registry.py tests/test_production_project.py tests/test_config.py tests/test_cli.py -q` |
| P2A State Commit and Recovery | `src/ai_video/production/state_commit.py`、`_state_commit_*` | Single committer owner；initial bootstrap 先在 scratch strict reopen exact Project/Registry referenced-artifact closure，再写 immutable snapshots 并以 Manifest 2.0 revision 1 原子激活；bundle-identity exact replay 为 zero-write；immutable snapshot write/fsync/promote/reopen；final Manifest replace 是 logical commit point；recovery 只接受 exact old/new state。 | 第二 writer、未引用/缺失的 bootstrap artifact、reader auto-recovery、overwrite promotion、schema downgrade、猜测或自动激活 orphan。 | `python -m pytest tests/test_production_bootstrap.py tests/test_production_state_commit.py tests/test_production_state_recovery.py tests/test_production_models.py tests/test_production_project.py tests/test_production_state_commit_structure.py -q` |
| Known-Unsubmitted Video Closure | `_state_commit_video_unsubmitted.py`、`ProductionStateCommitter.close_unsubmitted_video_generation()`、feedback owner | standard reopen + CAS下仅关闭exact RUNNING/REQUEST、无paid/local intent/status/fetch/reservation且具有canonical not_submitted experience的attempt；保存actor/reason、specific terminal error及全部immutable history。exact replay零写入，feedback保持not_submitted；same-task successor可消费已应用但未使用的quota。既有Manifest字段与历史hash兼容。 | 关闭paid/unknown/interrupted attempt、退款或清除reservation、更改旧request/profile/experience、将技术关闭当Provider失败、绕过完整history/预算/新permit或质量gate。 | `python -m pytest -p no:cacheprovider tests/test_production_video_unsubmitted.py tests/test_production_paid_submit_quota.py tests/test_generation_feedback.py tests/test_generation_execution_guards.py -q` |
| P3 Composition and HyperFrames | `src/ai_video/production/composition.py`、`_hyperframes_source.py`、`hyperframes.py`、`visual_media.py` | `ResolvedTimeline` 是唯一时序真相；local raster 与带 exact `VideoAssetMetadata` 的 H.264 MP4 visual spans 都进入同一个 pinned local HyperFrames path；video trim必须精确覆盖resolved Shot；caption `font_family` 只能使用 pinned renderer 同名 bundled canonical family 或 supported CSS generic，unsupported/alias-substituted family 必须在 source staging 前 typed fail closed；selection 先 durable，verified source/output/state 后才能原子 activation。 | 第二 timeline、alternate renderer fallback、native video audio绕过P4 mixer、未验证 output activation、任意 custom font、silent font alias/fallback、伪造 `local()` font-face、禁用 renderer lint、导出低层 runner 形成旁路。 | `python -m pytest tests/test_production_composition.py tests/test_production_hyperframes.py tests/test_production_state_commit.py tests/test_production_state_recovery.py -q` |
| P4 Voice and Captions | `src/ai_video/production/audio.py`、`captions.py`、`elevenlabs.py` | Provider-neutral sealed request；`voice_parameters.py` 独占参数模型并由 audio 兼容导出，`elevenlabs_performance.py` 只编译封存的 v4 tags，原台词与 synthesis text 分离，预算/egress 绑定完整输入；budget/egress preview 和 durable intent precede submit；`CaptionTrack` 是 canonical structured source；audio/caption timing 仍归同一 `ResolvedTimeline`。 | 第二 audio timeline、burned-in pixels 充当 caption truth、blind provider retry、ElevenLabs implicit/default path。 | `python -m pytest tests/test_production_audio.py tests/test_production_captions.py tests/test_production_elevenlabs.py tests/test_production_voice_captions_e2e.py tests/test_production_state_commit.py tests/test_production_state_recovery.py -q` |
| P5 Dependency and Selective Rebuild | `src/ai_video/production/dependency.py` | Graph snapshot immutable 且不存 mutable lifecycle；Manifest 独占 desired/applied states；canonical desired recursion 与 precise transitive invalidation保持不变；render unit 只能 final activation 后一起 fresh。 | Blanket stale、第二 resolver、graph 推导 timeline、单独推进 composition/timeline/source/render node。 | `python -m pytest tests/test_production_dependency.py tests/test_production_selective_rebuild.py tests/test_production_models.py tests/test_production_project.py tests/test_production_state_commit.py tests/test_production_state_recovery.py -q` |
| P6 Review and Repair | `src/ai_video/production/review.py`、`continuity_evaluator.py`、`continuity_onnx_backend.py`、`local_continuity_reviewer.py`、`src/ai_video_mcp/tools/review.py`、`optimize_plan.py`、`apply_optimization.py` | `video-analysis`只收集raw evidence；Manifest/committer拥有review/repair/final-acceptance lifecycle；semantic PASS需要policy-selected durable evidence。Continuity evaluator只提交exact request/MP4/constraints/profile-bound raw measurements，verdict继续由P6 deterministic adjudicator派生。Hybrid v1必须以sealed RGB sampler + detector/ReID track证明motion、signed entrance/exit与same-track re-entry；coverage/confidence/identity stability不足一律`not_evaluated`。CUDA profile必须绑定exact model/conversion/runtime/preprocess/decode/NMS/provider bytes且禁CPU fallback；local assembly必须显式提供absolute model/ffmpeg paths、tool identities与bound human fallback，不得注册default或构造无fallback reviewer。未校准profile允许automatic mismatch fail closed，但automatic match必须降为`not_evaluated`并由bound human evidence确认。identity、camera axis、framing无可信backend时同样必须转human fallback；repair绑定exact approved P5 closure。 | Analyzer/model自报Production verdict、grayscale/frame-difference heuristic自判人物出入画、把不支持、低置信度或未校准automatic match猜成Production PASS、缺失或不完整continuity evidence仍activation、CUDA profile静默CPU fallback、runtime自动下载model、未经授权repair、第二QA/control path。 | `python -m pytest -p no:cacheprovider tests/test_mcp_review.py tests/test_mcp_optimize_plan.py tests/test_mcp_apply_optimization.py tests/test_production_review.py tests/test_production_continuity_evaluator.py tests/test_production_continuity_onnx_backend.py tests/test_production_local_continuity_reviewer.py tests/test_production_repair.py tests/test_production_state_commit.py tests/test_production_state_recovery.py -q` |
| P7 Image Contract and Activation | `src/ai_video/production/image.py`、P7 state-commit/reader extensions | Request 绑定 exact target Shot/role、prompt/parameters、Character/Scene/reference 与 base tuple；measured PNG/provenance durable；committer原子切换 target-only project/registry/graph。 | P7 自建 resolver/writer、automatic reference regeneration、remote Provider、renderer/video generation 或 Legacy CLI path。 | `python -m pytest -p no:cacheprovider tests/test_production_image.py tests/test_production_image_e2e.py tests/test_production_models.py tests/test_production_registry.py tests/test_production_validation.py tests/test_production_project.py tests/test_production_dependency.py tests/test_production_selective_rebuild.py tests/test_production_state_commit.py tests/test_production_state_recovery.py -q` |
| P7.1 Local Image Adapter and Human Import | `src/ai_video/production/comfy_image.py`、`image_import.py`、sealed workflows/profiles | Concrete adapter 只接受 profile-listed loopback API origin并禁用 API proxy/redirect，artifact GET可按下载 owner 跟随 CDN；exact components/workflow/nodes 在 R+1 前 preflight；human import 只记录 truthful actor/source/PNG evidence。 | Remote/fallback endpoint、preflight 后补验证、虚构 web backend/request/automation、第二 import writer。 | `python -m pytest -p no:cacheprovider tests/test_production_comfy_image.py tests/test_production_image_import.py tests/test_production_p7_1_local_image_e2e.py tests/test_comfy_client.py tests/test_workflow_loader.py -q`；涉及 host inventory 时另运行 `scripts/check_p7_1_comfy_compatibility.py` |
| Ecommerce Product-Interaction Source Preparation | `commercial_execution.py`、`commercial_reference.py`、`commercial_source_preparation.py`、`commercial_visual_review.py`、`commercial_image_import.py`、`commercial_dependency.py`、`_commercial_source_state.py`、`_commercial_project_reader.py`、`_state_commit_commercial_source*.py`、existing Planner/Router/compiler/P6/P5 owners | `AdCreativePlan /2`的`PRODUCT_INTERACTION` intent纯投影为exact `ProductReferenceSet`和registered-import request；`P7_GENERATION` fixed BLOCKED。Manifest 2.12只由`ProductionStateCommitter`保存candidate、authorizer-selected review intent、evidence/receipt与approval；intent durable consume后才签发process-local one-use permit，caller/analyzer不能自批durable PASS。P6 semantic PASS、current Registry/import PNG/QA policy/dependency graph/Shot/Character/Scene lineage与approved keyframe exact一致后，Planner才生成provider-neutral `/3` product-fidelity requirement；direct recovery与每个replay都strict reopen full current chain并绑定caller request/candidate。Router只允许同一first-frame I2V，不fallback到T2V/generic reference/overlay。Product/reference/keyframe/Shot edges仍由existing Dependency Graph计算closure，classifier只提出root/boundary。Historical Ad `/1`、requirement `/1`/`/2`和Manifest 2.0–2.11 strict reopen保持兼容。 | Caller-supplied legacy source pointer满足new attempt、candidate/importer/analyzer自批PASS、第二Registry/Manifest/P6/repair owner、错误request/candidate复用旧receipt、未注册或stale product bytes、approval前进入Planner、P7 callback、T2V/generic-reference/flat-overlay降级、自动repair、把offline structural SELECTED解释为Provider/media/P6/Final Acceptance。 | `python -m pytest -p no:cacheprovider tests/test_production_commercial_execution.py tests/test_production_commercial_reference.py tests/test_production_commercial_source_preparation.py tests/test_production_commercial_visual_review.py tests/test_production_ecommerce_product_interaction_e2e.py tests/test_production_ad_creative.py tests/test_planning_video_planner.py tests/test_shot_readiness_gate.py tests/test_production_video_requirement.py tests/test_production_shot_router.py tests/test_production_provider_neutral_adapters.py tests/test_production_image_import.py tests/test_production_review.py tests/test_production_repair.py tests/test_production_state_commit.py tests/test_production_state_recovery.py tests/test_production_state_commit_structure.py -q` |
| Paid Provider Safety Gate | `src/ai_video/production/paid_provider.py`、`_state_commit_paid_provider.py`、`_paid_provider_project_reader.py` | Provider-neutral preview、exact egress、secret reference、explicit actor authorization 与 budget reservation 必须绑定同一 sealed request；committer先持久化 one-use submit intent，Gate-owned `PaidProviderSubmitReceipt` 独占 billable external-effect identity；known-no-effect、accepted与outcome-unknown使用不同 durable outcome，unknown不得自动重试。 | Adapter自授权、自行预留/结算budget、在durable intent前submit、持久化raw secret、复制external task ID、unknown后remint permit或blind resubmit。 | `python -m pytest -p no:cacheprovider tests/test_production_paid_provider.py tests/test_production_paid_provider_state.py tests/test_production_paid_provider_e2e.py tests/test_production_state_commit.py tests/test_production_state_recovery.py -q` |
| Paid Budget Ceiling Extension | `paid_provider_budget_extension.py`、`PaidProviderBudgetSnapshot`、`ProductionStateCommitter.extend_paid_provider_budget()`、strict paid reader | 显式授权绑定 project、exact base budget pointer、原 Manifest revision、actor 与有限递增 ceiling；唯一 committer 保留原 reservations/attempts，发布新 immutable snapshot 和 active pointer。空 extension 字段省略以保留旧 hash；后续 reserve/submit/settle 保留历史链，reader 重验 base bytes 与首次扩容快照。一次paid-evidence读取以私有DAG traversal复用已完成的ceiling/quota历史验证，active ancestry仍拒绝cycle；每次pointer/content-hash访问先重测当前bytes及适用身份，未完成/失败节点不复用，public新调用建立fresh scope，不跨调用或锁缓存。Exact replay 无新增写入。 | 重置账本、释放旧预留、虚构 actual cost、以扩容解除 blocked/unknown、重复追加同一授权、改写历史 Gate、把内部上限描述成官方价格。 | `python -m pytest -p no:cacheprovider tests/test_production_paid_budget_extension.py tests/test_paid_budget_read_traversal.py tests/test_production_paid_provider.py tests/test_production_paid_provider_state.py tests/test_production_paid_provider_e2e.py -q` |
| Paid Submit Quota Extension | `paid_provider_submit_quota.py`、`PaidProviderBudgetSnapshot`、`ProductionStateCommitter.extend_paid_provider_submit_quota()`、strict paid reader | 显式追加一次绑定原 task、exact prior/target binding、base ledger、Manifest CAS 与 human opt-in；仅 target 的无 effect REQUEST 可追加，保留已用次数、原金额与 reservations。首次扩额只为 exact target 放行；target 已 terminal 且保留 known accepted/settled paid submit 与 exact fetch 后，同 task 后续 attempt 可只读继承已生效 ceiling；也允许经 `close_unsubmitted_video_generation` 验证关闭、无任何submit/reservation且保留exact not_submitted experience的target继承原ceiling。verified关闭发生于quota应用前时，未获retained quota的ceiling只作未生效提案；判定独立于entry选定的prior ceiling，不能借选择此prior升格未生效额度；后继仍须以真实prior及当前ledger/CAS应用原exact extension。仍核对累计消费、完整history、当前授权及新 one-use permit。空字段兼容旧 hash，后续 Gate 与 ledger 保留授权链。 | 新建 task 清零次数、隐式按金额换算次数、扩大 local/repair policy、改写旧 binding、对 unknown/blocked/unsettled 追加、从普通未提交/running/interrupted/unknown或未验证关闭target继承、重放 extension 或旧 permit 为其他 attempt 新增额度。 | `python -m pytest -p no:cacheprovider tests/test_production_paid_submit_quota.py tests/test_production_video_unsubmitted.py tests/test_production_paid_budget_extension.py tests/test_generation_execution_guards.py -q` |
| P8 Video Schema and Read-Only Evidence | `src/ai_video/production/models.py`、`validation.py`、`_lifecycle_schema.py`、`registry.py`、`_video_project_reader.py`、`project.py` | Manifest 2.7/2.8独占historical video lifecycle；Manifest 2.9 additive保存continuity evaluator intent/evidence checkpoint；Manifest 2.10的`EVIDENCED` state进一步强制exact `VideoProbeReceiptPointer`与`VideoProvenanceReceiptPointer`成对存在，并在pure adjudication前持久化。Pointer必须canonical、content-addressed并共同绑定request/fetch/artifact/evaluation/profile identity，reader/recovery只strict reopen验证；2.9历史evidence-only state保持兼容但不得携带2.10 pointer。Registry 2.2 generated-video contract不变，remote/local证据链不得混合。Pre-generation `generated_video` Shot可携带唯一empty target role，但该role必须只允许`VIDEO`；它不注册asset，candidate activation仍须由existing committer替换为exact generated-video binding。 | Schema/reader写state、graph保存mutable video/evaluator lifecycle、empty target role用于非`generated_video` strategy或允许非VIDEO/multiple roles、用placeholder/fake MP4冒充pending target、2.8偷带2.9 pointer、2.9偷带2.10 pointer、2.10 evidenced state缺probe/provenance、接受symlink/non-content-addressed receipt bytes、local lane伪造Paid Gate/cost/remote egress、把schema phase当作第二writer。 | `python -m pytest -p no:cacheprovider tests/test_production_bootstrap.py tests/test_production_validation.py tests/test_production_models.py tests/test_production_registry.py tests/test_production_project.py tests/test_production_local_video_state.py tests/test_production_generated_video_e2e.py tests/test_quality_experience_capture.py -q` |
| P8 Video Provider Contract and Activation Lifecycle | `src/ai_video/production/video.py`、`video_contracts.py`、`_video_capability_fingerprint.py`、`video_compiler.py`、`seedance.py`、`seedance_capabilities.py`、`minimax_h3.py`、`minimax_hailuo.py`、`video_artifact.py`、`continuity_evaluator.py`、`video_candidate.py`、`video_generation.py`、`video_fake.py`、`_state_commit_video*.py` | Provider-neutral request/capability/profile resolution覆盖typed image/video/audio bindings、reference/edit/extend modes、exact/adaptive dimensions、exact/provider-selected/frame timing和MP4/MOV identity；legacy request/resolved hashes保持兼容。`output_recovery_strategy`与job/status `lookup_supported`保持独立并进入current capability/profile identity；historical缺field时以`None`严格重开且serializer/fingerprint省略`None`。New remote attempt只允许`DURABLE_FILE_ID`或`REQUERY_BY_EFFECT_ID`，缺失或one-shot strategy由pure compiler在`VideoGenerationService.start()`前typed拒绝且保持零attempt/Manifest/permit/Provider effect；Seedance/H3使用effect re-query，Hailuo使用durable file ID，Local T8保持local-specific `None`。Provider optional model/output echoes缺失不阻断fetch，冲突echo仍fail closed；artifact SHA/probe只由AI-VIDEO exact local bytes证明，`VideoProvenanceReceipt.model_id/profile_sha256`只表示requested/selected identity。Optional `execution_stack_hash`存在时必须进入request/resolved/activation-scope seals（schemas `/7`、`/8`、`/6`），缺失时历史payload与hash保持bit-for-bit。`request_input_hash`、`generation_id`、`resolved_generation_hash`、Gate external-effect identity与artifact SHA保持分离；committer独占request、submit linkage、status、held-FD fetch、measured validation、provenance、Project/Registry/P5 candidate与single-Manifest activation/recovery。Continuity-bound request在candidate validation时必须提供active QA policy-selected explicit evaluator/human evidence；缺失、stale、coverage不完整或P6判定非PASS时停在validation且不得activation。Fetch本身不等于activation。 | 用`lookup_supported=True`旁路one-shot output、process-local URL cache或raw signed URL persistence、Provider metadata覆盖local SHA/probe、把requested model/profile冒充Provider-observed actual execution、Provider-specific core fields、automatic Provider selection/fallback、第二writer/resolver/task ID、以output bytes充当desired identity、把仅fetch完成或continuity未通过的candidate当成durable registered/activated asset、recovery自动选择candidate、绕过P3 validation直接渲染。 | `python -m pytest -p no:cacheprovider tests/test_production_provider_neutral_adapters.py tests/test_production_video.py tests/test_production_seedance.py tests/test_production_minimax_h3.py tests/test_production_minimax_hailuo.py tests/test_production_generated_video_e2e.py tests/test_production_quality_gate_coordinator.py tests/test_video_candidate.py tests/test_video_generation.py tests/test_production_video_state_recovery.py tests/test_production_state_commit.py tests/test_production_state_recovery.py -q`；另运行`python -m scripts.architecture_gate check`。 |
| Provider-Neutral Generation Requirement | `src/ai_video/production/video_requirement.py`、`_video_intent_validation.py`、`_h3_prompt.py`、`_h3_prompt_zh.py`、`src/ai_video/production/generation_preflight/planner.py`、`src/ai_video/production/shot_router.py`、`src/ai_video/production/video_compiler.py` | `VideoPlanner`从current canonical Shot、typed intent/evidence与continuity唯一派生plan内嵌、hash-bound requirement；Planning只向Router交付verified projection。`/4` rich intent显式绑定performance、treatment、lighting、audio/music与单一camera motion/relation；I2VA/FL2VA必须携带exact conditioning，T2VA必须不携带conditioning。FL2VA原同尺度分支保持；显式不同尺度仅可由`_conditioning_scale_transition.py`验证typed前期可行性证据，绑定exact首尾ID/SHA、camera/space/timing hash、时长、真实anchor review与trajectory来源以及四项PASS，其他六项兼容性仍须True；缺失、未知、篡改、静止相机或proxy-only拒绝。此分支不提供媒体、模型服从或接点接受。Explicit `GenerationOperation.TEXT_TO_VIDEO`使用独立intent hash schema，仅允许无media reference且continuity为none/semantic的typed semantic request，Character/Scene context不变成fake asset evidence。`_h3_prompt.py`只把sealed facts机械编译为唯一H3 three-field grammar，语言只由sealed profile `prompt_language`决定（`en`→`h3-three-field-v1`字节不变，`zh`→`h3-three-field-zh-v1`，仅H3语法标识保留原形，不翻译作者字段）；完整historical `/1` T2VA可保留其缺省camera motion/relation并由versioned native compiler表达，字段不足则typed unsupported。Router继续独占exact Provider/profile/capability selection并输出prompt-free `ProviderBoundVideoRequest`；selected adapter compiler只做deterministic native expression，无法表达时返回typed unsupported且不改写requirement、不fallback。New lifecycle lineage使用request `/5`、resolved `/6`、activation scope `/4`，历史hash/reopen保持兼容。 | run-local prompt构造、T2V携带image/video/audio reference或conditioning、把semantic Character/Scene冒充media evidence、orchestration直接创建new provider-bound request、Router之外选择Provider/profile、adapter重创作Shot或降低requirement、adapter自行fallback、relation夹带第二camera motion、incompatible anchor仍进入effect、把neutral key-value或raw JSON字段直接作为H3 native prompt、改写英文H3字节或让zh profile回退英文、把offline compile映射声称为live/quality acceptance。 | `python -m pytest -p no:cacheprovider tests/test_production_video_requirement.py tests/test_production_video_intent_validation.py tests/test_production_h3_prompt.py tests/test_planning_video_planner.py tests/test_shot_readiness_gate.py tests/test_production_shot_router.py tests/test_production_video_fake.py tests/test_production_provider_neutral_adapters.py tests/test_production_video.py -q` |
| Shot Readiness Gate | `src/ai_video/production/generation_preflight/{readiness,readiness_models,projection,asset_readiness}.py`、`ai_video.quality_gates` 与 `ai_video.planning` 兼容入口、`src/ai_video/production/video_transition.py` causal policy | Planning verifier独占current v3 request/plan/embedded requirement的freshness projection；`ShotReadinessGate`独占pre-submit structural `READY/BLOCKED`与typed STOP；exact三项diagnostics固定为binding、eligibility、required assets。Rich continuity `/4`还必须通过versioned pairwise policy绑定previous/target exact Shot与intent identities、typed causal dimensions及合法ellipsis/reset/commercial semantics；diagnostics仍进入binding check，不新增第二Gate owner。Historical `video-planner/2`保持reopen兼容但new attempt必定STOP；READY只返回verified requirement projection，BLOCKED后handoff及downstream calls为零。 | Gate重建Planner/requirement truth、`plan_hint` handoff、v2 new-attempt conversion、用Shot顺序或prose替代causal reachability、coarse/fine transition双真相、Router/Provider/Manifest/Registry/committer/timeline/P6 ownership迁移、post-fetch quality verdict或把READY解释为generation/activation/quality acceptance。 | `python -m pytest -p no:cacheprovider tests/test_shot_readiness_gate.py tests/test_planning_video_planner.py tests/test_production_shot_router.py tests/test_production_video_requirement.py tests/test_production_video_intent_validation.py tests/test_production_video_transition.py tests/test_production_video.py tests/test_errors.py -q` |
| Shot Continuity Technical Core | `src/ai_video/production/video.py`、`video_artifact.py`、`continuity_evaluator.py`、`continuity_onnx_backend.py`、`local_continuity_reviewer.py`、`dependency.py`、`_state_commit_video*.py`、`_video_project_reader.py`、`minimax_hailuo.py`、`seedance.py` | Manifest 2.8保持terminal extraction/evidence compatibility；continuity-bound new attempt使用Manifest 2.10 intent-before-effect与evidence-before-candidate checkpoint，Manifest 2.9仅保持historical evidenced replay compatibility，exact retry/recovery不得重复evaluator side effect。Continuity request必须是exact terminal-frame I2V并绑定scene/character/camera/framing/light/color/motion/entrance-exit constraints；target MP4 activation前必须有exact complete evidence并由P6判定全部通过。P5只沿显式terminal asset input edge传播真实closure；general YOLOX/OSNet CUDA profile仅提供显式local technical capability，local factory只装配existing reviewer callable且不自动注册到generation path，未校准或unsupported dimensions仍fail closed并转human fallback。 | 临时抽帧绕过Registry/provenance、intent前运行evaluator、retry重复sampler/model/human fallback、resolve时删降continuity、T2V/prompt-only/remote fallback、用prompt/first-frame SHA/灰度活动冒充output continuity acceptance、第二timeline/renderer/writer、把CUDA technical smoke宣传为live media/quality acceptance。 | `python -m pytest -p no:cacheprovider tests/test_production_video.py tests/test_production_continuity_evaluator.py tests/test_production_continuity_onnx_backend.py tests/test_production_local_continuity_reviewer.py tests/test_production_generated_video_e2e.py tests/test_production_dependency.py tests/test_production_selective_rebuild.py tests/test_production_minimax_hailuo.py tests/test_production_seedance.py -q` |
| Shot Continuity P0 Preparation | `src/ai_video/production/video_execution_stack.py`、`execution_stack_materialization.py`、`shot_continuity_source_runtime.py`、`shot_continuity_source_qualification.py`、`shot_continuity_source_operator.py`、`video_compiler.py`、`shot_continuity_m0_caller.py`、`shot_continuity_m0_qualification.py`、`shot_continuity_m0_seed_reseal.py`、`shot_continuity_m0_fast_validation.py`、`shot_continuity_m0_policy.py`、`video_transition.py`、`image_import.py`、`_state_commit_p0_qualification.py`、`scripts/prepare_shot_continuity_endpoint_repair.py`、`workflows/qualification/**`、Manifest `2.11` pointer | P0只持久化 truthful automated-browser imports，或 exact `codex_imagegen_tool` PNG + human approval 的 non-browser import；endpoint repair必须从active creative bundle建立fresh root，只revision approved A3并保留A1/A2/A4 identities，不复制旧video attempt；receipt必须绑定exact source A2/A3 Shot revision/content hash/artifact path与endpoint asset ID/SHA，bootstrap与reopen保留并重验source Shot bytes，target不得位于source root内；source qualification profile必须exact绑定active repaired Shot的正整数revision，不得硬编码初始revision `1`。其余exact Project/Registry-bound candidate stacks、transition policies、real-Shot validation set、inventory/calibration/rubric/effect-budget/human-freeze inputs与limitations。Upstream source runtime以真实`Shot.shot_id`和既有唯一`approved_endpoint` role构造sealed四Shot CompositionSpec，通过canonical applied-evidence resolver与`ProductionStateCommitter.bootstrap_dependency_graph()`建立active graph后再升级Manifest；candidate必须同时reseal target Shot role与唯一Composition layer，使generated asset进入composition/renderer-source graph edges，并能仅从activated Project/Shot/Registry重建同一inputs/graph。candidate preparer必须绑定同一`ProductionDependencyInputs`，不得注入空graph或新增第二role/writer。Source transport必须同时验证self-reported deployment identity和实际`base_url`为profile固定literal loopback origin；source workflow全部required node schemas未exact seal时必须在runtime inspection、intent、permit、upload与submit前fail closed。qualification-only operator必须从exact profile document、active Project/Registry/graph pointers、source stack/compiler/workflow与A2/A3 bytes canonical hash派生sealed compilation projection，最终`VideoGenerationRequest`仍只由`video_compiler.py`唯一构造；generation actions只暴露`inspect/preflight/status/submit/poll/fetch`并在fetch后停于`validate`，Manifest 2.14 post-fetch closure另由显式`upgrade-manifest`与source-boundary `validate` action触发，不得自动串联。fresh guard必须拒绝dedicated bundle内任何既有video attempt，preflight必须以no-follow regular-file reads验证完整Production bundle hash前后相同并只输出source filename/hash/size summary，不得注册active Provider family或自动进入candidate/P6/activation。candidate可以由唯一committer逐个materialize，但qualification inputs必须只绑定当前materialized stack hashes，所有依赖identity的policy/validation/receipt必须同步reseal。materialized stack的exact profile（包含binding bytes）/compiler/workflow bytes必须content-addressed持久化，并在普通reopen与recovery中no-follow rehash；selected stack存在absent component时fail closed，targeted reopen只授权明确已materialized candidate。M0 preparation、materialization与caller必须显式选择`fast-v1`或`quality-v1`，selection绑定profile/stack/rubric/capability且不得默认、自动fallback或跨policy资格化；两条policy共享同一frozen M0 rubric，均只由requirement-level evidence聚合`PASS`/`FAIL`/`NOT_EVALUATED`，P6与human evidence owner不变。Fast固定独立literal `Hybrid`四锚点、sealed Turbo LoRA与4 steps；quality保留既有Stock20/no-LoRA 20-step compiler bytes。默认seed继续由exact closure content-addressed派生；显式`historical-materialized-m0-fixed-seed-v1`只允许跨Registry/P0 closure保留seed；显式`historical-materialized-m0-runtime-repair-fixed-seed-v1`只允许在同一historical materialized M0 lineage上替换exact一个`comfyui` runtime seal。两种fixed-seed mode都必须在materialization与pre-effect reopen证明exact historical prepared receipt、materialized M0 stack与profile source hash；prompt、components、workflow、geometry、sampling、T8/VHS runtime或额外runtime drift均fail closed。Runtime replacement必须由typed `ExecutionStackRuntimeReseal`绑定current M0 stack/source ComfyUI seal、CAS检查full inventory revision，且target seal必须从本次exact hashed profile source重开匹配；唯一materialization owner再在同一Manifest lock内原子reseal stack、runtime inventory、其余inputs、policies、validation set与prepared receipt，replay必须zero-write。显式`inventory-only-repair`只允许在stack已达target seal但inventory revision仍为旧值时补齐同一target revision，不得更换runtime seal。V1 pre-effect snapshot必须通过`required_materialized_candidates=("m0",)`重开、重验exact source hashes与frozen target/M1 absent/dependent evidence后才能交给后续caller；selected policy guard还必须把fresh snapshot的stack hash与durable resolved request直接比对。Generic service在preview前执行一次read-only guard，唯一committer在同一intent write lock内重新执行guard并紧接着持久化intent/permit；real-committer regression必须覆盖request→intent→unknown-outcome→zero-resubmit。exact replay zero-write，recovery重验完整selected closure，Project/Registry漂移清除pointer。Model-facing calibration必须固定 exact source geometry、`1344x768` canvas、32 multiple与`BHWC [1,768,1344,3]` normalized tensor。 | 把browser automation伪装为human import、保存signed URL或虚构backend/request ID、以artifact_id冒充`Shot.shot_id`、绑定不存在的`source_video` role、以自报identity掩盖non-loopback transport、source node schema未seal仍提交、operator或其他module成为第二`VideoGenerationRequest.create()` owner、从tests复制假lineage hash或绕过operator直连ComfyUI、输出preflight原始PNG bytes、只hash`state/`或follow symlink证明零写入、通过更换IDs重复submit、暴露endpoint/model/prompt/seed/retry/fallback override、fetch后自动candidate/P6/activation、generated Shot role已切换但Composition仍引用旧A3、注入空graph、以全`stale/blocked`丢弃已有Project/Registry applied truth、隐式crop/stretch、materialize含absent component的candidate、用全体materialized gate替代targeted candidate guard、M0 caller省略guard或绕过selected-policy guarded reopen直接进入intent/submit、隐式fast→quality fallback、fast PASS资格化quality capability、P0 receipt或preflight snapshot声明winner/PASS/P6/activation、未经typed runtime reseal任意改runtime、target runtime未绑定hashed profile source、把prompt/model/T8/VHS drift伪装为ComfyUI repair、runtime seal变化后保留stale inventory commit、第二writer/lifecycle、Project/Registry漂移后继续使用旧bundle。 | `python -m pytest -p no:cacheprovider tests/test_prepare_shot_continuity_endpoint_repair.py tests/test_shot_continuity_source_runtime.py tests/test_shot_continuity_source_qualification.py tests/test_shot_continuity_source_operator.py tests/test_video_candidate.py tests/test_production_video_transition.py tests/test_production_p0_qualification.py tests/test_shot_continuity_m0_materialization.py tests/test_shot_continuity_m0_validation.py tests/test_shot_continuity_m0_seed_reseal.py tests/test_shot_continuity_m0_caller.py tests/test_shot_continuity_m0_policy.py tests/test_shot_continuity_m0_fast_validation.py tests/test_shot_continuity_m0_policy_preparation.py tests/test_production_image_import.py tests/test_production_generated_video_e2e.py tests/test_production_state_recovery.py tests/test_production_video_state_recovery.py -q` |
| Qualification Source Boundary P6 | `src/ai_video/production/shot_continuity_source_review.py`、`shot_continuity_source_operator.py`、`_state_commit_video_source_boundary.py`、`_state_commit_video_candidate.py`、`_video_project_reader.py`、Manifest `2.14` state | Exact `approved_endpoint` source request因`continuity_binding=null`必须使用独立source-boundary checkpoint，不得合成binding或复用ordinary continuity evaluator。Operator generation flow仍在fetch后停于`validate`；另行显式`upgrade-manifest`与`validate`才可消费already-fetched exact MP4。Committer先持久化intent，再将decoded frame 0/terminal、RGB PSNR、BT.709-luma SSIM、P0 rubric `30 dB / 0.9`、exact A2/A3/stack/request/fetch、human continuity dimensions与pacing waiver封入evidence/receipt/probe/provenance。Canonical runtime profile authority来自request的sealed requirement/provider binding与historical P0 materialized stack/profile bytes；`intent.source_profile_content_hash`只保留qualification-profile audit identity，不单独授予acceptance authority。只有deterministic P6 `PASS`准备inactive candidate；`FAIL`/`NOT_EVALUATED`留在validate并可strict reopen/recovery，replay/recovery不重复evaluator/human effect，PASS不自动activation或M0。 | Fake `continuity_binding`、generic `validate_once()`绕过P6、把audit-only profile label当作canonical runtime authority、只凭SSIM/Harness/console text或裸“通过”签发PASS、rubric drift仍沿用旧阈值、intent crash后blind retry、FAIL后candidate、PASS后自动activation/M0、reader/adapter成为第二writer。 | `python -m pytest -p no:cacheprovider tests/test_shot_continuity_source_review.py tests/test_shot_continuity_source_operator.py tests/test_production_models.py tests/test_production_project.py tests/test_production_video_state_recovery.py -q` |
| Hard-Cut Continuity Technical Core | `src/ai_video/production/image.py`、`comfy_image.py`、`video.py`、`_video_continuity.py`、`video_dependency.py`、`_state_commit_image*.py`、`_state_commit_video.py`、`_image_project_reader.py`、additive hard-cut profile | C2 image request必须严格为`character + continuity_terminal`，terminal binding exact active source video/Shot/derived PNG/constraints；generated keyframe provenance使用真实graph IDs。P8 hard-cut binding必须精确绑定P7 keyframe request/output并保持历史hash omission semantics。P5只沿显式`terminal -> keyframe -> video` closure传播。 | 原地改写accepted profile、terminal伪装scene creative、audit-only terminal、terminal原样first-frame冒充hard cut、dangling graph hash、blanket stale、把C2 technical lineage冒充reference continuity quality acceptance。 | `python -m pytest -p no:cacheprovider tests/test_production_image.py tests/test_production_comfy_image.py tests/test_production_video.py tests/test_production_dependency.py tests/test_production_generated_video_e2e.py tests/test_production_state_commit.py tests/test_production_state_recovery.py -q` |
| Shot Router Runtime | `src/ai_video/production/shot_router.py`、`_shot_router_contracts.py`、`_shot_visual_resolver.py` | Pure resolver消费activated Shot的`exact_terminal`、`reference`、`semantic`、`none` continuity contract与verified neutral requirement：terminal分别只能作为first frame、reference或被排除；reference/semantic typed state必须先以sealed token进入activated Shot的既有continuity constraints，target Shot hash继续进入现有request/P5 truth。每个input asset绑定exact selected Registry revision；canonical角色/场景reference还必须绑定对应Character/Scene ID与content hash，最终投影的request binding保持唯一。Router独占Provider/profile/capability selection；routing与continuity mode正交，selected exact capability必须满足requirement，denial不fallback，semantic/audit hashes分离，provider-bound projection不含prompt。 | 以Provider分类替代continuity contract、Router 外部 ranking、sealed request fallback、Router state writer、P5/timeline复制、secret/budget/network调用、无Registry/Character/Scene provenance的canonical reference、把C2 derived-keyframe technical lineage冒充reference quality acceptance、重要角色降级裸T2V、接收plan或自行重建requirement。 | `python -m pytest -p no:cacheprovider tests/test_production_shot_router.py tests/test_production_video_requirement.py tests/test_planning_video_planner.py tests/test_production_video.py tests/test_production_dependency.py tests/test_production_selective_rebuild.py -q` |
| Local H3 Continuity Adapter | `src/ai_video/production/local_video.py`、`comfy_video.py`、`workflows/{templates,bindings,profiles}/minimax_h3_fl2va*` | Comfy-Org pinned official I2V workflow只作为reviewed upstream；derived API workflow/profile seal upstream、ComfyUI commit、四组件、node inventory、binding与output bounds。H3 capability必须公开profile的exact width/height range与dimension multiple，使Router在selection前拒绝Provider无法resolve的geometry；workflow/profile/binding changes同时路由workflow与video-provider gates。Adapter只接受profile列出的literal loopback origin，exact terminal PNG进入`first_frame`，`last_frame`只在request显式存在时进入节点图；local submit使用独立one-use durable permit并复用唯一committer activation/recovery。 | raw smoke JSON直接升级production、UI/demo/LoRA/turbo metadata、remote refiner/cloud fallback、能力声明宽于sealed profile、静默增删`last_frame`、混用`fl2va`/`ref2va`、伪造Paid Gate、profile hash变更后不reseal。 | `python -m pytest -p no:cacheprovider tests/test_production_comfy_video.py tests/test_production_local_video_state.py tests/test_production_video.py tests/test_production_generated_video_e2e.py -q` |
| Local T8 H3 Provider Family | `src/ai_video/production/local_video.py`、`video_generation.py`、`comfy_t8_video.py`、`comfy_t8_turbo_video.py`、`comfy_t8_native_turbo_profile.py`、`comfy_t8_native_turbo_video.py`、`local_h3_provider_family.py`、`workflows/{templates,bindings,profiles}/minimax_h3_t8_*` | 单一identity `comfy-local-h3-t8`的production snapshot以exact identity同时公开Quality v1、hybrid Turbo v1和四个独立T8-native Turbo V2 T2VA/I2VA/FL2VA/Ref2VA child；旧variant、provider与two-child family fingerprint保持bit-for-bit，six-child snapshot固定为`d3b8e5cc31570763aae6f7454ca794737634c345ec3ea6bbbcaadc36196381dd`。Quality v1与hybrid Turbo v1的T2VA request必须使用compiler version `3`和`h3-three-field-v1` native prompt；完整 `/1` 与 `/4` requirement均只由`_h3_prompt.py`机械表达。`/1`只投影current-Shot action、performance、motion、camera、lighting与audio，禁止把global Story/Scene bookkeeping、future beats、identity IDs、abstract objectives、neutral key-value或JSON字段传入workflow；无对白mode只发射authored ambience/physical foley，任何待发射字段中的`speech`、`dialogue`、`narration`、`voice(s)`或H3 dialogue tag均按exact field path typed fail closed。dialogue的canonical BCP-47 core `language`必须sealed，extension/private-use不进入该contract，H3当前只把`zh-*`与`en-*`机械映射为native language tag，历史缺失或其他未支持language均typed fail closed且不得字符猜测。旧compiler version `1`/`2`与字段不足的intent同样typed fail closed。V2 compiler `/2` 对完整 `/4` requirement复用唯一 `_h3_prompt.py` 生成hash-bound `h3-three-field-v1` prompt，无法表达的字段仍typed fail closed；历史 `/1` 路径和profile/capability identity保持兼容。`/4` dialogue同样要求已sealed的中文/英文language并输出native `<d>` tag，不猜测缺失language。 `/4` 的唯一对白块位于 `integrated_multimodal_description`，`overall_soundscape` 只投影环境声与foley；不得把声景字段当作对白owner。`/4` 白话对白块放在`[Shot 1]`之后、视觉描述之前；单一说话人机械映射为native模板的`Speaker 1 (S1)`并保留canonical speaker ID作为identity描述，再表达已sealed的speaker位置、performance/response direction、时间窗及lip-sync，再发射唯一原文tag（language tag后使用一个分隔空格，原文bytes不变）；禁声只限定marked dialogue之外，不更改旧`/1`字节。V2统一adapter固定non-pruned mode-compatible model、official-source/pinned-converter/exact-header-audited LoRA、exactly one `MiniMaxH3DualClockSamplerT8`、4 steps、`dual_clock_euler/native_flow`、`1344x768`、124 frames、24fps、native audio与CRF 17；通用fingerprinted role/group cardinality由`video_contracts.py`定义、Router selection与resolved request共同验证。四条V2 lane均有独立loopback technical proof并为profile-level `live-ready`；Ref2VA dynamic references必须使用T8/ComfyUI autogrow keys（例如`ref_images.ref_image_0`），且`ref_video_audios`仍不连接。任何profile未达`live-ready`时preflight必须在permit、upload与prompt effect前fail closed。Family仍只做exact dispatch且不保存lifecycle state；selected child复用唯一committer lifecycle，成功输出必须唯一选择`*-audio.mp4`。 Additive Ref2VA `17s-v3` 通过独立 schema 3/profile v3 identity 一次采样413帧，同源AV output trim输出408帧/24fps；默认six-child snapshot和V2 bytes不变。新V3显式development选择的`live-ready`仅表示sealed loopback preflight可执行，不属于默认production snapshot或模型质量qualification；其首次长时长technical proof与声线质量仍须有界实测，不能由capability声明验收。 | 覆盖或重封既有v1、把blocked/offline child加入production snapshot、family ranking或sealed Router fallback、T8私有neutral fields或raw JSON prompt、将future Story/Scene beat或opaque identity ID泄漏进current-Shot prompt、从dialogue字符集猜language、pruned V2 base、Larry sampler与native sampler双owner、裸`ref_image_1`/错误ordinal key、`ref_video_audios`隐式关联、remote endpoint/credential、第二lifecycle、接受video-only output、把technical acceptance声称为主观media quality或P6 Final Acceptance。 | `python -m pytest -p no:cacheprovider tests/test_production_comfy_t8_video.py tests/test_production_comfy_t8_turbo_video.py tests/test_production_comfy_t8_native_turbo_video.py tests/test_production_comfy_t8_native_long_video.py tests/test_production_local_h3_provider_family.py tests/test_production_provider_neutral_adapters.py tests/test_production_shot_router.py tests/test_production_video.py tests/test_production_local_video_state.py -q` |
| P8 MiniMax Adapters | `src/ai_video/production/minimax_h3.py`、`minimax_hailuo.py` | Concrete adapters保持显式、可删除且不反向污染P8 core；固定capability/profile只接受exact compatible request；raw credential不进入model/receipt/repr，API transport禁redirect，结果GET允许CDN redirect；Gate permit紧邻唯一submit消费，poll/fetch绑定同一task，signed result URL不持久化。三条Hailuo任务已有真实succeeded/fetched MP4 evidence；H3 live到达真实API但因余额不足返回`402 / code 1008`，所以H3仍只有offline acceptance。 | 注册为default/fallback、绕过Paid Provider Gate或committer、自动降级model/profile、泄露secret/signed URL、认证API redirect following、unknown submit后blind retry、把H3余额失败宣传为live success，或用既有live evidence授权新调用。 | `python -m pytest -p no:cacheprovider tests/test_production_minimax_h3.py tests/test_production_minimax_hailuo.py tests/test_production_video.py tests/test_production_video_state_recovery.py tests/test_production_paid_provider.py tests/test_production_paid_provider_state.py tests/test_production_paid_provider_e2e.py tests/test_production_state_commit.py tests/test_production_state_recovery.py -q` |
| P8 Seedance Cloud Adapter | `src/ai_video/production/seedance.py`、`seedance_asset.py`、`seedance_capabilities.py`、`seedance_reference_duration.py`、`seedance_profile.py`、`remote_media.py` | 2026-08-19 official matrix的七个current/legacy-callable Model IDs必须完整且不可由injected profile扩张或漏mode；Endpoint binding、expected response Model ID、output container和same-task identity进入durable evidence。credential默认绑定injected `ARK_API_KEY` reference；用户明确指定其他exact private source时可显式注入对应`SecretReference`，paid preview必须完全一致，不自动搜索或fallback；permit紧邻唯一POST消费，无POST retry；poll/fetch精确绑定task/model，redirect/cross-origin/oversize/MIME/ISO-BMFF brand均fail closed。Payload始终显式绑定`generate_audio`，但省略false/default/MP4/zero-valued optional defaults。Input materialization有两条显式lane：already-materialized Ark identity继续要求sealed、human-observed `Active` receipt并导出`asset://`；同一Seedance Provider刚生成并exact-fetch的普通video可由durable `RemoteMediaMaterializationReceipt`绑定task/model、opaque file identity、URL hash/origin与exact MP4 hash/bytes/MIME，再由`VideoGenerationService.refresh_remote_reference_lease_once()`验证attempt仍是Manifest exact active source、重开exact evidence并签发process-local one-use refresh permit；当exact active source request使用`nominal_seconds`时，permit与lease还绑定该nominal milliseconds，remote R2V binding必须使用该sealed nominal值并继续绑定同一exact bytes/materialization，物理duration仍由active artifact/probe独占。Seedance helper只有消费该permit后才能重新query同一locator、完整GET验证同一bytes并签发最长5分钟的in-memory `SeedanceRemoteReferenceLease`导出HTTPS `reference_video`。完整signed URL不得进入Manifest、receipt、repr或log；lease过期、locator轮换、bytes变化、identity不匹配或nominal proof不匹配都必须在新POST和permit消费前停止，且不得静默fallback到I2V。local Registry ID仍不能伪装成`asset://`或URL。2026-10-09用户明确授权修订：`synthetic_photorealistic_person`允许经现有inline lane提交，但必须保留human attestation、mode-specific permitted use、exact来源/Registry/bytes与task/preview绑定；这不证明Ark接受，真人/受保护身份仍拒绝。2026-08-29/30 Mini remote-output live chain已用exact-active Shot 1 refresh同一locator并复核同一bytes，随后唯一一次`VIDEO_EXTEND` POST直接消费HTTPS `reference_video`，Shot 2 fetched、Per-Shot Gate PASS并activation；该证据证明live chaining与本次技术/视觉Gate，不外推其他模型、billing价目正确性、P6或Final Acceptance。 | 接受retired/marketing alias、profile扩张官方能力、fallback到MiniMax keys、把local asset ID拼成`asset://`/URL、无exact bytes evidence导入remote reference、持久化raw signed URL、用nominal值覆盖exact measured artifact/probe duration、绕过Service从未activated或stale source签lease、公开或可重复mint refresh/lease authority、过期lease继续submit、locator轮换后只信host/HEAD或不重验bytes、把provider-output lease泛化成未经egress gate的local H3/T8 uploader、无来源证据或human attestation提交写实虚构人物、unknown submit后blind retry、把diagnostic或单次live R2V证据外推为其他模型、P6、Final Acceptance或Provider-wide quality。 | `python -m pytest -p no:cacheprovider tests/test_production_seedance.py tests/test_production_video.py tests/test_video_generation.py tests/test_production_paid_provider.py tests/test_production_paid_provider_state.py tests/test_production_video_state_recovery.py tests/test_production_state_recovery.py -q` |
| Base AI Comic E2E | `tests/test_production_base_ai_comic_e2e.py`、P3-P7 owners | No-Video-Provider path 必须沿唯一 committer/resolver/timeline/review control path完成 durable reopen、exact repair 与 zero-side-effect replay；repair不得 regenerate unaffected P7/voice/caption assets。 | 新 production coordinator、第二 writer/resolver、隐式 Video Provider、用 E2E acceptance 推导 paid/live authorization。 | `python -m pytest -p no:cacheprovider tests/test_production_base_ai_comic_e2e.py -q && python -m scripts.architecture_gate check` |

HyperFrames 的 `browser_gpu_mode` 可在构造 adapter 与唯一 isolated runner 时显式选择 `hardware` 或 `software`，两者必须由相同 controlled environment 精确绑定；默认None维持原环境字节。只透传固定枚举到已安装renderer支持的 `PRODUCER_BROWSER_GPU_MODE`，拒绝未知值与环境错配；不改变renderer/version、argv白名单、网络隔离、lint/check/output验证或activation规则，不自动切换后端或降级检查。


### Ecommerce Commercial Failure Projection

`ecommerce_generation_bridge.py` 只读投影原始 `GeneratedCommercialShotEvidence`，保留其
content hash、exact fetched MP4、request、evaluation-time `QaPolicyPointer`、evaluator、verdict 和 rationale；
`_state_commit_generation_feedback.py` 与 `_generation_feedback_reader.py` 在写入和重开时
共同验证该投影，历史 source 由原始 pointer 重开，已激活的商业 PASS 由原始 intent 的
policy hash 重开 canonical QA artifact，不误用后来激活的 policy；新商业 checkpoint 还保留
evaluation-time `QaPolicyPointer` 并在重开时校验原始 policy 文件 SHA，旧 checkpoint 保持 content-hash 读取兼容。
required findings 混合 `FAIL` / `NOT_EVALUATED` 时先补同一媒体证据，补证不得清除已知 `FAIL`，缺口消失后才可进入媒体修复。
只有 submit 前已封存的 generation QA 含对应 raw-generation criterion、
proof 和 evaluator authority，且 compiled request 真正表达批准的 Shot intent，商业 `FAIL`
才可进入既有 `GenerationFeedback` / Router。唯一拒绝写入仍由
`ProductionStateCommitter.reject_video_generation()` 完成；`ecommerce_job_repair.py`
要求完整 `/1` rejection、同一原始商业证据、匹配的 diagnosis / intervention 与新 attempt
identity。未映射商业要求、晚改 QA、伪造技术 `FAIL`、caller 手添 evidence hash 或
`abandon_video_generation()` 均不得授权新 submit；缺少映射、selected QA drift 或已 abandonment
时 Job 明确阻断，而不是投影不可执行的媒体修复。Focused verification：
`python -m pytest -p no:cacheprovider tests/test_production_ecommerce_job_e2e.py
tests/test_production_ecommerce_job.py tests/test_generation_feedback.py
tests/test_generation_evaluation.py tests/test_generation_quality_rejection.py
tests/test_production_project.py -q`。

### Seedance Local Non-Identity Video Materialization

`seedance_mixed_reference.py`补充已上传视频的exact HTTPS GET校验与短期内存引用，可与
`seedance_asset.py`已有human-attested inline图片组合；图片支持PNG/JPEG且不重编码。
组合沿用同一完整request/paid-preview seal、Registry与permit，不伪造`asset://`入库。
视频必须匹配本地bytes、Registry、明确origin和有效期；不上传、不重试、不保存signed URL。
Standalone synthetic图片入口仍拒绝media；只有mixed resolver可传入已核验的exact media set，
全量egress必须与paid preview一致。该能力不证明平台接受或模型质量。

同一mixed resolver可组合原始WAV/MP3参考：`verify_reference_audio`验证human授权、文件签名、
exact Registry SHA/size/MIME及已测duration后封存原bytes，以inline Base64提交，不转码或网页上传。
音频必须进入完整request/preview/permit绑定，独立图片入口仍拒绝未核验media。

`seedance_native_prompt.py`提供显式原文绑定：只适用exact provider-bound request hash，
正文hash必须一致，现有意图验证与recipe expression覆盖检查继续执行；不从画布标题猜引用、
不覆盖角色/场景/输出参数。Source evidence hash由实际输入审查核对，不构成模型复刻保证。
原文binding允许最多65536字符，这是本地有界防护而非上游支持保证；request总bytes限制仍执行。
显式 `source_preservation=true` 才选择 standalone T2V/R2V 或单首帧 I2V 原文入口：I2V仅接受
一个 `FIRST_FRAME` asset/semantic role，不接受多锚或 continuity conditioning。prompt 必须与已批准
`Shot.intent`、canonical action progression 和 source text SHA 完全一致。缺少原文未指定的
丰富意图保持缺失，沿既有非 v4 requirement 编译；不得伪造 fixed camera/lighting/performance。
v4、conditioned/typed-hash continuity 与 separate voice 不适用此入口。时长及原生音频 controls
必须匹配 bound output；其余非默认意图仍由同一 recipe expression checks 拒绝未表达字段。
这不构成原文模型效果保证，也不绕过 execution binding、paid/egress/permit 或媒体 Gate。

`src/ai_video/production/seedance_local_video.py` 独占本地普通或合成非身份视频到
Seedance `reference_video` 的受控 HTTPS materialization seam。Exact preview 必须绑定
source Registry revision/SHA/size/MP4 metadata、目标 Provider/model/request hash、对象存储
account/bucket/object identity、credential reference、HTTPS origins 与 `task_transient`
retention；human actor 只授权 upload/cloud egress，不是人物身份或 liveness attestation。
One-use permit 在 PUT 前消费；Volcengine TOS response 必须返回 ETag 与 version ID，随后
GET readback 完整传输后重验 SHA/size/实际 ISO-BMFF，不依赖响应 MIME 标注。Durable receipt 只保存 URL/ETag hash，
raw presigned locator 只存在于最多五分钟的 process-local lease；Provider 在 resolve 与 paid
submit 前都重验 exact request binding 和 lease freshness。该 seam 不创建 Ark person asset，
也不调用人物 liveness/trusted-person path。

禁止 anonymous temporary host 上传、PUT redirect、raw URL/secret persistence、未做 exact readback；GET 下载允许正常 CDN redirect。
把普通素材冒充人物授权、跨 request/model 复用、upload outcome unknown 后 blind retry，或将
offline fake-transport PASS 宣称为 live Provider/媒体质量验收。当前没有 storage presigner、
credential discovery 或 second lifecycle writer；调用方仍须经 existing Paid Provider Gate。
Focused verification：`python -m pytest -p no:cacheprovider tests/test_production_seedance.py
tests/test_production_seedance_local_video.py -q`。

## Quality Gate Architecture Boundary

Quality architecture 采用 **Universal Production QA + Domain-Specific Acceptance Gate**。当前 generic `QaLayer` 是既有 P6 lifecycle envelope，不是跨 Ecommerce、Drama 与 market outcome 的完整 taxonomy；不得通过改名或复用 `STRATEGY` / `SEMANTIC` 建立第二套 business acceptance。

| Truth Plane | Primary Owner | Invariants | Forbidden Alternate Path | Focused Verification |
| --- | --- | --- | --- | --- |
| Universal hard validation | Existing Registry、media/candidate validators、`ResolvedTimeline`、composition/render、audio/caption owners | artifact bytes/provenance、decode/container/codec/geometry/fps/duration、frame/sample timing、source trim、render/composition identity与structural audio/caption correctness始终由现有Runtime owner验证。 | Domain Skill重复实现media/timeline/renderer truth，或用Domain PASS绕过hard fail。 | 对应Production surface tests；本boundary slice另运行`tests/test_production_review.py`与Base E2E。 |
| Caption final-media quality review | `caption_quality_contracts.py` owns the typed policy/context/finding payload；`caption_quality.py` owns exact context derivation and deterministic six-group adjudication；`_caption_quality_p6.py` is the only private adapter into the existing committer-owned P6 lifecycle | Caption-aware artifacts use additive `2.1`; Manifest `2.15` is the first container allowed to carry `CAPTION` state/pointers. A current outcome must strict-reopen exact track/cue/audio/style/timeline/render/policy/request/evidence identities and recompute the stored verdict. New Universal profile v2 with captions requires `AUDIO_CAPTION_BINDING`, `LAYOUT`, `CAPTION`, and a matching caption policy before effects. | Analyzer self-reported aggregate PASS、legacy `LAYOUT.caption_overflow_tolerance_milli` as a second caption owner、external Gate 1 callback returning CAPTION PASS、reader migration、blind retry/remint、or trusting the receipt envelope without reopening request/evidence. | `python -m pytest -p no:cacheprovider tests/test_production_caption_quality.py tests/test_production_quality_gate_coordinator.py tests/test_production_project.py tests/test_production_state_commit.py tests/test_production_ecommerce_post_media_e2e.py tests/test_production_base_ai_comic_e2e.py -q` |
| Explicit Gate 1 orchestration | `src/ai_video/production/quality_gate_coordinator.py`只拥有preselected Universal profile/context/policy coverage与one-shot调用顺序；hard validator与P6 lifecycle owner保持不变 | caller必须显式调用；任何effect前strict reopen exact profile/context/policy；hard checks先于required review layers，任一`FAIL`、`NOT_EVALUATED`、stale或unknown outcome立即STOP且不retry。Captioned v2 profile的`CAPTION` branch只消费canonical caller注入的private strict-reopen outcome。PASS只产生in-memory `eligible_for_domain_gate=true`，不持久化P6、Manifest或Final Acceptance。 | background/watch trigger、profile fallback、external review callback伪造CAPTION PASS、第二validator/P6 writer、自动repair/activation/Final Acceptance，或在typed Domain seam不存在时执行Gate 2。 | `python -m pytest -p no:cacheprovider tests/test_production_quality_gate_coordinator.py tests/test_production_review.py -q` |
| Ecommerce whole-ad Gate 2 closure | `src/ai_video/production/ecommerce_quality_gate.py`拥有exact-target Gate 2 validation/evidence construction；`_ecommerce_quality_gate_p6.py`只提供private existing-P6 adapter；`src/ai_video/production/ecommerce_ad_coordinator.py::run_ecommerce_ad_production()`拥有唯一public canonical Shot → render activation → private final-media closure ordering；durable write与Final Acceptance仍只属于`ProductionStateCommitter` | Production result必须先完成sequential Shot barrier，再调用preselected canonical render activator，然后从committer唯一root重新打开active render及其exact timeline、从real `VideoGenerationService`重新打开ordered activated Shot checkpoints，并在内部执行Gate 1；caller不得注入project root、timeline或Gate 1 result。Gate 2随后绑定sealed handoff、Shot request/evidence/asset hashes、exact `CompositionSpec` / `ResolvedTimeline`、active output SHA-256、QA policy与durable semantic `ReviewRequest`。只有existing P6 transaction记录Gate 2 PASS且全部current required receipts为PASS才可返回production `complete=true`；任一post-gate media mutation/rerender产生new acceptance target并使旧receipt失效。 | 任意file path/manual MP4直接进入P6、把Shot-only `run_ecommerce_ad_generation()` return当deliverable、caller构造Shot/Gate 1 PASS、只有domain findings而无exact target envelope、Gate 2自写Manifest/receipt、background自动accept、禁止FFmpeg而不检查evidence freshness。 | `python -m pytest -p no:cacheprovider tests/test_production_ecommerce_quality_gate.py tests/test_production_ecommerce_post_media_e2e.py tests/test_production_review.py tests/test_production_ecommerce_ad_coordinator.py -q` |
| Universal and shared policy-driven review | `src/ai_video/production/review.py`、caption/continuity evidence contracts、`ProductionStateCommitter` P6 lifecycle | `TECHNICAL`检查black/silence/clipping/required-motion freeze/frame diversity；historical policy `LAYOUT` retains caption overflow, while caption-aware `2.1` LAYOUT only owns safe-area/collision/transition and `CAPTION` owns six-group final-media caption evidence；`STRATEGY`只表示reported visual-strategy result；`SEMANTIC`是policy-selected evaluator/human evidence envelope；`FINAL_ACCEPTANCE`只由committer汇总exact fresh required receipts。 | Analyzer/model自报Production verdict、Domain owner写Manifest/receipt、aggregate score抵消required `FAIL` / `NOT_EVALUATED`、dual caption thresholds、Final Acceptance隐式激活candidate。 | `python -m pytest -p no:cacheprovider tests/test_production_review.py tests/test_production_caption_quality.py tests/test_production_base_ai_comic_e2e.py -q` |
| Domain authoring and media acceptance | Ecommerce authoring由`.agents/skills/ecommerce-ad-workflow/`拥有；Ecommerce post-media Runtime由上方Gate 2 seam拥有；Drama Development authoring/rubric与exact HUMAN evidence contract由accepted `docs/superpowers/specs/2026-08-28-ai-video-drama-authoring-and-acceptance.md`拥有 | `AdQCReport.ready`只表示Ecommerce authoring readiness；`AdCreativeReviewReport.is_ready`只表示sealed handoff integrity且`production_verdict=None`。Ecommerce media evidence必须进入existing P6 exact-target binding；Production physical/perceptual continuity与Drama motivation/causality/emotional/payoff continuity保持不同owner；Drama typed Runtime Gate 2/P6 seam仍未实现。 | Skill或Drama Development artifact写Manifest、创建`ReviewReceipt`/`FinalAcceptanceReceipt`、把Base AI Comic或Ecommerce closure称为Drama acceptance、用physical continuity替代narrative continuity。 | `python -m pytest -p no:cacheprovider tests/test_ecommerce_ad_workflow_skill.py tests/test_production_ad_creative.py tests/test_production_ecommerce_quality_gate.py tests/test_shot_readiness_gate.py -q` |
| Market performance | Future separately approved analytics/empirical feedback owner；当前不存在Production acceptance owner | CTR、CVR、CPA、ROAS、hold rate、retention、completion等只属于outcome evidence；不得从authoring、P6或Final Acceptance预测。 | 跨domain `Quality Score`、`Ad QC PASS -> predicts ROAS`、`Drama QC PASS -> predicts audience success`。 | 当前无Runtime implementation；任何future seam须独立spec/plan、真实校准数据与authorization。 |

Drama M6-D Shot 01 的versioned source-binding读取由run-local
`runs/drama-m6-d-key-at-the-waiting-room-20260829-v1/shot01_authoring_source_binding_v3.py`独占。
它是Development authoring loader，不是新的Product subsystem：显式选择v3 metadata acceptance，严格重开Git/working
bytes，保留v1 semantic parent与v2 timing repair；仅将已接受的graph transition组合到source-binding view，复用原完整
source-binding校验、Planner/Router/compiler与current lineage validator。禁止latest/fallback、历史driver globals
patch、修改旧accepted bytes、手写VideoGenerationRequest或任何Production/Provider effect。
Focused verification：`python -m pytest -p no:cacheprovider tests/test_drama_shot01_authoring_source_binding.py -q`，
Harness check owner为`drama_authoring_source_binding_tests`；实际当前run的pure reopen另以exact sidecar记录，不能代替media Gate。

`ShotReadinessGate.READY`只证明pre-submit structural binding/eligibility/assets；它不证明post-media quality、P6、activation或Final Acceptance。Base AI Comic E2E当前证明exact selected policy（`LAYOUT + CAPTION`）下的durable closure，不证明完整Drama semantic acceptance或human perceptual caption quality。Independent Format Gate暂缓：现有`DeliveryProfile`、`CompositionSpec`、`ResolvedTimeline`和policy继续拥有format/timing/layout约束，除非未来出现重复且不可由这些owner表达的stable requirements。

### Shot Continuity M0 Live Qualification

- Primary owner：`shot_continuity_m0_operator.py`只编排显式`quality-v1` lifecycle；`shot_continuity_m0_caller.py`独占full pre-effect/permit-inner guard；`shot_continuity_m0_runtime.py`独占local checkout与model-byte closure；`shot_continuity_m0_qualification.py`在已seal的compiler bytes内独占seed mode/shape，`shot_continuity_m0_seed_reseal.py`独占historical fixed-seed与single-ComfyUI-runtime-repair proof；`shot_continuity_motion_tail.py`只保留historical full-source receipt compatibility，`shot_continuity_terminal_motion_tail.py`独占frame-exact terminal-window materialization与receipt，`shot_continuity_m0_motion_tail.py`独占current M0 shortest-window acceptance；`shot_continuity_m0_feasibility.py`独占exact-bound human endpoint decision/approval；durable write仍只属于`ProductionStateCommitter`。
- Invariants：M0只接受exact one-submit `attempt/generation/output/policy/stack/profile` approval，且在initial preflight与intent lock内重新打开并逐字段对比current request、active Project/Registry、四锚点和accepted upstream P6。Runtime必须验证sealed inventory对应的clean ComfyUI/T8/VHS checkouts与exact model bytes。Current `official_2_to_15s` M0 reference必须是24fps、48 frames、2000ms且终止于source terminal frame；selected-window motion analyzer、完整decoded frame sequence与terminal frame必须通过held no-follow descriptors绑定exact source/tool/derived bytes。Operator `preflight`必须走caller full guard，不得只运行Provider input check。
- Forbidden alternate path：将historical full-source receipt用于current M0、由caller自报reference duration bounds、pathname hash后重新打开source或ffmpeg、允许dirty或untracked runtime code、用两个孤立闪变冒充continuous motion、仅比较approval hash、provider-only preflight、retry/fallback/M1/activation、把technical/Harness PASS当P6或human quality acceptance。
- Focused verification：`python -m pytest -p no:cacheprovider tests/test_shot_continuity_motion_tail.py tests/test_shot_continuity_terminal_motion_tail.py tests/test_shot_continuity_m0_materialization.py tests/test_shot_continuity_m0_seed_reseal.py tests/test_shot_continuity_m0_feasibility.py tests/test_shot_continuity_m0_operator.py tests/test_shot_continuity_m0_reprepare.py tests/test_shot_continuity_m0_caller.py tests/test_video_compiler_c4_qualification.py -q`。

## Canonical API Entry Points

### Shot Reference Planning

摄影参考沿用 `GenerationIntent.reference_planning.camera_references` 与 `selections`。[`shot_camera_reference.py`](../src/ai_video/production/shot_camera_reference.py) 只核对参考本身的几何信息，`reference_strategy.py` 和现有 compiler 核对绑定、职责和文字。Canvas 依据剪辑顺序报告相邻机位的轴侧。素材身份、原生控制和成片 QA 各归原 owner。字段与采样方式见 [Shot Camera References](shot-reference-planning.md#shot-camera-references)。

[自动准备资产](asset-preparation.md)由 `scripts/asset_prepare.py` 读取本地原图或渲染证据。同工程图库可提供缺失的素材，`scripts/asset_edition_candidates.py` 复用既有选版索引与原图读取器，仅从当前镜头固定版本和造型提取候选。准备结果只供下游规划。`asset_view_selection.py` 仅建议镜头内的选片，角色、归属、版本和批准仍由原流程决定。`asset_sequence.py` 按 Canvas 剪辑顺序检查已声明状态、交接测量和声音身份。预检与创作入口还会传入素材表核对显式音频引用。生成前沿既有 Planner、Router 和创作核对入口处理单镜冲突。

主体外观的[视角覆盖](shot-reference-planning.md#subject-view-coverage)由 [`subject_view_coverage.py`](../src/ai_video/production/subject_view_coverage.py) 按分段同步的相机与主体包围盒估算。面标签和摘要随 `selections[].subject_view` 封存。Canvas 读取本镜 Registry 引用，`reference_strategy.py` 核对选片和编译职责。缺面、声明轨迹无法计算或选中图片摘要不符会阻断。旧镜头未声明主体轨迹时保留原执行语义。几何估计不负责图像识别、时间线或成片验收。

`GenerationIntent.reference_planning` 是 Director 的可选组合语义声明；`reference_planning_contracts.py` 定义其事件/职责契约，`reference_planning.py::plan_shot_references()` 派生参考需求、关键状态及风险。`production/generation_preflight/reference_planning.py` 仅在既有 Planner/asset-readiness seam 精选已验证素材，影响 mode、outcome 和 neutral requirement；`reference_strategy.py` 为既有 Router/compiler 提供语义能力检查及基于 QA diagnosis 的修正建议。Canvas preflight 与 prepared-generation report 消费同一派生报告，详情见 [Shot Reference Planning](shot-reference-planning.md)。

禁止按固定秒数计算图片量、把持久资产计入时间密度、把规划图数或 Provider 上限当上传数量、把普通 reference 当精确时间控制、以静态图替代连续运动约束、自动拆分声明为 continuous 的 Shot，或另建 capability Registry/timeline/committer。未知或未支持的控制、缺少 required reference、素材职责冲突均显式阻断；QA 建议不授权重试或改变已验收项。缺省字段省略保留历史封存语义，旧输入重开只得到 advisory 规划，不追溯改写历史请求。

`production/reference_authoring.py` 在 `GenerationDecisionExecutionBinding.create` fresh creation 时、既有表演／commercial／Seedance 表达检查之后执行（`GenerationFeedbackOrchestrator.prepare` 经此创建，供给当前 Project）：新生成须有 `reference_planning`；运动机位须有 `composition` event（有 `primary_camera_motion` 时以其非 locked 判断；v1–v3 无该字段时，`camera_intent.movement` 除精确 `unspecified`／`locked`／`locked-off` 外均按运动处理）；导演证据按领域分开：剧情须有 `director_coverage={coverage_hash, unit_id}`，执行绑定缺少当前 Project 时 fail closed；以 Project 或当前目标 Shot 自己的 provenance 中 content-addressed authoring input 重开 bytes，经 `production/director_coverage.py` 结构校验并核对 unit；电商以 commercial binding 的 `ad_creative_plan_hash` 绑定 AdCreativePlan，由既有 commercial owners 核对，不接受剧情 coverage。剧情另须 `preview_approval={approval_hash}` 绑定封存的用户预览认可（`production/preview_approval.py` 结构校验，须同一 coverage 与 unit）；所有领域的 Shot `character_ids`（仅明确 `offscreen` 且有 `offscreen_reason` 者例外）及 `visibility=visible` 的表演者须在 `identity_continuity.character_ids` 中、有其 required identity anchor，或在 `identity_waivers` 显式写 `{character_id, reason}`；豁免不重复、不与 identity_continuity 矛盾，所有领域的豁免均须供给 Project，并在 sealed preview payload `identity_waivers` 中逐人获认可。已有身份延续不能被 preferred anchor 降级。`director_coverage.py` 是 Director coverage 结构校验的唯一实现，open-video 脚本只薄封装并加作者检查；Product Runtime 不认 Skill 身份。剧情执行绑定强制 `source_project`，并逐项核对最终 resolved request 的 `image_bindings`／`media_bindings.asset_sha256` 属于已认可 preview SHA 集合（含首尾帧）；没有 target_shot 的轻量 authoring caller 只检查 visible 声明，真实执行绑定使用 typed requirement（边界见 [参考规划](shot-reference-planning.md#reference-package-before-preview-2026-10-30)）。门禁只证明声明存在与证据一致，不判断镜头类型、参考数量、白模取舍或运镜意图优劣，也不自动补字段。资格试验链（`_QualificationExecutionBinding`）不经此门禁，其产物不得作为作品镜头交付（advisory，暂无 Harness 检查）。检查归 `reference_planning_tests`、`open_video_skill_tests`、`product_runtime_skill_boundary_tests` 与现有 Planner/Router/compiler/feedback suites；不证明真实模型服从或媒体质量。

### Existing Canonical Entries

本节只约束容易混淆 normal business entry 与 internal seam 的跨 owner、effectful、durable、replay/recovery-sensitive API。`Allowed Caller` 描述谁可以进入该 seam；它不同于上表描述谁拥有 implementation 或 durable truth。Package export、public method、类型可构造或 test 中直接调用均不自动构成 normal Production caller authorization。

`Effect Class` 只使用 `PURE`、`READ_ONLY`、`LOCAL_EFFECT`、`EXTERNAL_EFFECT`、`PAID_EXTERNAL_EFFECT`、`DURABLE_WRITE`、`RECOVERY` 作为认知标签，不是 authorization、完整 effect accounting 或新 gate。多阶段 entry 可以列出多个 class；durable mutation 仍只归 `ProductionStateCommitter`。

| Operation | Canonical Entry | Allowed Caller | Effect Class | Durable Owner | Required Gates | Forbidden Bypass |
| --- | --- | --- | --- | --- | --- | --- |
| Load Production Project | `load_production_project()` | Planning、read-only inspection 与 approved Production orchestration | `READ_ONLY` | — | Manifest-selected exact Project/Registry revision、semantic/content identity、path containment | 直接 YAML/JSON/model loading、`load_production_project_candidate()` 充当 normal selected-state reader |
| Compile Ecommerce Ad Creative Plan | `create_ad_creative_plan()`、`compile_ad_creative_handoff()`、`compile_ad_creative_plan()` | Approved ecommerce authoring/runtime handoff | `PURE` | — | Typed accepted proposal、sealed `AdCreativePlan`、sealed base `CompositionSpec`、exact plan/source-evidence provenance、Product Truth/claim lineage、typed Shot/product/graphic/sound bindings、all capability gaps resolved | Repo外finalization script、任意字符串冒充source evidence、把commercial copy塞进`CaptionTrack`、flat overlay冒充physical interaction、创建第二timeline/renderer/writer |
| Prepare Provider-Neutral Video Requirement | `VideoPlanner.plan()` → `require_current_video_plan()` | Approved Planning flow | `PURE` | — | Current canonical Shot、typed intent/evidence、fresh embedded requirement、Shot Readiness `READY` | Caller直接构造 requirement/projection、把 `BLOCKED` 或 historical v2 plan交给 Router |
| Route Exact Video Capability | `VideoGenerationResolver.resolve_requirement()` | Production orchestration持有 verified requirement projection | `PURE` | Router | Exact Provider/profile/capability policy与selected Registry evidence | 使用legacy/general `resolve()`处理new neutral requirement、Router外选择/排名/fallback |
| Compile Provider-Native Video Request | selected adapter `compile_request()` → selected Provider `resolve()` | Router-selected video orchestration | `PURE` | — | Exact `ProviderBoundVideoRequest`、capabilities、profile与compiler identity | 直接创建new provider-bound request、adapter重创作/降级requirement或自行fallback |
| Start Generated-Video Attempt | `VideoGenerationService.start()` | Approved generated-video orchestration | `DURABLE_WRITE` | `ProductionStateCommitter` | Exact resolved request、activation scope与current base tuple | Provider effect、submit intent或candidate write先于durable attempt |
| Submit Local Video | `VideoGenerationService.submit_local_once()` | Owning local-video orchestration；stack-bound lane还必须提供其approved caller guard；符合`AGENTS.md` local ComfyUI exemption时无需user authorization | `LOCAL_EFFECT` | `ProductionStateCommitter` | Fresh pre-submit guard、durable local intent、committer-issued one-use permit | 直接调用`LocalVideoProvider.submit_local()`、Comfy transport submit或在intent前preview/submit |
| Submit Paid Video | `VideoGenerationService.submit_once()` | Explicitly authorized generated-video orchestration | `PAID_EXTERNAL_EFFECT` | `ProductionStateCommitter` | Exact preview、budget reservation、cloud egress、actor authorization、durable intent、one-use Paid Provider permit | 直接调用paid adapter `submit()`、adapter自行授权/结算、unknown outcome后remint或blind retry |
| Poll or Fetch Generated Video | `VideoGenerationService.refresh_once()` / `refresh_local_once()` / `fetch_once()` / `fetch_local_once()` | Owning orchestration for the same durable attempt | `EXTERNAL_EFFECT` / `LOCAL_EFFECT` | `ProductionStateCommitter` | Exact submission、latest durable phase、terminal success before fetch、held-FD sink | 直接调用Provider `get_status()`/`fetch()`并保留未持久化observation或未注册bytes |
| Refresh Remote Video Reference Lease | `VideoGenerationService.refresh_remote_reference_lease_once()` | Owning orchestration for one currently exact-active remote source Shot | `EXTERNAL_EFFECT` | `ProductionStateCommitter` remains evidence owner | Manifest active-pointer replay、reopened submit/status/fetch receipt、process-local one-use refresh permit、same task/model/locator、fresh full-byte accessibility verification、最多5分钟lease且每次resolve重验source仍current-active | 直接调用Provider lease helper、从unactivated/failed/superseded source签lease、另行mint refresh/lease authority、只做HEAD/host check、持久化signed URL、rotation后继续或fallback |
| Validate Generated-Video Candidate | `VideoGenerationService.validate_once()` | P8 candidate review/activation orchestration | `LOCAL_EFFECT` / `DURABLE_WRITE` | `ProductionStateCommitter` | Measured artifact、probe/provenance、active QA policy与required P6 continuity evidence | 为new one-action control调用legacy `fetch_and_activate()`、analyzer/evaluator自行activation |
| Reject or Abandon Generated-Video Quality | `ProductionStateCommitter.reject_video_generation()` / `abandon_video_generation()` | Explicit quality-rejection / abandonment orchestration | `DURABLE_WRITE` | `ProductionStateCommitter` | Exact fetched bytes、latest durable experience、selected QA authority、actor与expected revision；reject仅完整 QUALITY_FAILURE，abandon仅明确补证耗尽原因及逐项显式观察的 QUALITY_FAILURE + EVIDENCE_GAP；immutable receipt绑定终结原因，历史replay无新副作用 | 将质量失败记成Provider失败、关闭unknown outcome或缺失观察、释放或结算paid reservation、激活candidate、清空历史或放宽generic unresolved guard |
| Activate Generated-Video Candidate | `VideoGenerationService.activate_once()` | Approved P8 activation orchestration | `DURABLE_WRITE` | `ProductionStateCommitter` | Exact current candidate、fresh complete evidence、current Project/Registry/graph base | 直接调用committer pointer primitives、把fetch/validation success当activation |
| Exact Generated-Video Replay | `VideoGenerationService.fetch_and_activate()` 的exact-active replay branch | Owning orchestration reopening the identical completed attempt | `READ_ONLY` | `ProductionStateCommitter` | Identical sealed request/resolved/artifact/activation identity | 重新submit、poll、fetch、analyze、mint permit或写Manifest；不得将legacy combined path用于new staged control |
| Recover Production State | `recover_production_state()` | Explicit operator/recovery orchestration | `RECOVERY` | `ProductionStateCommitter` | Exact old/new state、bounded owned temp与strict reopened evidence | Reader/Registry auto-recovery、猜测mixed state、自动激活orphan、blind retry |
| Resolve Selective Rebuild Closure | `resolve_dependency_state()` → `select_rebuild_nodes()` | Rebuild planner consuming the canonical immutable graph | `PURE` | Dependency resolver owns decisions；committer owns later writes | Current desired/applied fingerprints、typed dependency edges与exact closure | Blanket stale、第二resolver、graph推导timeline、单独推进atomic render unit members |
| Run P6 Review Lifecycle | `ProductionStateCommitter.begin_review()` → `run_review_analysis()` → `record_review_receipt()` | Policy-selected P6 review orchestration | `DURABLE_WRITE` / `LOCAL_EFFECT` | `ProductionStateCommitter` | Exact review intent、one-use analyzer permit、raw evidence、deterministic adjudication与fresh policy | Analyzer/model自报Production verdict、intent前analysis、raw evidence直接充当PASS |
| Run Ecommerce Production Closure | `run_ecommerce_ad_production()` → Shot barrier → preselected canonical render activator → private final-media closure → private P6 adapter → existing P6/Final Acceptance APIs | Canonical Ecommerce application orchestration | `LOCAL_EFFECT` / `DURABLE_WRITE` | `ProductionStateCommitter` remains sole writer and root | Shot-stage result、reopened exact Shot checkpoints、sealed handoff、committer-reopened canonical timeline/render、internally executed Gate 1、selected Ecommerce policy、caller-provided authorized evaluator与all required fresh PASS receipts；只有Final Acceptance后production result才`complete` | 接受任意MP4 path、把Shot-only return当deliverable、caller-supplied timeline/Gate result、shell/FFmpeg direct-delivery、重算timing、选择Provider、第二P6 writer、把function return外推为repository外publication/market success |
| Record Approved Repair and Outcome | `ProductionStateCommitter.record_approved_repair_receipt()` → scoped mutation → `record_repair_outcome()` | Trusted P6 repair orchestration | `DURABLE_WRITE` | `ProductionStateCommitter` | Policy-selected authorizer、exact P5 closure、rerender与fresh reviews | 未授权repair、blanket invalidation、repair module成为第二writer、旧review关闭outcome |
| Record Final Acceptance | `ProductionStateCommitter.record_final_acceptance()` | P6 final-acceptance orchestration | `DURABLE_WRITE` | `ProductionStateCommitter` | Current graph/timeline/render/QA policy与全部fresh required PASS receipts | `evaluate_final_acceptance()`结果或analyzer/console text冒充durable Final Acceptance |
| Render Final Composition | `render_with_hyperframes()` | Production composition orchestration | `LOCAL_EFFECT` / `DURABLE_WRITE` | `ProductionStateCommitter` | Canonical `ResolvedTimeline`、pinned local HyperFrames、2.2 graphic/source audit、durable selection、verified output | 低层runner、arbitrary HTML/JS/CSS/network、alternate renderer/fallback、第二timeline、直接激活未验证output |
| Import External Image | `prepare_human_image_import_commit()` / `prepare_automated_browser_image_import_commit()` → `ProductionStateCommitter.commit()` | Trusted human/import orchestration using truthful observed evidence | `DURABLE_WRITE` | `ProductionStateCommitter` | Exact measured PNG bytes、actor/source receipt、candidate Project/Registry/P5 transition | 仅调用asset/validation helper就声明已import、虚构backend/request、第二import writer |

只登记满足至少一项的entry：跨canonical owner、产生local/external/paid effect、durable write、replay/recovery-sensitive、normal caller与internal seam易混淆，或bypass会破坏Product invariant。不得登记private helper、ordinary pure utility、data class、receipt/pointer model、trivial loader、Provider内部helper、test-only API、函数签名副本或volatile runtime/provider status。本节不要求新增普通API时登记，也不得升级为独立registry、parser、schema、Harness/Architecture gate或第二ownership matrix。

## Completion Use

显式 remote qualification trial 仍归 `VideoRoutingPolicy` / `GenerationDecisionExecutionBinding` 与既有 service、Paid owner、唯一 committer：默认 Production 拒绝 `UNQUALIFIED`，资格用途封存单候选、一次 submit、零自动重试，下载不获得 candidate/activation。已核验无效果的恢复须沿原 reconciliation、`runtime-repair/3` 与 quota extension，保留计数及已消费 grant；普通未提交或未协调 UNKNOWN 不获得恢复资格。`qualification_preview_input` 只读准备独立开发捕获，复用 `repair_input_admission` 的 exact preview use、Registry 重开与 Production render 禁令；`bootstrap_initial_state` 仍是唯一写入入口，不创建模型资格或 QA acceptance。操作细节见 [Jimeng Provider](jimeng-provider.md#bounded-qualification-trial)。

Canvas 的显式 `source_video` handoff 仍由 `CanvasProductionService.handoff_reference()` 消费 accepted
前镜并登记 approved state；Provider reference 是原 MP4，state PNG 是独立核验依据，二者必须同源。
`ProductionStateCommitter.record_runtime_repair_authorization()` 的 `runtime-repair/4`
只授权 exact accepted-terminal-FAILED/no-media 的新 scope；旧 paid receipts、reservation 和消费保留，
不是 `known_no_effect`，不授权 unknown retry，且后继 start/submit 重新核验并消费 one-use grant。

本矩阵只定义 surface-level focused gate。最终交付遵守 `AGENTS.md`：检查实际 diff ownership，报告与改动影响相称的实际验证、剩余风险、未验证区域及 publication 状态；仅在完成正式 Harness 时报告其 fresh passing receipt，局部验证不冒充完整 Harness。

## First No-effect Native Compiler Recovery

`_qualification_compiler_repair.py`仅给既有`generation_execution`提供纯scope判定：同Jimeng模型compiler1→2 native首尾空白适配，首次canonical /3 paid-no-effect runtime grant、完整known-media历史、unique paid attempts累计used与单次used+1 ceiling、零resample；原Goal/recipe/output/reference约束保持。重复评价同request/media不重复计费，身份冲突与UNKNOWN拒绝。Registered grant、exact corrective receipt、完整持久history、quota、预算、one-use permit及真实媒体Gate仍由原committer/paid owners裁决；此predicate不写state、不恢复UNKNOWN、不授权媒体PASS。对应checks为`tests/test_qualification_compiler_repair.py`、`tests/test_generation_execution_guards.py`与`tests/test_generation_runtime_repair.py`。

## 受控即梦预览与选版

[镜头预览与选版契约](shot-reference-planning.md#即梦剧情参考图的封存核对) 补充既有剧情审批行。
`user-preview-approval/1` 仍严格读取。显式封存 `required-preview-contract/1` 的镜头只接受
`user-preview-approval/2`。创作投影归 `production/jimeng_preview_content.py`，
认可结构归 `preview_approval.py`，执行校验归 `reference_authoring.py` 和原执行绑定。
`_jimeng_submission_review.py` 给原 service 和 committer 提供核验，不能签发权限。
原生序号、标记和外发顺序归 `jimeng_contracts.py`，全量校验和上传归 adapter。
Console 仅按锁定的快照展示，P0 实验保留在独立历史视图。素材发布、选择、派生与反查归
`production/reference_editions.py`，Canvas 只封存与投影。版本输入仍归作者，素材归 Registry，
视觉投影归 `_dependency_authoring.py`，生命周期与写入归原 Manifest 和唯一 committer。
预览、认可及重编复用 `preview_approval.measure_display_image` 核对静态原图。锁定选版随原
作者输入传递，比较时保留其他职责。派发映射归 `_jimeng_submission_review.py`，
Console 只读取已封存证据并展示结论。离线历史检查 `scripts/asset_layer_reopen.py`
和 `scripts/asset_layer_inventory.py` 逐件报告问题，不负责补档、兼容迁移或恢复裁决。
