# Jimeng Seedance Production Provider

## Official CLI Transport (`JimengCliTransport`)

2026-12-24 起，新增 `JimengCliTransport`（[jimeng_cli.py](../src/ai_video/production/jimeng_cli.py)）通过官方 `dreamina-canvas` CLI 接入同一个 `JimengVideoProvider`、`VideoGenerationService`、`ProductionStateCommitter` 与严格项目 reader 链，取代脆弱的 Chrome/Playwright CDP 作为新模型默认传输路径。历史 `JimengBrowserTransport` / `jimeng_browser.cjs` 与全部既有 CDP dispatch/canvas/receipt 字节及 hash 保持 100% 兼容，不回写历史证据。

- **秘钥与身份元数据**：CLI transport 使用 `SecretReference(kind="secret_store", reference_id="JIMENG_CLI_SESSION")`，每次上传和提交前执行 `auth account` 并校验 `sha256(str(userId)) == profile.account_sha256`；不持久化 `userId`、`displayName`、`requestId`、`consumptionSubject`、`creditConfirmationToken` 或任何签名 URL。
- **提交与单次围栏**：`submit_cli()` 依次执行 `verify_account` → 纯保存 `node create video`（无 `--run`）→ `node quote` 校验 `totalMaxCredits <= profile.credit_upper_bound` → 如需确认仅在进程内存执行 `node confirm` → `admit(submit_id)` 落盘 `JimengDispatchIntent(transport_kind="cli", resource_id=None)` → 单次 `node run --submit-id <submit_id>`。`admit` 前失败抛 `JimengSubmitNotDispatched`（零扣费）；`admit` 后任意错误、超时或异常响应一律保持 `OUTCOME_UNKNOWN`，绝不自动重试。
- **锚点与节点快照**：CLI 接受回执锚点为 `external_effect_id="<submit_id>:cli"`，恢复证明 `JimengAcceptedEffectProof` 使用 `task_id="cli"` 与字符串状态（`pending|running|succeeded|failed`）；`absent` 与 `awaiting_confirmation` 在恢复时继续 fail closed 保持 `UNKNOWN`。`JimengCanvasSnapshot(transport_kind="cli")` 存的是经 `sanitize_cli_node_show()` 脱敏后的 `node show` JSON，严格校验 `projectId`、唯一 `FOUND` 节点及可选 `resource_id`。
- **支持的新 CLI 模型**（`browser_supported=False`，`production_qualification="UNQUALIFIED"`，支持 `21:9/16:9/9:16/1:1/4:3/3:4`）：

| Model | Native ID | Duration | Resolutions | Limits (total/img/aud/vid) | Draft promotion |
| --- | --- | --- | --- | --- | --- |
| Seedance 2.6 | `seedance_2.6` | 4–30 秒 | 720p / 1080p / 4k | 50 / 30 / 10 / 10 | 无 |
| Seedance 2.6 Flash | `seedance_2.6_flash` | 4–30 秒 | 480p / 720p / 1080p | 20 / 20 / 10 / 10 | 无 |
| Seedance 2.5 Draft | `seedance_2.5_draft` | 4–30 秒 | 480p | 50 / 30 / 10 / 10 | `1080p` / `4k`（`promote_sample`） |

`scripts/jimeng_feedback_driver.py` 提供 `create_cli_transport(...)` 工厂函数；离线单测与 `VideoGenerationService` 端到端测试见 `tests/test_jimeng_cli_transport.py`。`seedance_2.5_draft` 样片转正通过 `provider.promote_sample(...)` 显式调用 `node promote video-sample`，仅允许声明的 `draft_promotion_resolutions`。

### Single-frame camera trial

仅在明确选择 `seedance_2.6_flash` 且 `input_mode=first_frame` 时，可由操作者在 `JimengProfile.camera_motion` 选择
`truck_left` 或 `truck_right`。省略时保留旧序列化，不会从导演正文自动添加预设。
预设进入 profile 版本、请求和 CLI 参数摘要。编译须与同向 `primary_camera_motion` 一致，并排除锁定机位。
改变选项后重新预览并沿用原授权和资格检查。CLI 预设不能保证模型遵循路径，也不表示 Blender 相机轨迹被上传。

