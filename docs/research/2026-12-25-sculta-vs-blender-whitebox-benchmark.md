# Sculta v0.5.1 vs. Headless Blender 5.2.1 LTS — Whitebox Modeling & Round-Trip Benchmark

- **Date**: 2026-12-25
- **Scope**: 工具链性能、内存占用、脚本复杂度、`.glb` → Blender 5.2.1 往返保真度与混合工作流（playblast 盈亏平衡）实测基准。
- **Raw artifacts**: 原始脚本、JSON 数据、`.glb`、PNG、MP4 在完成核对后位于临时目录 `/tmp/sculta-bench-20261225/` 并已于归档后清理。
- **Evidence Boundary**: 仅覆盖工具链 / 几何体 / 静帧预览 / Workbench playblast 基准；**`NOT_EVALUATED`**：视频模型遵循度（video-model obedience）、最终渲染画质、成片观感或 Production 验收。

---

## 1. Host Environment & Tool Metadata

| Item | Value |
| --- | --- |
| OS / Kernel | Ubuntu 24.04 (`Linux reggie-MS-7D48 7.0.0-42-generic #42~24.04.1-Ubuntu SMP PREEMPT_DYNAMIC x86_64`) |
| CPU | `Intel(R) Core(TM) Ultra 7 265K` |
| RAM | `93 GiB` total (`47 GiB` available during run) |
| Sculta CLI | `/home/reggie/.local/share/ai-video/sculta/v0.5.1/sculta` (`sculta 0.5.1`, pure-Rust headless) |
| Sculta Archive SHA-256 | `21dab1a66b001a521b266c1b82877d50501f5e684f0ff15185d5ae989104d10d` |
| Sculta Binary SHA-256 | `d3bc1158380f010875fdbbeee04011630f69a3f8369b557be520b28473fac797`（7,346,184 bytes） |
| Blender | `/home/reggie/.local/bin/blender` (`Blender 5.2.1 LTS`, build `2026-08-25`, commit `9e2066aef7ef`) |
| Blender Flags | `-b --factory-startup --python-exit-code 1`（`DISPLAY=:1` 存在；`glxinfo` 未安装） |
| Helper APIs | `bx_audit.py` v0.1, `bx_blockout.py`, `bx_review.py` v0.1 |
| Measurement | 每项 **3 次独立新进程（fresh-process）**；墙钟时间 `time.perf_counter_ns()`（ms），峰值 RSS `/usr/bin/time -v`（MiB） |

---

## 2. Script Complexity Comparison

| Scenario / Script | Total Lines | Effective LOC | Bytes | Words | Approx Tokens (`chars/4`) |
| --- | ---: | ---: | ---: | ---: | ---: |
| S1 `s1_subway_bay.sculta` | 110 | **82** | 6,451 | 1,009 | ~1,613 |
| S1 `s1_subway_bay_blender.py` | 204 | **176** | 9,217 | 1,194 | ~2,304 |
| S2 `s2_headlight_unit.sculta` | 71 | **49** | 3,992 | 490 | ~998 |
| S2 `s2_headlight_unit_blender.py` | 169 | **150** | 7,379 | 747 | ~1,845 |
| S3 `s3_warehouse_env.sculta` (Path B Stage 1) | 59 | **39** | 2,879 | 448 | ~720 |
| S3 `s3_warehouse_path_a.py` (Pure Blender) | 106 | **91** | 5,046 | 576 | ~1,262 |
| S3 `s3_warehouse_path_b.py` (Path B Stage 2) | 86 | **73** | 3,580 | 320 | ~895 |

> 说明：S1/S2 中 Sculta 脚本有效代码行仅为等价原生 Blender `bpy` 脚本的 **46.6%**（S1: 82 vs 176）与 **32.7%**（S2: 49 vs 150），token 估量减少约 **30%–46%**。但 S3 混合路径（Stage 1 + Stage 2 = 39 + 73 = 112 行）因为包含了 glTF 导入、`bx_blockout.TAG` 打标和 `obj.color` 镜像垫片，总行数略高于纯 Blender（91 行）。若将导入/打标/镜像沉淀为共享 helper，Stage 2 可明显瘦身。

---

## 3. Three-Scenario Performance Benchmark (3 Fresh Runs: Median [Min–Max])

### Scenario 1: `jieshi_subway_door_bay` (`6.0 × 2.8 × 2.35 m`, 建筑空间与可达性核验)

