## Blender routing

按每 Shot 的空间、动作、接触与摄影目标及所选模型的输入能力，判断是否需要制作或复用白模；不使用白模无需申请例外。选用后执行[白模参考工作流](canvas-production-harness.md#per-shot-whitebox-reference)，核验参考并证明模型请求实际绑定了对应素材。

先消费既有 [Shot Reference Plan](shot-reference-planning.md#compositional-motion-and-whitebox-decisions) 的组合风险、`whitebox_decision` 和理由：稳定对白/简单触碰通常无需白模；静态位置/产品结构疑点先比较现有图片与最小静态 blockout；摄影与人物同时移动、持续受力/支撑转换/遮挡耦合才优先连续预演。不能由单个 contact/high-speed/camera 标签决定。已有匹配动作、方向、速度且经审查的实际素材可直接复用，无须重建；选中视频尚不证明适用，先看 exact source QA 与原速动作。

### 3D Tool Routing

按实际需求在四条路径中选择最轻方案（实证对照见 [Sculta vs Blender Whitebox Benchmark](research/2026-12-25-sculta-vs-blender-whitebox-benchmark.md)，安装校验、安全边界、已验证坑点与未验证风险见 [Sculta v0.5.1 Integration Record](record_for_agent/2026-12-25-sculta-v0.5.1-integration.md)）：

| Path | When to use | Deliverable | Skill loading |
| --- | --- | --- | --- |
| Skip 3D | 稳定对白、简单触碰，或已有经审查匹配素材可复用 | 无新建 3D | 不加载 3D Skill |
| Sculta-only | 静态硬表面/道具/公制空间 blockout、水密性/净空检查、零 GPU 多视角静态 PNG、20 格式 3D 资产清洗与单位/轴归一化 | `.sculta`、`.glb`、静态 PNG | 仅读 `sculta-modeling` |
| Sculta → `.glb` → Blender hybrid | 需要 Sculta 精确硬表面几何或净空校验，同时需要 Blender 相机轨、previs、playblast、骨骼绑定或连续动画 | `.sculta` + `.glb` → `.blend` + clean 参考 | 先读 `sculta-modeling`，再读 `scenario-blender-expert` + 仅所需 Blender 专项 |
| Pure Blender | 已有 `.blend` 场景修改、有机造型、纯相机/staging 预演、骨骼绑定（rigging）或角色/关键帧动画 | `.blend` + playblast / 参考帧 | `scenario-blender-expert` + 仅所需 Blender 专项 |

制作范围以尚未解决的约束为准：只需定布局就不做动画，只需接触/轨迹就不做最终人物美术。导演 animatic 可含定格与 burn-in，模型 motion 输入须是实际连续的 clean playblast；不能把审看宫格或定格 animatic 当连续受力证据。场景、rig、几何优先复用，白模不替代人物身份、材质、声音或最终动态 QA。

制作纯 Sculta 资产或转换时仅读 `sculta-modeling`；Sculta→`.glb`→Blender 混合任务先读 `sculta-modeling`，再读 `scenario-blender-expert` 和当前所需的 Blender 专项。制作纯 Blender 白模时先读 `scenario-blender-expert`；blockout/proxy几何/送视频模型渲染的playblast读 `scenario-blender-blockout`；staging/camera/shots读 `scenario-blender-previs-storyboard`，motion/timing/contact读 `scenario-blender-animation`，确需rig/IK/FK才读 `scenario-blender-rigging`。用最小proxy geometry表达目标，交付可编辑 `.sculta`/`.blend` 和核验后的clean参考。原Shot画幅、镜头、时长及剧情优先于Skill默认值；动作guide须呈现连续动作，不能以定格storyboard冒充。

### 白模与原片如何对照

- **复用测量**　按[资产准备](asset-preparation.md#从白模和原图开始)从同一场景导出相机与主体采样，复用已有渲染、可见面测量和自动选图。动作参考看接触点和支撑转换，表演参考看人物能否察觉触发、何时回应。两者都要看原速片段，二维投影重合无法证明承重。
- **比对首尾参考图**　有透视相机采样时，按[导演排演](director-shot-preflight.md#离线检查)把同一世界坐标系中的近远静物作为 `stage_marks`。统一画幅和裁切，用 `--alignment` 复用独立来源图上已有的同名标记框，在草稿指定的首帧或尾帧参考图上自动匹配。查看 `reference_alignment` 中投影与实测的横坐标偏差（左 0、右 1）。只在缺测或对应不清时补查。遮挡或重复纹理可能误导匹配，不用投影值填补观测。
- **复核原片**　有平移采样且朝向和镜头参数固定的单段侧移，可按[离线复核](director-shot-preflight.md#离线复核)检查近远静点的视差和回摆，另看画面是否按时揭示目标。原片位移从自身首帧算起，用像素记录。遮挡处留空，配对不足时保留 `NOT_EVALUATED`。运镜预设只指定意图，二维观测无法还原完整三维轨迹。

按[参考规划](shot-reference-planning.md)核对所选型号与模式能否接收这些素材。深度和轨迹采样用于排演，不能据此推定模型有对应输入槽位。需要送入连续运动时，核对编译预览里实际绑定的视频、职责和 SHA-256，另查同次请求的发送记录。

### `.glb` Handoff & Static PNG Boundary

- **`.glb` 移交约定**：脚本首行写 `units("m")`，采用右手 Z-up、地面 `z = 0`、主朝向 `-Y`，`inst()` 显式传 `name`、多部件导出必传 `scene=true` / `--scene`，并按 `sculta-modeling` 的精确 IEC 61966-2-1 sRGB → Linear RGB 对照表设置哑光材质以匹配 `bx_blockout.PALETTE` / `NEUTRAL`。禁止使用 Sculta 的 `.blend` bridge（会绕过 `--factory-startup` 与 `bx_blockout` 卫生约定）；统一导出 `.glb` 后在 Blender 5.2.1 经 `bpy.ops.import_scene.gltf` 导入、打 `bx_blockout.TAG`、归入 `BLK_<scene>` 并把 `Base Color` 同步回 `obj.color`（glTF 导入默认保留 `obj.color=[1,1,1,1]`）。用 `bx_audit` 核验硬边导入网格时需在副本先 `remove_doubles(dist=1e-6)` 以避开 glTF 硬边拆点误报。
- **静态 PNG 边界**：`quad`/`wire`/`section`/`scale` 及 `.svg` 仅供评审核对；clean 单视角 PNG 须经主会话（Parent）写入 `Registry` 并通过剧情类 `preview_approval`（`user-preview-approval/1`）后方可进入生产参考。静态 PNG 绝不替代 `motion_camera_video` 或 Per-Shot Post-Media Gate（`video-analysis` MCP）。

### Execution Channels

按任务选择执行通道，无需每次全部调用：

| Channel | Purpose | Selection |
| --- | --- | --- |
| `sculta` MCP | 通过 `eval`、`inspect`、`tx`、`export` 4 个本地工具执行硬表面建模、水密/净空 lint、`.glb` 导出与零 GPU 静态多视角预览（`--root` 限定在仓库根 `/home/reggie/vscode_folder/AI-VIDEO`） | 静态硬表面、公制 blockout、净空检查或零 GPU 静态预览时优先使用；不暴露通配工具。 |
| Local `sculta` CLI | `/home/reggie/.local/share/ai-video/sculta/v0.5.1/sculta` 提供 `sculta convert`（20 格式清洗、单位/轴归一化）与 `sculta lint --json` | 批处理格式转换、清洗或独立命令行检查时使用；仍受仓库路径与无外部副作用边界约束。 |
| `blender` MCP | 通过 `get_scene_info`、`get_viewport_screenshot`、`execute_blender_code` 检查及操作现有Blender会话 | 需要交互制作、视口观察或GUI操作时使用；先只读检查连接及版本，保留可复现脚本，不修改非本任务对象。 |
| Local headless Blender | 脚本建模、动画、批量渲染和重开核验 | 无需GUI的白模可直接使用，遵循expert的factory-startup、错误退出及版本检查；不要求先启动live MCP。 |
| `blender_agent_studio` MCP | `blender_version`、`blender_inspect_asset`、`blender_render_evidence` 提供版本、独立进程资产检查及标准视图证据 | 需要对应验证时调用；它不接管live场景编辑，也不代替exact参考视频及生成结果的QA。 |

`scenario-blender-*` Skills的制作方法按项目合同复用；其中 `scenario-blender` 的 `execute_python` 等专属工具不能直接当作现有 `blender` MCP调用。执行前核对当前工具schema，适用的本地 `bpy` 操作经上述通道执行；Scenario专属报价、生成和上传流程不作为白模前置条件，不因Skill存在而新增MCP或外部服务。

MCP工具可见不等于Blender实例已连接；连接失败须报告，未开始执行的普通本地任务可明确选择headless。写入或渲染请求timeout/UNKNOWN时先核对进程、文件及执行结果，不在另一通道盲重跑；不同时通过不同通道写同一资产。

Blender/Sculta负责参考资产制作，不替代现有Provider、`ResolvedTimeline`或HyperFrames最终renderer。白模与工程检查不保证模型服从，仍须沿原逐镜Gate验收exact输出；不因存在白模或Sculta能力而重做已验收素材或搭建新基础设施。