首帧或首尾帧模式由画布按输入图推导画幅。保存后在准入前以 `node show` 核对模型、模式、分辨率、画幅、
时长、数量、完整正文、资源顺序和预设。报价支持旧式平铺值及 `data.quote` 封装，带条目时复核单个目标和费用。
回读不符停止，提交后结果不明只查询。离线命令和模拟响应未证明在线回读形状或实际生成效果。

## Scope and Owners

`JimengVideoProvider` 接入现有 `VideoGenerationService`。`ProductionStateCommitter` 独占 Manifest 状态、Paid Provider 意图、预算预留与回执；Registry 和现有视频获取、验证流程负责输入及输出资产。Provider 只映射素材、调用即梦画布原生运行时、查询任务并下载结果，不选择 Shot、不判断创作质量、不激活媒体、不决定修复或再次付费。

浏览器 transport 必须显式注入正在运行的 Chrome/CDP profile 目录，每次操作检查账号 hash 和画布 project。提交依赖内部 `generationRuntime.actions.submitVideo`，属于可能随网页版本变化的 UI 依赖，并非独立 HTTP 提交 API。profile 的 `node_id` 必须指向空闲且无既有引用来源的画布节点；如请求带入旧节点引用，提交前拒绝，避免素材关系混淆。凭据只留在网页上下文；桥接层返回技术 ID、参数和临时下载地址，后者不写 Product 状态。

图片上传沿 ImageX 分配的地址执行，继续要求 HTTPS 与受限域名；在原有域名集之外，仅增加实测返回的精确主机 `tos-lq-x.bytedancevod.com`，不开放整个新域或任意响应 URL。新主机仍须经过原 ticket、字节校验、上传与 commit 确认，不改变生成许可或费用边界。

## Selected Models

四个型号复用同一个 `JimengVideoProvider` 类及 `JimengBrowserTransport` / Worker，`JimengProfile.model_id` 精确选择原生 ID，不自动切换。每个 profile 封存一个输出规格；上层按 Shot 要求检查其 capability，Provider 不代选模型。旧 2.5 profile 的序列化和 identity 保持原样；各型号具有独立 capability、compiler 与 profile identity。

| Model | Native ID | Output duration | Resolutions | Production qualification |
| --- | --- | --- | --- | --- |
| Seedance 2.5 | `seedance_2.5` | 4–30 秒 | 480p / 720p / 1080p | `UNQUALIFIED` |
| Seedance 2.0 Mini | `seedance_2.0_mini` | 4–15 秒 | 720p | `UNQUALIFIED` |
| Seedance 2.0 | `seedance_2.0_vip` | 4–15 秒 | 720p / 1080p / 4k | `UNQUALIFIED` |
| Seedance 2.0 Fast | `seedance_2.0_fast_vip` | 4–15 秒 | 720p | `UNQUALIFIED` |

默认 profile 仍声明 reference-to-video / mode 4、单输出、原生音轨、整数秒及既有五种宽高比；不代表网页全部功能。2.0 / Fast / Mini 各自声明最多 12 项素材（图片 9、视频 3、音频 3），至少包含图片或视频；图片与视频各最多 50 MiB，音频 15 MiB，图片每边最多 8192，视频每边 200–2160。视频单段及总长 2–15.4 秒 / 最多 15.4 秒，音频 2–15 秒 / 总长最多 15 秒。2.5 最多 50 项（图片 30、视频 10、音频 10），支持纯音频参考；图片每边 300–8192、比例 0.4–2.5，视频每边 300–6000；视频和音频最短 1.8 秒、单段及各自总长最多 30.2 秒，音频 15 MiB。2.5 图片 40 MiB / 视频 100 MiB 继续使用已有较窄上限。Prompt 按 native JavaScript UTF-16 长度限制：2.5 为 15000，其余 4000；所有限制在上传前核验，不截断或丢弃素材。

### Explicit Frame Conditioning

四个明确型号均可通过 `JimengProfile.input_mode` 显式选择以下输入，current native config 的只读核对覆盖每个 exact model 的 mode 1–4；每个模式独立封存 profile/compiler/capability identity，不自动回退或切换模型。

