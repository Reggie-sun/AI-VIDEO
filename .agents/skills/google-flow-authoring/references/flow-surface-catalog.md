# Google Flow Surface Catalog (Live Calibrated 2026-12-25)

本表基于 2026-12-25 在已登录 `https://flow.google.com/`（简体中文界面 `hl=zh-CN`，`ULTRA` 档位）进行的 **0 积分、纯只读实盘巡检**。禁止记录邮箱、token、cookie 或其他隐私信息；点数余额与刷新时间仅作该时点快照，每次执行前须以界面实时读数为准。

## Calibration Snapshot

- **校准日期**：`2026-12-25`
- **订阅档位**：`ULTRA`（观察快照：`25,050 个 Google Flow 点数`，刷新时间 `1月17日09:10`；`可见水印` 开关观测为 `OFF`，未改动）
- **最近观察到的更新日志（`https://flow.google.com/changelogs`）**：
  - `12/4/2026` — `Side-by-side Tools and more aspect ratios for image generation`
  - `11/19/2026` — `Faster Flow Agent and smarter search in your projects`
  - `11/5/2026` — `Introducing Omni 1.2!`
  - `11/2/2026` — `Easier asset management: undo, collections, and more!`
- **空项目说明**：巡检时账户无既有项目，仅打开 1 个空白工作区（未生成、未扣费）以核验 Surfaces 3–7。

## Surface 1: Dashboard (`https://flow.google.com/?pli=1`)

- 登录态信号：顶部/右上 `账号详情`（含 `ULTRA` 标识）、`+ 新建项目`、`快速流程`、`项目`、`学院`、无 `Sign in`。
- `更多选项` 菜单：`常见问题解答`、`Flow Music`、`Flow TV`、`关于 Flow`、`学院`、`发送应用反馈`、`举报法律问题`、`隐私权声明`、`帮助改进 Flow`、`删除所有项目`。
- 推广横幅：`A more powerful Flow` (`EARLY ACCESS · GOOGLE AI ULTRA`)、`Introducing Nano Banana 3`、`Meet the new image editor`、`Layers and SVGs in Flow Tools`。

## Surface 2: Changelogs (`https://flow.google.com/changelogs`)

- 2026 下半年关键条目：`12/4/2026`（Side-by-side Tools & more aspect ratios）、`11/19/2026`（Faster Flow Agent & smarter search）、`11/5/2026`（Introducing Omni 1.2!）、`11/2/2026`（undo & collections）、`9/15/2026`（Flow on iOS）、`8/26/2026`（Omni 360p）、`6/30/2026`（Community Tools Market & Nano Banana 2 Lite）、`6/10/2026`（Gemini Omni Pricing Update & Omni Frames to Video）、`5/19/2026`（Agent, Google Flow Tools, Gemini Omni Flash）、`4/10/2026`（Veo 3.1 Lite - Lower Priority in Ultra）、`3/30/2026`（Veo 3.1 Lite）。

## Surface 3: Project Workspace (`/project/<id>`)

- **宽屏桌面导航（`项目导航`）**：`前往首页`、可编辑项目标题、`所有媒体` + `创建集合` (`+`)、`对话` (`/chat/new`) + `发起新对话` (`+`)、`工具` (`/tools`) + `创建工具` (`+`)、`账号详情` (`Ultra`)、`回收站` (`/trash`)、`设置`、`收起`。
- **媒体工具栏**：`搜索`、`所有媒体`、`角色`、`场景`、`高级过滤器`、`图块网格大小`（`中`）、`查看模式`；紧凑布局顶部另有 `添加媒体菜单`（`上传`、`新建集合`、`创建角色`）、`更多选项`（含 `下载项目`、`查看所有更新日志` 等）、`过滤和排序选项`（类型：`图片`/`视频`/`集合`/`角色`；宽高比：`横向`/`纵向`/`自由格式`；来源：`已生成`/`已上传`/`收藏`；时长：`3 秒`–`15 秒`；分辨率：`720p`/`360p`/`2K`/`1K`）。
- **Flow Agent（`对话` / `/chat/new`）**：输入框占位提示支持 `@` 添加媒体、`/` 直接撰写提示词（手动直写模式）。`智能体设置` 包含：
  - `生成前先确认`：`始终`（默认）/ `永不`（`AI-VIDEO` 内保持 `始终`）；
  - `图片默认设置`：`🍌 Nano Banana 3, 16:9, 2 个输出`；
  - `视频默认设置`：`Omni 1.2 Flash, 16:9, 1 个输出`；
  - `模式`：`标准`（`Powered by Gemini Hydrogen`）/ `深度思考`（`Powered by Gemini Neon`）。

## Surface 4: Generation Settings (Manual Mode, `设置触发器`)

### 4.1 Image Mode (`图片`)

- **14 种宽高比**：`8:1`、`4:1`、`21:9`、`16:9`、`3:2`、`4:3`、`5:4`、`1:8`、`1:4`、`9:16`、`2:3`、`3:4`、`4:5`、`1:1`。
- **输出数量**：`x1`、`x2`（默认）、`x3`、`x4`。
- **3 个可用模型（Ultra 单次 `x1` 实盘读数）**：

| 模型名称 | 分辨率 | 思考等级 | `x1` 点数 | 备注 |
| --- | --- | --- | --- | --- |
| `🍌 Nano Banana 3`（默认） | `1K` / `2K`（默认） | `低` / `中`（默认）/ `高` | **`0 个点数`** | 支持原生 2K 与真实透明背景；`1K`/`2K` 均 0 点 |
| `🍌 Nano Banana 2.1` | — | `低` / `中` / `高`（默认） | **`0 个点数`** | 无分辨率切换 |
| `🍌 Nano Banana 2 Lite` | — | — | **`0 个点数`** | 轻量草图 |