| Task | Wall Time (ms) | Peak RSS (MiB) | Output Size |
| --- | ---: | ---: | ---: |
| **Sculta** build + `.glb` (`--scene --strict --critique`) | **10.80** [10.33–14.30] | **6.56** [6.56–6.56] | 103.1 KiB |
| **Blender** build + `.glb` (`bpy.ops.export_scene.gltf`) | 544.59 [542.07–559.10] | 306.86 [306.12–307.70] | 85.3 KiB |
| *S1 build + `.glb` ratio (Blender / Sculta)* | ***50.4× faster*** | ***46.8× lower RSS*** | — |
| **Sculta** build + `.glb` + 1024px quad PNG | **17.45** [17.37–17.96] | **16.53** [16.48–16.53] | 74.9 KiB PNG |
| **Sculta** render-only 1024px quad PNG | **14.05** [13.71–14.36] | **15.71** [15.57–15.72] | — |
| **Blender** build + `.glb` + 1024px quad PNG (Workbench) | 2,058.91 [2,033.20–2,370.93] | 734.36 [732.41–799.66] | 679.9 KiB PNG |
| *S1 build + `.glb` + quad PNG ratio (Blender / Sculta)* | ***118.0× faster*** | ***44.4× lower RSS*** | — |

- **Sculta `--strict --critique` & 净空核验**:
  - 全部 `18 / 18` 具名部件 `watertight: true`（0 non-manifold edges, 0 boundary edges, 0 degenerate faces）。
  - `assert grounded(REF_figure_178, z=0.0, tol=1e-4)`、`assert grounded(REF_figure_165, z=0.0, tol=1e-4)` 全部通过。
  - 1.78 m 人偶头顶（`z=1.78 m`）至顶部 LED 灯箱下沿（`z=2.02 m`）净空实测 **`0.24 m`**（满足 `assert clearance >= 0.20`）。
  - `--critique` 输出 `clean: false`、`26` 条警告（`17 PART_INTERSECTION`, `3 FLOATING_SHELL`, `3 EXTREME_ASPECT`, `3 THIN_WALL`）：如实捕获了草案中立柱穿 LED 灯箱、天花板与墙体交叠、人偶双臂未 overlap 躯干等几何细节问题。

### Scenario 2: `ninebot_scooter_headlight_unit` (硬表面电商主道具, ≥10 布尔/倒角)

| Task | Wall Time (ms) | Peak RSS (MiB) | Output Size |
| --- | ---: | ---: | ---: |
| **Sculta** build + `.glb` (`--scene --strict --critique`) | **13.29** [12.93–13.36] | **6.71** [6.71–6.71] | 117.4 KiB |
| **Blender** build + `.glb` (+ `bx_audit` JSON) | 593.29 [590.62–595.66] | 314.36 [312.21–314.74] | 97.0 KiB |
| *S2 build + `.glb` ratio (Blender / Sculta)* | ***44.6× faster*** | ***46.8× lower RSS*** | — |
| **Sculta** build + `.glb` + 1024px quad PNG | **20.29** [20.20–20.64] | **16.71** [16.70–16.71] | 92.5 KiB PNG |
| **Blender** build + `.glb` + 1024px quad PNG (Workbench) | 2,643.87 [2,199.44–2,967.03] | 733.30 [730.66–733.60] | 641.0 KiB PNG |
| *S2 build + `.glb` + quad PNG ratio (Blender / Sculta)* | ***130.3× faster*** | ***43.9× lower RSS*** | — |
| **Sculta** render-only 1024px iso PNG | **20.10** [19.84–20.37] | **13.34** [13.34–13.34] | 145.0 KiB PNG |
| **Blender** build + `.glb` + 1024px iso PNG (Workbench) | 1,582.94 [1,581.39–1,586.42] | 741.59 [740.46–742.75] | 658.1 KiB PNG |
| *S2 iso PNG ratio (Blender build+GLB+iso / Sculta render-only, 非对称参考)* | ***78.8× faster*** | ***55.6× lower RSS*** | — |

- **视觉预览差异**: Sculta 的零 GPU 软件光栅图（`s2_sculta_quad1024.png` / `s2_sculta_iso1024.png`）带锐利轮廓线、四视图标注与准确材质色块，极适合代理快速核验倒角、孔位与比例；Blender Workbench `matcap` 默认单色灰泥，需额外配置 `color_type='MATERIAL'` 与灯光/背景才能区分部件角色。
- **Sculta `--strict --critique`**: `8 / 8` 部件 `watertight: true`，`0` floating shells，`0` thin walls，`7` 条 `PART_INTERSECTION` 提示均为预期装配穿插（夹具包把横、灯罩嵌立管、透镜嵌灯槽）。