| Shot input | Profile mode | Native mode | Actual materials |
| --- | --- | --- | --- |
| 纯文本生成 | `text_to_video` | 1 | 无素材，不上传、不伪造参考图 |
| 首帧引导 | `first_frame` | 2 | 一张 `first_frame`，native role 1 |
| 首尾帧引导 | `first_last_frame` | 3 | `first_frame,last_frame`，native role 1、2 |
| 图片、视频、音频参考 | `multimodal` | 4 | 实际 image/audio/video bindings 与逐项 native marker |

白模静帧或动作视频沿同一 Registry 与 reference 输入，保留其已声明的布局、动作、空间或摄影职责；放入文件夹或仅在 Prompt 提到白模不算实际绑定。首尾端点模式不能混入动作视频；mode 4 的软参考不冒充原生端点约束。C4 强多锚点、独立 video edit/extend、typed voice routing 及 preserved-source 文法没有在本适配器获得完整支持，继续明确 unsupported，不能靠删除 guard 宣称“所有控制可同时使用”。静态图、图形运动与 hybrid 的组装仍归现有 Renderer。

默认 `multimodal` 序列化继续省略新字段，旧 profile、capability 与历史 dispatch identity 保持。端点素材角色进入 exact request、egress、dispatch material 和 native 参数 hash；commercial action 使用 `t2v` / `i2v` / `first_last_frame` / `multi_modal`，editor family 对 mode 1–3 使用 `firstLastFrame`，mode 4 使用 `multiModal`。只读配置/validator 验证不构成真实出片、模型 Production qualification 或成片验收，四型号仍为 `UNQUALIFIED`。

原生 Prompt 的唯一模型适配 owner 为 `jimeng_prompt.compile_jimeng_native_prompt`：首次编译与共享 causal-state 重编译复用同一完整文法，不再把含参考 marker 的文本与纯 remote prose 比较。完整文本（包含标记）按 JavaScript UTF-16 长度服从 `JimengModelSpec`，不沿用其他 Provider 的 5000 字符默认值、不截断。

即梦最终正文准入与承接镜头成稿（2026-12-24）：旧行为在缺少 `native_text_mapping` 时会无提示退回共享自动格式（英文字段标签拼接正文），且成稿路径拒绝带 `TYPED_HASH` 因果端点的承接镜头。新行为要求即梦新请求通过 `generation_recipe.expressions.native_text_mapping` 绑定作者最终正文；缺失映射或提交自动拼接正文会在 `compile_new_request`、新 `GenerationDecisionExecutionBinding` 封存（`PROMPT_EXPRESSION_UNSUPPORTED` / `VIDEO_REQUEST_INVALID`）以及 `preview`/`submit` 前（不可重试 `VIDEO_REQUEST_INVALID`，零上传）拒绝；自动拼接判定复用 `_remote_video_native_prompt.py` 中与生成器同源的固定标签表。声明 `TYPED_HASH` 的承接镜头现支持作者成稿，但必须将现有 owner 签发的每条 `target_open` 与本镜 `close_causal_facts` 事实原文写入最终正文，缺项按维度路径拒绝，且仅限 `JIMENG_AUTHORED_GRAMMARS` 白名单下的即梦请求使用。已封存历史自动格式请求仍可逐字节 reopen/replay；已提交任务的恢复、轮询、取回与结算不调用 `preview`，不受影响。本切片只改即梦，其他 Provider（`vidu`、`grok`、`minimax_h3`、`minimax_hailuo`、`metaso_h3`、Ark `seedance`）保持原样。收益：不再把内部合同字段清单误发给模型，承接镜头也能使用中文成稿。

新生成的适配器编译和预览会核对编号镜头行中明确的输出区间。支持 `镜头 16 | 第二单元·计划00:17.6–00:20.5 |` 与 `Shot 16, [17.6–20.5 seconds]` 等形式，起点与终点须落在请求时长内。例中的 18 秒请求会在上传素材及提交之前被拒绝，诊断显示行号、超界时间与请求时长。对白中的时钟和正文中的源素材时间保留原文。历史请求的精确重开、轮询、下载与 recovery 沿已封存的请求和任务证据读取。

Canvas 对 storyboard 中非首镜的新 planning request 要求明确 `boundary`：连续关系走已有 materialized sequence handoff 与 accepted-source owner；独立切镜显式写 `{"independent": true}`，不能同时声明连续性约束。缺失边界在 planning 前拒绝，不再默认为独立生成；非连续切镜不会被强制改成首尾帧。素材绑定仍不保证手部动作或空间连续，必须比较 exact 前镜末态、当前开场与正常速度剪接结果。

