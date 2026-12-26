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