### Scenario 3: `warehouse_corridor_blockout_handoff` (`34 × 20 × 7 m`, 2 s / 48 f 720p H.264 Workbench Playblast)

| Path / Stage | Wall Time (ms) | Peak RSS (MiB) | Output Size |
| --- | ---: | ---: | ---: |
| **Path B — Stage 1** (Sculta `ENV_*`/`PRP_*` → `.glb`) | **4.25** [4.19–4.90] | **5.18** [5.18–5.18] | 25.8 KiB `.glb` |
| **Path A** (Pure Blender setup + `B.audit_*`, no MP4) | **406.49** [405.56–413.74] | **290.17** [289.64–293.64] | — |
| **Path B — Stage 2** (Blender import + `TAG` + setup + `B.audit_*`, no MP4) | 445.33 [444.33–456.59] | 300.82 [300.17–300.93] | — |
| **Path B Total (S1 + S2, no MP4)** | **449.58** (+43.09 ms vs Path A) | max 300.82 | — |
| **Path A** (End-to-end w/ 48f 1280×720 H.264 MP4) | **1,640.64** [1,629.82–1,887.12] | **825.01** [824.30–894.38] | 187.6 KiB MP4 |
| **Path B — Stage 2** (Import + w/ 48f 1280×720 H.264 MP4) | 1,639.91 [1,625.22–1,646.48] | 834.66 [834.56–834.73] | 187.1 KiB MP4 |
| **Path B Total (S1 + S2, w/ 48f playblast)** | **1,644.16** (+3.52 ms vs Path A) | max 834.66 | — |

- **Streams 校验 (`ffprobe`)**: Path A 与 Path B 输出均为 `h264`, `1280×720`, `24/1 fps`, `48 frames`, `2.000 s`；第 24 帧对比（`path_a_f24.png` vs `path_b_f24.png`）构图、倒角、人物和材质色几乎像素一致。
- **`bx_blockout.audit_*` 验收结果**: Path A 与 Path B 均全绿：`frames=[]`, `cuts.problems=[]`, `framing=[]`, `occlusion=[]`, `ground_figs=[]`, `ground_crates=[]`, `intersections=[]`。
- **盈亏平衡分析**: 当任务需要进入 Blender 做角色动画、轨道相机与 H.264 playblast 时，Blender 进程启动（~350–400 ms）与 48 帧编码（~1.2 s）占绝对主导；Sculta Stage 1 仅耗 `4.25 ms`（占总耗时 `0.26%`），端到端与纯 Blender **几乎持平（+3.52 ms / +0.2%）**。混合方案的价值主要在于**Stage 1 阶段的多轮几何迭代与静态审图（每轮 4–20 ms，免启动 Blender）**，而非减少最终 playblast 时间。

---

## 4. Empirical `.glb` → Blender 5.2.1 Round-Trip Fidelity

### 4.1 Geometry, Grounding & Naming Preservation

| Scenario | Sculta Named Parts | Blender Imported Meshes | Exact Name Match | Max BBox Error (m) | Grounding `z_min` (m) | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| S1 `subway_bay` | 18 | 28 | 18 / 18 (100%) | **`2.09e-7`** | `-0.120000` (floor slab top `0.000`) | 10 个 `inst()` 展开为 `PRP_strap_L_0..3`, `PRP_strap_R_0..5` |
| S2 `headlight_unit` | 8 | 8 | 8 / 8 (100%) | **`1.31e-7`** | **`0.000000`** | 目标 `< 1e-4 m`，远超要求 |
| S3 `warehouse_env` | 6 | 37 | 6 / 6 (100%) | **`1.22e-4`** | `-0.300000` (floor slab top `0.000`) | 31 个 `inst()` 展开为 `ENV_col_*`, `ENV_pil_*`, `PRP_crate_*`；`ENV_wall_back`（34 m 跨度）因 float32 节点/dedup 精度误差为 `0.122 mm`（相对误差 `3.6e-6`） |

> **命名提示**: 若 `inst(proto, at=[...])` 未显式传 `name="..."`，Sculta 默认用 `<proto去掉前导下划线>_<i>` 命名（如 `crate_proto_0`），会丢失 `PRP_`/`ENV_` 前缀；传入 `name="PRP_crate_N"` 后即可完整保留前缀（如 `PRP_crate_N_0`），与 `bx_blockout.state_audit` 兼容。

### 4.2 Color-Space Round-Trip Probe (`mat(color=...)` → `.glb` → Blender `Principled BSDF`)