`jimeng_models.py` 是各型号有界映射声明；2026-10-22 原生已加载 config、reference constraints 和只读 validator / commerce 查询的脱敏投影见 `tests/fixtures/generated_video/jimeng-native-models-20261022.json`。直接 `generation_specs` 读取当时不可用，实际证据来自网页初始化的 native stores；只读准入仅代表该时点账号状态，报价不代替下一次提交时的 fresh quote 或 operator bound。

`VideoCapabilityVariant.production_qualification` 为 hash-bound 静态准入声明；四型号均 `UNQUALIFIED`，正式 `VideoGenerationResolver` 返回 `BLOCKED_CAPABILITY / MODEL_UNQUALIFIED`，不会尝试其他型号。没有 profile 开关、自动晋级或新的资格生命周期。未声明该字段的既有其他 Provider 及旧 snapshot 保持兼容。技术 resolve / 只读历史恢复仍可用；测试中模拟 `QUALIFIED` 只验证原有 Paid / State 链，不赋予真实资格。本轮没有真实生成，2.0 / Fast 及四型号的正式成功出片链仍未获生产资格证明。

纯图片输入使用不含参考视频计时字段的原生 commercial action/context；只有存在视频素材才传入其时长。即使 `inputVideoDurationMs=0`，原生 owner 也会拒绝“无视频却带视频时长”的 context，不能将其等同于省略该字段。

## Exact Input and Paid Contract

### Bounded Qualification Trial

普通 `VideoRoutingPolicy` 默认 `execution_purpose="production"`，默认字段不写入旧序列化；`UNQUALIFIED` 仍不能进入生产。显式 `execution_purpose="qualification"` 只允许一个已注册、明确 `UNQUALIFIED` 的 remote/metered 候选，执行绑定封存精确远程 allowlist、`paid_submit_ceiling=1`、`paid_submits_used=0`、`max_resamples=0` 及 remote/budget 授权。首次未知质量的有界探索不授予重试。另有一次已知质量修复：同 task/Shot 的首样须已完整逐项评估并由原 committer 终结为质量拒绝；仅允许一个显式 `production_repair`，累计 ceiling=2、used=1、`max_resamples=0`，保留原 rubric/FinalOutput goal、全部通过项、原参考/输出/模型/编译器/seed，只改变实际 Prompt 及必要的新空节点 profile identity。原生声音不能静音降级；UNKNOWN、证据缺口、第二次质量修复、抽样重试和改变已满足项均不获此入口。新提交仍须独立的 +1 quota extension、有限积分预算、预检、持久意图与一用 permit；不授予 Production qualification 或 activation。该用途仍经同一 `VideoGenerationService`、Paid Gate、预算预留、持久意图、一用 permit、exact replay 和 UNKNOWN 恢复；不使用 local qualification binding，也不改变模型资格声明。

试生成可提交、轮询、下载并保留原始 QA 观察，停在 `VALIDATE`；service 拒绝准备 Production candidate，committer 拒绝激活及重放激活。需要完整审片时，`prepare_qualification_preview_input` 只读捕获 exact request/binding/paid submit/observation/fetch/Manifest 和原 MP4，经原 `bootstrap_initial_state` 写入独立开发项目。`development-qualification-preview/1` receipt 仅允许封存的正常速度、替换声音预览，复用原 development preview composition 与 Production render activation 禁令；不伪造质量失败，不导入付费历史、不升级资格、不产生 P6 或最终验收。当前本地验证证明该边界的运行行为，真实平台成功与成片质量仍需 exact 媒体证据。

已确认 `KNOWN_NO_EFFECT` 的连接失败可显式恢复一次：保留原 attempt/task、付费调用计数及 receipt，沿既有 `runtime-repair/3` 登记 exact 最新 runtime failure 与目标 scope；资格 binding 可额外接受 `paid_submit_ceiling=2 / paid_submits_used=1`，且必须携带未消费的同一 grant。新 REQUEST 登记后，原 `PaidProviderSubmitQuotaExtension` 才能按1→2原子扩一次计数，提交时沿原 Paid owner 消费 grant 和新 permit。

