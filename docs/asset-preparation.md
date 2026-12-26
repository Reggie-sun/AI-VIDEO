# 资产准备与自动选图

先从已有镜头的运动推导可能露出的面，再从候选原图里选出能覆盖这些面的最少新增图片。运行结果供制片核对。脚本不写 Registry，不上传文件，不创建许可，不生成视频。生产仍使用[镜头参考规划](shot-reference-planning.md)以及原有的选版、预览和编译流程。

## 从白模和原图开始

在仓库根目录运行。准备好有比例单位的本地场景、已知朝向的主体节点和已有 Shot 意图。相机与主体必须在同一世界坐标系。下例中 Car 的本地前向为 -X，顶部为 +Z。复用同一模型时可将 subject_front 和 subject_up 存在根节点，渲染脚本会读取。正面方向属于模型坐标约定，不用逐图指定可见面。

```bash
set -o pipefail
blender -b --factory-startup --disable-autoexec guide.blend --python-exit-code 1 \
  -P scripts/blender_camera_samples.py -- --frames $(seq 1 120) \
  --subject Car --subject-front=-X --subject-up=+Z \
  | sed -n 's/^CAMERA_SAMPLES=//p' > samples.json

blender -b --factory-startup --disable-autoexec art.blend --python-exit-code 1 \
  -P scripts/blender_asset_views.py -- --subject Car --subject-anchor-id car \
  --subject-front=-X --output art.png --metadata art.json
```

渲染使用场景当前相机和帧。输出文件必须是新路径。记录包含场景与渲染文件摘要、相机、主体姿态和几何可见性抽样。规划会重新核对摘要和朝向。只使用可信本地工程生成的记录，摘要校验无法为记录的作者或内存中的场景改动背书。

以下为最小混合输入 manifest.json。保留生产项目原有的镜头意图、外观版本、空景、机位和运动等约束。示例中的 car 是主体锚点，car-a 和 car-b 是可用的不同图片标识。每个主体的候选集应属于同一个预期角色和版本。模型不负责判断两张图片是否属于同一版。已存在的选片会被保留并重新核验。

```json
{
  "intent": {
    "subject_action": {"progression": "邮车驶过相机后继续向前"},
    "reference_planning": {
      "anchors": [{"anchor_id": "car", "role": "product_object", "purpose": "邮车的涂装和编号"}],
      "camera_references": [{"view": {"purpose": "路侧平视车身"}}]
    }
  },
  "tracks": [{"anchor_id": "car", "samples": "samples.json"}],
  "images": [
    {"anchor_id": "car", "asset_id": "car-a", "file": "art.png", "render": "art.json", "blend": "art.blend"},
    {"anchor_id": "car", "asset_id": "car-b", "file": "photo.png", "subject": "六轮邮车"}
  ],
  "max_images": 3
}
```

多段镜头按既有顺序在 tracks 指定 segment_id。已有同步 subjects 时省略对应 tracks。若已有相机轨迹，脚本会逐样本核对。每个候选只能选择一种来源。仅用 Blender 时无需启动模型，省略 endpoint 和 model 即可。普通图片需指定已启动的本机视觉模型，支持带 JSON Schema 的 Chat Completions。下例中的端口和模型名仅为示例。

```bash
.venv/bin/python -B -m scripts.asset_prepare manifest.json --root . \
  --endpoint http://127.0.0.1:8080/v1/chat/completions --model local-vision \
  --board review.html > draft.json
```

| 退出值 | 结果及处理 |
|---|---|
| 0 | draft。读取 intent，回到原有的素材归属、规划、编译与预览流程。旧预览认可不会传入新草案。 |
| 1 | blocked。intent 为空。按 selection.gaps 和 suggested_views 补充原图，或处理冲突后重跑。 |
| 2 | 输入、文件、模型响应或输出路径有误。不会回退到猜测或按文件名选图。 |

看板可选，用新文件名保存，内含本地图片像素。回环请求只携带像素、主体类别和结构化任务，不读外部服务密钥，禁止重定向。单图支持静态 PNG、JPEG、WebP，最多 32 MiB 和 2400 万像素。模型先看全图，置信度达到 0.8 后才按需独立核对顶底面和侧向，每张最多三次本机请求。不同判断来自同一模型，可能同时出错。低置信度、冲突的相反面或缺少依据时不用于补面。对称、变形、倒置、镜面和多视图拼图应优先使用可测量的单独视图。

max_images 约束当前已选和新增的不同图片标识，包括场景等已有用途。模型自身的容量限制仍由原编译器检查。几何采样不证明画面中文字清晰，自动选图也不证明最终成片匹配。

## 按剪辑顺序检查连续性

下面三个可选字段位于 generation.generation_intent.reference_planning。未声明时保持旧镜头序列化。Canvas 按 composition_order 计算，发生冲突时在新建项目之前指出镜头和对象。没有第二套时间线。