实测确认：**Sculta 将 `mat(..., color=(r,g,b))` 视作 sRGB，并在导出 `.glb` 时执行 sRGB → Linear 转换**。

| Test Material | Input passed to Sculta `mat()` | Target Linear RGB (`bx_blockout`) | Blender `Principled BSDF Base Color` (Linear) | Max Δ vs Target |
| --- | --- | --- | --- | ---: |
| `MAT_prompt_red` | `(0.906, 0.249, 0.249)` *(prompt 表)* | `(0.800, 0.050, 0.050)` | `(0.799338, 0.050477, 0.050477)` | `0.000662` |
| `MAT_prompt_blue` | `(0.249, 0.460, 0.931)` *(prompt 表)* | `(0.050, 0.180, 0.850)` | `(0.050477, 0.178868, 0.850156)` | `0.001132` |
| `MAT_prompt_neu` | `(0.680, 0.680, 0.680)` *(prompt 表)* | `(0.420, 0.420, 0.420)` | `(0.420033, 0.420033, 0.420033)` | `0.000033` |
| `MAT_exact_red` | `(0.906332, 0.247801, 0.247801)` *(IEC 精确)* | `(0.800, 0.050, 0.050)` | `(0.800001, 0.050000, 0.050000)` | **`0.000001`** |
| `MAT_exact_blue` | `(0.247801, 0.461356, 0.930925)` *(IEC 精确)* | `(0.050, 0.180, 0.850)` | `(0.050000, 0.180000, 0.850001)` | **`0.000001`** |
| `MAT_exact_neu` | `(0.679976, 0.679976, 0.679976)` *(IEC 精确)* | `(0.420, 0.420, 0.420)` | `(0.420000, 0.420000, 0.420000)` | **`0.000000`** |
| `MAT_lin_red` *(反例)* | `(0.800, 0.050, 0.050)` *(误传 linear)* | `(0.800, 0.050, 0.050)` | `(0.603827, 0.003936, 0.003936)` | `0.196173` ❌ |
| `MAT_lin_blue` *(反例)* | `(0.050, 0.180, 0.850)` *(误传 linear)* | `(0.050, 0.180, 0.850)` | `(0.003936, 0.027212, 0.692071)` | `0.157929` ❌ |
| `MAT_lin_neu` *(反例)* | `(0.420, 0.420, 0.420)` *(误传 linear)* | `(0.420, 0.420, 0.420)` | `(0.147319, 0.147319, 0.147319)` | `0.272681` ❌ |

- **Prompt 调色板微小四舍五入差异**: 按精确 IEC 61966-2-1 公式，线性 `0.05 → sRGB 0.247801`（三位小数应为 `0.248`，而非 `0.249`），线性 `0.18 → sRGB 0.461356`（应为 `0.461`，而非 `0.460`）。
- **Blender 5.2.1 `bpy.ops.import_scene.gltf` 的 `obj.color` 行为**: 导入后 `mat.diffuse_color` 会正确镜像 `Principled BSDF Base Color`，但 **`obj.color` 仍保留默认值 `[1.0, 1.0, 1.0, 1.0]`**。若在 `SOLID` + `color_type="OBJECT"` 视图下审看，必须由导入垫片把材质 `Base Color` 同步回 `obj.color`。

### 4.3 `bx_audit` Comparison (S2: Raw Sculta `.glb` vs. Welded `.glb` vs. Native `bpy`)

| Part | Raw Sculta `.glb` (`verts / bloop / dup / si`) | After `remove_doubles(1e-6)` (`verts / bloop / dup / nm / flip / si`) | Native `bpy` (`verts / ngons / dup / nm / si`) |
| --- | --- | --- | --- |
| `ENV_stand_plate` | 40 / 10 / 40 / 2 | 12 / **0 / 0 / 0 / 0 / 0** | 12 / 0 / 0 / 0 / 0 |
| `HERO_brake_L` | 318 / 58 / 314 / 7 | 105 / **0 / 0 / 0 / 0 / 0** | 110 / **19** / **2** / 0 / 0 |
| `HERO_brake_R` | 316 / 58 / 314 / 12 | 103 / **0 / 0 / 0 / 0 / 0** | 109 / **19** / **2** / 0 / 0 |
| `HERO_display_bezel` | 124 / 16 / 120 / 1 | 56 / **0 / 0 / 0 / 0 / 0** | 58 / **6** / 0 / 0 / 0 |
| `HERO_handlebar` | 432 / 42 / 432 / 5 | 192 / **0 / 0 / 0 / 0 / 0** | 344 / **10** / 0 / 0 / 0 |
| `HERO_headlight_cowl` | 336 / 32 / 308 / 5 | 144 / **0 / 0 / 0 / 0 / 0** | 135 / **21** / 0 / 0 / 0 |
| `HERO_lens` | 96 / 26 / 96 / 8 | 24 / **0 / 0 / 0 / 0 / 0** | 24 / 0 / 0 / 0 / 0 |
| `HERO_stem` | 371 / 16 / 272 / 8 | 225 / **0 / 0 / 0 / 0 / 0** | 220 / **17** / **50** / 0 / 0 |