若第二次调用也被证明确实未发送，先通过原 no-effect reconciliation owner 追加纠正回执、保留 UNKNOWN 历史与计数。其 feedback 仍为 `not_submitted`；只有 canonical reconciliation、精确纠正回执及最新同 Shot 证据核验通过，才能为它登记一个新的 `/3` grant。该未消费 grant 使它成为有效最新证据，不重用第一次已消费 grant、不改标 runtime failure。第二次恢复只接受3/2、两份不同 attempt 的无媒体证据和两份 `/3` grant（恰一份已消费），并另经2→3 quota extension。第三次恢复另须显式 `PaidNoEffectRepairExtension`：默认 per-Shot ceiling 仍为2，同 task/Shot/actor 的两份 `/3` grant 已消费、最新 canonical verified no-effect 与 exact failed binding/current Manifest revision 一致，才可封存唯一 `/6` grant、ceiling3，资格绑定仅额外接受4/3。若再遇 canonical known-no-effect 的零媒体上传失败，显式 ceiling4 还须前三份 grant 已消费，其中第三份必须为 `/6` ceiling3；最新证据须为 exact runtime failure 或 verified reconciled not_submitted，资格绑定仅额外接受5/4。两种扩展分别另经3→4或4→5 quota extension，不会自动重复或归零。历史 UNKNOWN 的已核验关闭事实不随 grant 消费失效，一次性恢复权限仍只由未消费 grant 授予。缺 grant、缺扩额、未协调 UNKNOWN、普通未提交记录或 qualification ceiling>5 仍阻断；不提高积分总预算，也不授予模型生产资格。

`JimengProfile` 封存账号、project/node、输出规格、原生 benefit 类型与金额，以及操作人设置的积分上限。adapter 仅接受匹配的 `VideoGenerationRequest`。默认 multimodal 模式要求每项素材在提示词中以 `{{image:N}}`、`{{audio:N}}` 或 `{{video:N}}` 精确绑定。原生 index 按 canonical 图片、音频、视频绑定顺序排列；缺失、类型错误或越界在上传前失败。端点模式使用 native material role 绑定实际图片，纯文本 prompt 不插入 multimodal markers。原生参数 validator 还须接受精确映射后的请求。

P0 的 `compile_request` 支持普通 Shot requirement 的显式素材绑定。带 `preserved_source_expression` 的 Shot 会明确返回 unsupported；该源文法尚未建立与即梦 index marker 一致的精确保真映射，不把原文静默改写后提交。

上传前核验 Registry 绑定素材的大小与 SHA-256。生成 POST 发出前，`JimengDispatchIntent` 已持久封存存储 ID、素材顺序与 hash、原生参数 hash、submit/resource ID；浏览器和 host 各守一道单次请求 fence。提交使用 `VideoGenerationService.submit_once` 的一次性 permit、Paid Gate 回执、预算预留和持久意图。原生 quote、action 权限及余额在启动和发送前核对上限。`CRD` 中 1 积分按 1,000,000 内部微单位表示；这是操作人封存的上限，不是市场价或已证实的服务端硬限额。代码不将 `quote_precondition` 当作硬上限证明。

每次提交后，Provider 只读轮询服务端已保存的画布草稿，要求本次节点精确绑定封存的 `resource_id`，再将完整草稿、版本和 SHA-256 按内容寻址保存为项目内 `artifacts/provider-canvas/jimeng/` 的不可变快照。accepted 的标准付费回执锚定 dispatch 和画布快照 hash；标准项目 reader 重开时还将有序素材 tuple 与原生成请求核对，缺失、替换或不一致即拒绝加载。服务端草稿保存未获确认时，付费结果保持 `OUTCOME_UNKNOWN`，只允许读回恢复，不能再次付费提交。此机制以草稿读取证明保存，不另行调用未经验证的画布写入接口。