| 字段 | 输入 | 检查范围 |
|---|---|---|
| asset_state | initial 按资产和属性记录首个已知状态。changes 关联现有 events 的 event_id、asset_id、field、before、after。 | 属性跨镜继承，未出镜也保留。一个事件有冲突时整组变化不生效。 |
| asset_interaction | actor_id、object_id 和同一时刻的世界坐标，长度用米。交接还需 giver_id 与 grip_lead_seconds。 | 分别检查手到接触点、肩到目标、对方松开时间减接收方接稳时间。只检查已给的测量组。 |
| asset_sound | speakers 绑定角色、说话人和音色或参考音频。ambience、mechanical 绑定持续声源。native_sound_required 或 silence 表达要求。 | 对照已有 voice_routing、audio_need 和混音决策，检查换声、声源漂移和原声被丢弃。 |

角色、事件和物理测量来自已有制作数据。没有输入时不得推断接触或声音已经合格。跨镜证据见 asset_sequence，输出匹配保持 NOT_EVALUATED。关停自动建议只需不调用脚本。已经写入意图的绑定、摘要和检查仍然有效。

## 从已有素材自动补齐

保留单镜输入方式。以下两个可选来源也使用同一个选图器、同一组跟踪主体和同一个图片上限。准备器不生成新图、不修改工程。缺少可信备选时，保留缺面、缺少的参考职责和推荐取景时刻。补充素材后按原命令重跑，不用逐图填写可见面。

### 复用 Blender 渲染

在请求顶层设置 `"library": "catalog.json"`。该文件只需包含 `images` 数组，也可以复用之前的准备请求。每项沿用本文最小示例的图像、测量记录与工程路径，所有路径均相对于 `--root`。当前请求的 `images` 至少保留一张目标主体的已测量图。图库只扩充锚点、工程文件摘要、场景、对象和朝向一致的渲染候选。重复项不增加预算，冲突的同名项报错。候选通过原图解码、测量绑定和覆盖检查之后，才参与选图。图库里不同涂装即使对象同名也不会因文件名相似而取用。

### 复用当前镜头的角色选版

要从本地项目取用已经选定的角色，不需要重新逐张列图。保留原始 `intent` 与相机和主体采样，在请求顶层增加以下字段。其中 `lead` 是受跟踪的 identity 锚点，须有明确的角色 owner_id。保留原命令的本地视觉服务参数。主体描述只用于本机图像观察。

```json
{
  "edition": {
    "project": "project/project.yaml",
    "shot_id": "one",
    "revision": 1,
    "subjects": {"lead": "穿夹克的旅客"}
  }
}
```

准备器通过项目读取器重新打开 Registry、选版和原图。该修订已经选定的每张角色图保留，备选仅来自同一版本、同一造型。不会用标签当作实测可见面。版本不唯一、原图摘要发生变化、主体归属冲突、镜头已更新、同一锚点混用目录外图像时，停止该次准备。所选原图本身缺乏可用视角证据时，草案保留阻断原因。已发布的场景可按同样的版本约束只读查询，场景没有被当作可做六面检测的角色或刚体。

### 交给导演和模型编译器

`handoff.director` 列出已填的人员 ID、导演单元和构图事件。资产输入缺少 Shot 的完整演员名单与编译正文，
因此这一步无法判断表演是否写全。剧情试拍请把 `intent` 交给原 Shot 的 `generation.generation_intent`，
连同演员名单、正文和导演覆盖做[离线排演](director-shot-preflight.md)，再走原有 Canvas 与编译流程。

- `supply.added` 列出引入的**候选**，`selection.selected` 列出实际用于主体视角的图片。已选但未被跟踪的角色仍占用原图。不同明确归属不能共用同一个资产 ID，独立人物不能用另一标识重复占用同一份图像字节。
- 同段多份白模采样必须具有相同的场景名、帧序列、帧率和单位。旧版无上下文的单份采样仍可独立使用。检查无法证明同名场景的内容完全相同。
- `handoff.duties` 沿用现有规划，列明每项用途、机制、所属镜段和已选 ID。`pending_bindings` 列出尚未显式选定的必需项。部分角色、场景、首尾图仍可由原 Planner 从就绪素材里唯一解析。明确要求的机位参考、主体运动视频缺失，或静态图被当作视频，以及已给出的交接测量发生冲突时，准备器不给出可用意图。
- `draft` 只表示可回到原有制片流程。需要由 Planner 按归属和可用性解析素材，Router 和编译器核对真实模型槽位、顺序与预算，再按原有流程校验预览和派发。`provider_inputs` 与 `output_match` 在准备阶段均为 `NOT_EVALUATED`。
- 声明交接双方且物品已有 `held_by` 时，本镜已生效事件中必须有相同交出方和接收方的直接转移。Canvas 预检与新建项目同时核验显式声源的 Registry 记录、音频类别和语音参考摘要。只声明原生环境声无需外部文件。
- 交接顺序与表演自然度分别验收。机位采样能排除方向矛盾，实际视差仍需在成片里观察。下一阶段复用 `performance_authoring_report` 与既有分镜覆盖记录，按逐人表演、视线和机位揭示目标检查创作决策。
