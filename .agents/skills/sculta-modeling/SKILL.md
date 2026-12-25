---
name: sculta-modeling
description: "Use for headless pure-Rust hard-surface 3D modeling, metric spatial/prop blockouts, watertightness/clearance inspection, 3D format conversion, static multi-view PNG reference renders and .glb handoff to Blender via Sculta. Not for character rigging, skeletal/keyframe animation, camera-rail playblasts, organic sculpting, story/shot design or video Provider selection/submission."
---

# Sculta Hard-Surface Modeling & Static Blockout

本项目先按 [Blender routing](../../../docs/blender-routing.md) 和 [Shot Reference Plan](../../../docs/shot-reference-planning.md) 判断制作工具与收益：仅在需要硬表面几何、公制空间/道具 blockout、水密性/净空检查、多格式 3D 清洗归一化或零 GPU 静态多视角参考图时使用 Sculta。Sculta 仅作本地 advisory 资产准备（`runtime_skill_calls = 0`），不选择或提交视频 Provider，也不直接写入 `Manifest` / `Registry`。

## Execution Channels

- **`sculta` MCP**（仅暴露以下 4 个本地工具，启动参数 `--root /home/reggie/vscode_folder/AI-VIDEO` 已在 `sculta 0.5.1` 实测阻止越界写入）：
  - `eval`：执行脚本、构建几何与材质（导出前用 `eval(strict=true)`）。
  - `inspect`：几何/水密/净空/规范检查（导出前用 `inspect(lint=true)`）。
  - `tx`：事务化场景变更与状态查询。
  - `export`：导出 `.sculta`、`.glb` 与静态 PNG/SVG 预览。
- **Local CLI**：`/home/reggie/.local/share/ai-video/sculta/v0.5.1/sculta`（`sculta 0.5.1`）。
  - `sculta convert`：支持 20 种 3D 格式的资产清洗、单位与坐标轴归一化。
  - `sculta lint --json`：独立命令行几何与规范检查。

执行前确认任务输出路径位于 `--root` 内；出现越界报错、校验失败或结果 unknown 时立即停止并汇报，不绕过 `--root` 限制，也不盲目重试。

## Metric & Coordinate Contract

所有 `.sculta` 脚本遵循以下公制与命名约定：

- **单位声明**：脚本首行必须写 `units("m")`。
- **坐标系**：右手 Z-up，地面位于 `z = 0`，主体默认朝向 `-Y`。
- **角色前缀**：`ENV_`（环境）、`PRP_`（道具）、`HERO_`（主角/核心物体）、`REF_`（比例参照物）。
- **辅助体**：CSG 布尔运算用辅助实体以下划线 `_` 开头（如 `_cut_window`），避免混入最终导出语义。
- **实例化命名与宏**：调用 `inst()` 必须显式传入 `name="ENV_..."` / `"PRP_..."`（否则 glTF 节点名会退回原型变量名）；`Sculta-Pipe` 宏定义必须为单行 `def f(a=1) = expr`。
- **多部件导出/渲染**：多部件场景必须显式传 `scene=true`（MCP）或 `--scene`（CLI），防止只导出单个激活体。

## sRGB → Linear RGB Material Parity

Sculta 将 `mat(..., color=(r, g, b))` 视为 **sRGB**，并在 `.glb` 导出时转为 linear RGB（实测直接传 linear 会导致明显变暗，最大误差 `0.158–0.273`；使用精确 IEC 61966-2-1 sRGB 后 `Principled BSDF Base Color` 误差 `≤ 1e-6`）。材质采用哑光设置 `metallic=0.0, roughness=0.85`，与 `bx_blockout.PALETTE` / `NEUTRAL` 保持颜色一致（实证对照见 [Sculta vs Blender Whitebox Benchmark](../../../docs/research/2026-12-25-sculta-vs-blender-whitebox-benchmark.md)）：

| Material | Linear RGB (`bx_blockout`) | sRGB (Sculta, IEC 61966-2-1) |
| --- | --- | --- |
| `MAT_HERO_red` | `(0.80, 0.05, 0.05)` | `(0.906, 0.248, 0.248)` |
| `MAT_HERO_blue` | `(0.05, 0.18, 0.85)` | `(0.248, 0.461, 0.931)` |
| `MAT_HERO_green` | `(0.05, 0.60, 0.12)` | `(0.248, 0.798, 0.381)` |
| `MAT_HERO_yellow` | `(0.90, 0.72, 0.04)` | `(0.955, 0.865, 0.221)` |
| `MAT_HERO_purple` | `(0.50, 0.07, 0.78)` | `(0.735, 0.293, 0.896)` |
| `MAT_HERO_cyan` | `(0.04, 0.75, 0.80)` | `(0.221, 0.881, 0.906)` |
| `MAT_ENV_neutral` | `(0.42, 0.42, 0.42)` | `(0.680, 0.680, 0.680)` |