提交响应丢失时，Paid attempt 保持 `OUTCOME_UNKNOWN`，预算保持未结算，UNKNOWN 回执锚定已落盘的 dispatch 与画布快照 hash。若进程在写提交回执前退出，标准 `ProductionStateCommitter.recover()` 或 `recover_jimeng_unknown_once` 都将遗留 `SUBMIT_INTENT` 锁定为 UNKNOWN，并封存当时已有的 Jimeng 证据；之后只查询已封存的 resource ID，核对账号/project、submit/task、素材及参数身份，并将原预算预留协调为 accepted；不重新提交或签发 permit。没有封存 resource ID、读回不可用或无法证明资源时继续保持 UNKNOWN。恢复回执嵌入带内容 hash 的读回证据。正常轮询和获取使用 accepted 的 `resource_id:task_id`；完成后从新鲜 resource 响应取下载地址，允许正常重定向，落盘时计算 hash。接受前仍须经过现有视频 artifact probe 与 QA。

### Authored Visual Revision

`generation-visual-supersession/3` 支持用户认可试片方向后明确要求的分辨率升级：typed `ResolutionRevisionTarget` 封存旧/新adaptive output，只有分辨率档位提高，其余输出、exact native prompt、intent、参考和原raw QA不变。旧结果须已知fetched并有无FAIL的durable评估，NOT_EVALUATED不变成PASS；沿原committer封存旧paid/media/evidence与同ID新goal，旧`/1`、`/2`hash不变。新qualification binding与submit锁须对齐exact `/3`及完整累计历史，原budget/quota各自显式扩展、单次permit执行；1080p新片重新审看，不继承试片验收，不提升模型Production qualification。

`generation-visual-supersession/2` 另支持用户明确要求的coverage/物理调度修订：沿用原首帧，封存完整 `CoverageRevisionTarget` 的intent与QA，旧 `/1` 换图语义和hash不变。只准修改封存的摄影/subject action progression与cadence，保留原对白、表演方向、身份、材质、光照、音频、open/close及输出。旧raw required IDs和非失败rule必须保留；已确证失败项只改作者表达及验收observable等内容，stage/proof/dimension/owner不变。新同ID goal保留全部旧FinalOutput requirements；锁内校验exact `/2` 与当前intent/QA/首帧/历史，不为凑条件更换像素SHA。仍须原预算与累计quota各+1、exact preview和一用permit；不开放任意重抽或升级模型资格。

用户明确要求更换已下载试片的美术版本时，`ProductionStateCommitter.supersede_video_generation` 以独立 immutable receipt 封存旧 request、fetch、paid receipt、原始观察、旧 QA 与新 goal / 首帧 SHA；旧 attempt 终止为 `generation_visual_superseded`，不伪造质量失败，不结算、验收、激活或授予重试。新 goal 须保留全部旧要求，标准 Project / Registry revision 才能采用新素材。Qualification binding 仅允许同 task / Shot / provider / model / output 的新首帧版本，保留对白、动作、摄影、声音与旧 raw criteria，累计 used + 1 ceiling、零 resample；submit lock 重开 exact supersession 并核对新版本目标。预算、+1 quota extension、preview、intent 与 one-use permit 沿原 owner，UNKNOWN 仍停止，模型资格保持 `UNQUALIFIED`。

## Integration

### One Complete Video Per Canvas

按完整视频项目分配即梦画布：开始另一条独立视频时在已登录即梦 UI 新建画布，确认新 `project_id` 后再封存相应 profile / 请求。同一条视频的不同镜头、素材、变体和重做版本集中保存在这张画布，新增生成使用对应的新节点和独立 attempt，不覆盖、清空或删除旧结果。不得把不同完整视频长期混在同一张历史画布；“每条视频一张画布”不等于“每次 Provider 操作或每个镜头一张画布”。

每次生成的 `node_id`、资源、参数、dispatch 和服务端 saved-snapshot 仍逐 attempt 核验及保留，沿既有 canonical owner 保存。正常轮询、下载、exact replay 和 UNKNOWN recovery 继续读取原 project/node/dispatch；同画布组织不扩大预算、重试或恢复授权。Worker不创建画布，也不能在 `submit()` 内临时替换已封存身份；由 Agent 在新视频准备阶段创建，并在同视频后续 Shot profile 中沿用该 project、选择相应节点。

交付时提供每条完整视频的可点击画布链接及镜头/版本索引，说明画布中原始生成与本地后期成片的区别；服务端画布及节点完整保留供用户观看。本地 MP4 或索引不能代替在线画布，失败/无结果版本也应如实标明。