> **关键兼容性发现（避免误报）**: glTF 导出硬边平面着色时会沿锐边拆分顶点法线，导致 `bx_audit` 在未焊接（unwelded）导入网格上将每张面视为独立开边界（`bloop > 0`）、将共享角点误报为 `duplicate_verts`，并因 `BVHTree.overlap` 仅跳过共享顶点索引的邻面而将共边邻面误报为 `self_intersections`。执行 `bmesh.ops.remove_doubles(dist=1e-6)`（或在审计前于临时 `bmesh` 拷贝上焊接）后，**全部 8/8 部件均达成 `0 boundary_loops`, `0 duplicate_verts`, `0 non_manifold_edges`, `0 flipped_faces`, `0 self_intersections`, `0 ngons`**。唯一剩余的 `6+ valence` 告警是三角化 CAD 硬表面相对于 `bx_audit` 四边面角色拓扑校准值的预期差异。

---

## 5. Additional Observed Compatibility Quirks

1. **Sculta 宏必须单行**: `def name(a, b=1) = expr`；多行 Python 风格 `def f():` 会报错并提示单行语法。
2. **Sculta `inst()` 默认命名**: 必须显式指定 `name="ENV_..."` / `name="PRP_..."`，否则会回退到原型变量名（丢失语义前缀）。
3. **Sculta `ENV_wall_back` 大跨度误差**: 34 m 场景中实测 `1.22e-4 m`（刚过 `1e-4 m` 阈值 `0.022 mm`）；S1/S2 等常规尺寸（≤6 m）误差均在 `1e-7 m` 量级。
4. **`bx_blockout` 自定义属性守卫**: Blender 导入的 `.glb` 物体/材质默认没有 `bx_blockout` 自定义属性；若后续由 `bx_blockout` 复用或校验，需在导入垫片中补打 `obj[B.TAG] = True`。

---

## 6. Conclusion & Recommended Routing

- **Sculta 压倒性优势（建议首选）**:
  - 静态建筑壳体、空间净空/可达性核验（`optional_static`）、多布尔/倒角硬表面道具（`product_object`）、代理高频迭代审图：构建 + `.glb` 快 **44.6×–50.4×**，1024px 四视图预览快 **118×–130×**，峰值 RSS 低 **43.9×–55.6×**（5–17 MiB vs 307–742 MiB），有效代码少 **53%–67%**，自带零 GPU 轮廓渲染、`--strict` 水密校验与 `assert clearance()/grounded()`。
- **混合路径（Sculta → `.glb` → Blender 5.2.1）**:
  - 需要 `FIG_` 骨骼/关键帧动画、`B.rail_camera`、动态 `B.audit_*` 与 720p H.264 Workbench playblast 时，混合路径端到端耗时与纯 Blender 基本持平（`+3.52 ms`），却能把前置几何迭代留在 4–20 ms 的 Sculta 循环中。落地时应提供薄导入垫片：补打 `bx_blockout.TAG`、将 `Base Color` 镜像到 `obj.color`、文档化 sRGB 输入约定（禁止传 linear RGB）、并对 `.glb` 网格在审计时做临时 `remove_doubles(1e-6)`。
- **纯 Blender 适用场景**:
  - 角色绑定/蒙皮、四边面变形拓扑（需过 `bx_audit` 角色标准）、有机雕刻、仅依赖已有 `.blend` 场景与简单 `B.box` 的一次性短镜头。

---

## 7. Evidence Boundary

- 本报告证明的范围：**工具链运行耗时、Peak RSS、代码量、`.glb` 几何/命名/颜色往返精度、`bx_audit`/`bx_blockout` 兼容性与 playblast 流参数**。
- **`NOT_EVALUATED`**:
  - 白模参考图/playblast 对实际视频生成模型（Seedance / H3 / Vidu 等）的镜头/构图/空间遵循度；
  - 最终成片画质、主观观感与用户审片认可；
  - `sculta-mcp` 长驻服务模式吞吐与本仓库正式 Production Contract 接入验收。