## Pre-Export Gate

交付任何 `.glb` 或参考 PNG 前，顺序完成：

1. `eval(strict=true)`：无语法/求值警告或隐式单位退回。
2. `inspect(lint=true)`（或 CLI `sculta lint --json`）：确认 `WT=ok NM=0 B=0`（水密、无非流形边、无边界洞），完成净空（clearance）与贴地（grounded）检查；要求 0 findings，若确有保留项须书面说明理由。
3. 保存可复现源文件 `.sculta`、导出 `.glb`（`scene=true`）及核验后的静态 PNG 预览，记录尺寸边界框、材质与已知限制。

## Blender 5.2.1 `.glb` Handoff Protocol

需要继续做相机轨、previs、绑定或动画时，通过 `.glb` 移交 Blender：

- **禁止**使用 Sculta 的 `.blend` bridge（它会绕过 `--factory-startup` 与 `bx_blockout` 场景卫生规范）。
- 在 Blender 5.2.1 中使用 `bpy.ops.import_scene.gltf` 导入导出的 `.glb`。
- 按 `bx_blockout.TAG` 标记导入对象，归入 `BLK_<scene>` 集合层级。
- 将材质 `Principled BSDF` 的 `Base Color` 同步回 `obj.color`（实测 Blender 5.2.1 `import_scene.gltf` 会将 `obj.color` 留在 `[1, 1, 1, 1]`，不同步会导致 Solid `OBJECT` 视图丢失身份色）。
- 复核包围盒尺寸（米，注意大尺度场景 glTF float32 量化误差，实测 34 m 墙体约 `1.22e-4 m` / 相对 `3.6e-6`）、地面贴合（`z = 0`）并执行 `bx_audit`。注意 glTF 会沿硬边切分顶点，直接对原始导入网格跑 `bx_audit` 会出现 `boundary_loops`/`duplicate_verts`/`self_intersections` 误报；核验拓扑时须先在副本上执行 `bmesh.ops.remove_doubles(dist=1e-6)`（实测三角化硬表面的 `6+ valence` 提示属预期，不同于角色四边面重拓扑基线）。

## Static PNG Boundary

- `quad`、`wire`、`section`、`scale` 视图及 `.svg` 输出**仅供评审/核对**，不得作为干净的参考图直接送入视频生成。
- clean 单视角 PNG 仅在主会话（Parent）写入 `Registry` 并经剧情类 `preview_approval`（`user-preview-approval/1`）封存批准后，才可进入生产参考包。
- 静态 PNG **绝不能**替代 `motion_camera_video`（连续运镜/动作白模）或 Per-Shot Post-Media Gate（`video-analysis` MCP 对 exact MP4 的逐镜裁决）。

## Known Quirks & Reference Record

- **常见语法/变换坑点**：`bevel("all", r)` 须传字符串选择器；`rot(...)` 默认绕世界原点，偏移部件须先旋转再 `move(...)`。
- **交互审批**：项目级 `sculta` MCP 仅注册于 `.mcp.json` 与 `.codex/config.toml`；在 Codex / Claude Code 中首次调用需交互批准（非交互 `codex exec` 会拒绝工具调用）。
- **完整基准与排查记录**：遇到安装校验、`--root` 沙箱边界、`.glb` → Blender 5.2.1 导入垫片、路由排查或实测数据时，直接查阅 [Sculta v0.5.1 Integration Record](../../../docs/record_for_agent/2026-12-25-sculta-v0.5.1-integration.md) 与 [Sculta vs Blender Whitebox Benchmark](../../../docs/research/2026-12-25-sculta-vs-blender-whitebox-benchmark.md)。
- **遇错修复与回写闭环**：遇到 Sculta/Blender 异常或与预期不符时，先查本 Skill 与上述记录（或用 `retrieve-ai-video-memory` 检索 `experience`/`all`）。属于**确定性工具、脚本或 `.glb` 交接缺陷**时，在当前任务有界范围内直接诊断并修复（不得绕过 `--root`、`preview_approval`、Per-Shot Post-Media Gate 或对 `unknown` 盲重试），以实测输出（`eval(strict=true)`、`inspect(lint=true)`、Blender `bx_audit` 或相关离线测试）验证后，经 `record-ai-video-session` 更新集成记录（同步修正已过期的 `NOT_EVALUATED`/坑点）及受影响的 workflow owner（本 Skill / `docs/blender-routing.md`），经 Harness 验证并提交；后续 `scripts.agent_memory search` 会自动增量刷新索引。属于**跨实验模型质量规律**（如视频模型对白模服从度结论）时，先写入有界实证，再由 `distill-ai-video-learning` 自动评估并经用户明确 `Confirm` 后才允许改写 Skill/Policy/Gate。