创建 `JimengProfile`，将 `JimengBrowserTransport(profile_dir=<私有配置的登录 CDP 目录>)`、Registry 精确字节 resolver 和当前项目的 `ProductionStateCommitter` 注入 `JimengVideoProvider`，在现有 Generation target 中注册选定 profile/Provider。`playwright_module` 默认通过 Node 的 `playwright` 模块解析，也可显式注入安装目录；`node_binary`、`timeout_seconds` 同样可注入，不依赖某个用户的安装路径。Playwright 的 `exposeFunction` 必须返回可 `dispose()` 的 binding；不支持该公共 API 的版本在原生提交前拒绝，不调用其他浏览器库的清理 API。本机已验证 Node 22.21.0 和 Playwright 1.64.0-alpha-1790635538000，其他版本不自动视为合格。浏览器须预先登录、开启本机 CDP，并且目标画布 URL 在所有 context 中恰有一个页面；Worker 不创建登录会话或选择重复页面。

沿用 `VideoGenerationService.start`、`submit_once`、`refresh_once`、`fetch_once` 和标准验证/验收；仅已有 Jimeng unknown attempt 可调用 `recover_jimeng_unknown_once`，不得再次调用 `submit_once`。Paid preview 使用 `billing_mode=remote_metered`、`currency=CRD`、profile 上限及 `SecretReference(kind="secret_store", reference_id="JIMENG_BROWSER_SESSION")` 作为浏览器会话元数据。账号/profile 由私有配置注入；Cookie、Token 不写入仓库、prompt、argv、日志或 receipt。

## Native Prompt Compiler Versions