- **已下线（2026-12-25 不在列表）**：`Nano Banana Pro`。

### 4.2 Video Mode (`视频`)

- **视频类型**：`素材`（Ingredients，默认）与 `帧`（Frames，显示 `开始`、`交换第一帧和最后一帧`、`结束` 槽位）。
- **宽高比**：`16:9`、`9:16`。
- **输出数量**：`x1`（默认）、`x2`、`x3`、`x4`。
- **独立运镜 / 音频面板**：**无**（运镜与声音必须写在提示词正文内）。
- **3 个可用模型及 `x1` 实盘点数（`素材` 与 `帧` 读数一致）**：

| 模型名称 | 分辨率 | 时长 | `x1` 点数（实时读数） |
| --- | --- | --- | --- |
| `Omni 1.2 Flash` | `360p` | `3 秒`–`15 秒`（滑块步长 `1 秒`，默认 `8 秒`） | `3s = 3 点`、`8s = 8 点`、`15s = 20 点` |
| `Omni 1.2 Flash` | `720p`（默认） | `3 秒`–`15 秒`（滑块步长 `1 秒`，默认 `8 秒`） | `3s = 9 点`、`8s = 24 点`、`15s = 60 点` |
| `Veo 3.1 - Lite` | 无切换 | `4 秒` / `6 秒` / `8 秒` | `5 个点数`（三档均 5 点） |
| `Veo 3.1 - Lite [Lower Priority]` | 无切换 | `4 秒` / `6 秒` / `8 秒` | **`0 个点数`**（三档均 0 点） |

- **已下线（2026-12-25 不在列表）**：`Omni 1.1 Flash`、`Veo 3.1 - Fast`、`Veo 3.1 - Quality`。

## Surface 5: Characters & Ingredients (`+` 选择器 & `/character`)

- **`+`（`在提示框中添加素材`）→ `dialog "向项目添加资源"`**：
  - 控件：项目选择器、`按类别过滤`、`搜索资源`、`上传媒体`。
  - 8 个过滤类别：`全部`、`样式`、`图片`、`视频`、`语音`、`角色`、`虚拟形象`、`上传的内容`。
- **角色创建器（`/project/<id>/character`，经 `添加媒体菜单 -> 创建角色` 进入）**：
  - 默认模型：`🍌 Nano Banana 3`；支持 `+` 素材、`格式`、`上传`、`从项目中添加`、`开始生成`、`完成修改`。
  - 6 个原型预设：`古灵精怪`、`精英人士`、`百变角色`、`邻家面孔`、`邪恶反派`、`幻境之灵`。

## Surface 6: Scenes, Clip Editor & Card Download Submenu — `NOT_EVALUATED`

- **状态**：**`NOT_EVALUATED`（2026-12-25）**。因巡检时账户内无既有已生成视频/场景卡片，且巡检严禁消耗点数生成样片，无法核验卡片级 `更多选项 -> 下载` 子菜单各档位（如历史上上游插件记载的 `270p GIF`、`720p Original`、`1080p Upscaled 0 pts`、`4K Upscaled · 50 credits`）以及 `/project/<id>/edit/<clipId>` 编辑器按钮/延展定价。
- **要求**：在首次真实生成片段落盘前，**不得**假设 `1080p`/`4K` 下载价格或编辑器行为；首片生成后须立即只读核验该子菜单并回填本节。

## Surface 7: Tools (`/project/<id>/tools`) & Create Tool (`/project/<id>/create-tool`)

- **标签页**：`我的工具`（含 `+ 新建`）、`社区`、`模板`。
- **`模板` 分组**：
  - **`“Nano Banana 3”工具`（8）**：`SVG Editor`、`Image Extract`、`Parallax Poster`、`Blueprint Editor`、`Image Brush`、`Collage`、`Sticker Maker`、`Form Fill`。
  - **`图片`（8）**：`Simple Sketch`、`Scene Explorer`、`Mockup`、`Image Editor`、`Shot Explorer`、`Mask Magic`、`Converge`、`Grid Architect`。
  - **`视频`（10）**：`Shader Effects`、`Type Overlays`、`pixelBento`、`Poster Designer`、`Video Sketch`、`Transition Machine`、`Weirdcore`、`Video Resizer`、`Stringout Creator`、`Video Granulator`。
  - **`提示`（5）**：`Character X-Ray`、`Style Writer`、`Storyboard Studio`、`Prompt Tree`、`Story Sketch`。
  - **`实验性`（7）**：`Frame Deconstructor`、`Blob Tracking`、`DepthWarp 4D`、`Webcam Set`、`Datamosh`、`3D Model Visualizer`、`Scout360`。
- **`创建工具`（`/project/<id>/create-tool`）**：3 个预设（`图片滤镜`、`时间拉伸器`、`旁白`）；计费提示：**`目前，创建工具不会消耗点数。`**。

## Zero-Credit Re-Audit Checklist

1. Dashboard：核验直达登录态、`ULTRA` 标识与点数刷新信息（脱敏）。
2. Changelogs：收集自 `Last Calibrated` 之后的全部新增、变更、下线条目。
3. Project Workspace：核验导航、`对话`/`智能体设置` 默认值与 `生成前先确认` 选项。
4. Generation Settings：逐项核验 `图片` 与 `视频` 全部模型、比例、分辨率、时长滑块、下线标记与 `x1` 实时点数；检查是否新增运镜/音频面板。
5. Characters & Ingredients：核验 `+` 选择器类别与角色创建器默认模型/预设。
6. Scenes / Clip Editor / Download Submenu：若账户已有片段，只读打开 `更多选项 -> 下载` 记录各档位与点数（禁止点击付费导出）。
7. Tools & Create Tool：核验新工具分组、模板增删与创建工具计费提示。