`jimeng_prompt.py`显式支持compiler version`2`：在request/preview/permit封存前，按native客户端相同的[ECMAScript TrimString](https://tc39.es/ecma262/2026/multipage/text-processing.html#sec-trimstring)处理最终正文的首尾空白，包含FEFF，不把Python额外识别的控制字符当作native空白。Adapter消费selected compiler contract的版本；version`1`保持历史正文bytes及hash，不隐式升级已有请求。素材引用及meta_list仍由归一化后的exact正文生成。

该适配不重写QA或其native_text映射；若封存的literal fragment本身要求被trim掉的边界空白，仍返回unsupported，不能通过放宽coverage过关。内容、内部空白、参考身份、对白、完整Goal及媒体PASS要求不因此改变。历史UNKNOWN先取得真实原输入证据并沿既有reconciliation关闭，后继才可封存新compiler候选与一次性runtime repair；新版本不授权重试UNKNOWN。

## Worker Reliability Boundary

原生商业执行可能只提供 `benefit_type`，省略可选 `quote_precondition`。Worker 在 admission 前用已核验、有限额的当前 quote 补齐该字段，再由原有 admission、发送前 fresh quote、HTTP/fetch fence 共同核对；generation params、reference identity 与 native selection 保持原样。已提供的 precondition 必须精确匹配，漂移或超上限仍拒绝，不静默覆盖。

每个操作保存独立的页面 JSHandle，并在上传、查询、同步编辑器、提交及发送前重新扫描当前 React context，核验唯一账号/project 和 owner identity；等待 host admission 后再次验证账号、owner、编辑器及原生商业准入。刷新使旧 handle 失效，必须建立新连接，只能按既有 Paid 状态决定后续动作。缺少/歧义/漂移均拒绝，不猜测新对象。

提交前先取得页面内独占 fence，再同步原生编辑器，避免其他 Worker 先改同一页面。超时或宿主失联时，未结束的原生异步动作仍受关闭的 fence 约束；只有原生 promise 结束后才恢复原方法，避免延迟 POST 穿透。同一个 fence 还保护当前原生 HTTP client 使用的页面 `fetch`，核对经过 admission 的完整 body 并限一次发送；即使 CDP 路由随 Worker 退出而消失、HTTP owner 被替换，延迟请求仍须经过该发送边界。此实现依赖当前客户端使用页面 `fetch` 的源码事实，不宣称覆盖未来任意客户端重写。正常清理仅移除自身路由与 exposed function，不覆盖已被其他逻辑替换的方法。若原生 promise 永不结束，该页面会保持阻断；保持原 attempt UNKNOWN，只读核对后再刷新页面，不重交。不同浏览器实例之间不共享页面锁，部署须独占该账号/project/node 的执行端；不能用此锁替代 Paid permit 或 committer。

`JimengSubmitNotDispatched` 仅代表本次可以证明未发送生成请求：进程未创建、依赖/连接/编辑器 preflight 失败，或本次原生 HTTP wrapper 明确在 admission 前校验拒绝。后者须同时证明native promise已经终止、页面lease已关闭、HTTP/fetch guard仍由本次拥有、没有启动admission/调用原HTTP/实际wire，且host没有宣布或批准dispatch；Worker明确返回并干净结束后，才由既有 Paid Owner 记录 `KNOWN_NO_EFFECT`。该拒绝会保留关闭的页面发送锁，防止promise之外的迟到continuation穿透；后续新授权尝试前必须刷新该页面并重新验证账号、project/node及全部准入，不能只删除锁或复用permit。

异常退出、无完整消息、泛化native错误、缺失/陈旧proof、仍pending、guard owner变化或dispatch后拒绝/失联一律UNKNOWN；不按“没看到请求”、空resource查询或错误文本释放预算。新增本次proof不能追认缺失原始证据的历史UNKNOWN，历史恢复仍只经原committer的verified reconciliation。宿主使用增量协议读取，半行、超时、重复dispatch与尾随消息均fail closed；UNKNOWN不携带重交授权。`KeyboardInterrupt` / `SystemExit`等取消也在`finally`中终止并回收本次子进程及管道，保留原取消异常；已持久化的意图仍须经现有committer恢复，不因取消自动归零。

已证实的平台状态仅 `200`（运行中）、`1000` + `vid`（完成）、`1001`（任务失败）；未知状态和缺失 `vid` 不产生 FAILED 观察、不重置任务或预算。发送后的 ACK 要求实际通过网络 fence，且 resource/submit/task 和服务端参数 hash 精确匹配。素材上传失败停止，不跳过或替换；源字节、canonical index、storage identity、native params、dispatch、画布快照和 Paid 回执沿既有 owner 串联。

## Verification Boundary

当前可靠性候选源码为 `9615517d1092bef3febb7dd44f16f651bcbeced8`：97 项 Jimeng 专项、2,740 项 exact scoped Harness 和最终 native 独立审查通过；真实 Chromium 的合成提交流程验证了发送及清理，真实平台验证仅使用历史资源只读回读。结论为“可在新授权及已验证环境内开展受控资格实验”，正式生产仍 NO-GO。后续历史 Mini 成功资源与原失败 attempt 的 resource/task 不同，不能仅凭相同 submit ID 接管。完整证据分级、receipt、部署限制与剩余条件见 [reliability qualification record](record_for_agent/2026-10-21-jimeng-reliability-qualification.md)；下文保留前序验证的历史边界。

2026-10-21 的 Mini 验证使用独立画布，不继续往历史作品画布添加试验。原生报价 30 积分，实际生成请求最多一次。正式 Provider 已提交 Mini / 720p / 16:9 / 5 秒图片参考任务；服务端返回 `status=1001`、`error_code=20010` 和“生成失败，本次不消耗积分”。这不是成功出片证明，未取得新 MP4，失败原因不能从错误码自行推断。任务身份、画布保存、账本恢复与最终验证边界见 [Mini validation record](record_for_agent/2026-10-21-jimeng-mini-provider-validation.md)。

此前 P0 工程化的只读复查已通过本 transport 找回 2026-10-21 的三模态历史任务，resource、submit、task 身份、完成状态和新鲜下载地址均匹配；服务端保存的生成参数与原请求逐字段一致。用本 Provider 的下载路径再次取得同一历史 MP4，29,222,147 字节及 SHA-256 与先前保留的原片一致。服务端历史画布草稿只读获取成功，目标节点精确包含历史 `resource_id`；该阶段未通过新提交验证实时自动保存时序。离线测试覆盖参数映射、身份漂移、一次性 permit、响应丢失、读回不可用、画布快照缺失及替换、进程重开及遗留提交意图、预算协调、轮询和获取。构建验证确认浏览器 worker 存在于 sdist、wheel 及安装目标。该历史阶段未新增付费生成，也未实测浏览器整体重启、登录过期恢复或真实提交响应丢失。网页内部对象、quote 结构、上传签名与节点行为可能变化；完整 Production qualification 和最终成片验收需要相应真实证据，不能由离线测试推出。
