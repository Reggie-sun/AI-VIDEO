# 即梦 CLI · Seedance 2.6 与 2.6 Flash

本页仅作技术核对（authoring-only），以 current AI-VIDEO capability/profile 和即梦适配器为准。
不得据本 overlay 自动改写已批准的创作稿。两个型号均要求 `JimengCliTransport`
（`browser_supported=False`），生产资格均为 `UNQUALIFIED`。本页不选择型号、设置默认分辨率或授权付费。

## 核对已选规格

按 [JimengModelSpec](../../../../src/ai_video/production/jimeng_models.py) 核对已选型号。
两者输出均为 4–30 秒的整数秒。编译后正文含标记最多 15000 个 UTF-16 码元。
多模态素材须同时满足总数和各类上限。

| 型号 | 可选分辨率 | 多模态上限（总数 / 图 / 音频 / 视频） |
| --- | --- | --- |
| `seedance_2.6` | 720p / 1080p / 4k | 50 / 30 / 10 / 10 |
| `seedance_2.6_flash` | 480p / 720p / 1080p | 20 / 20 / 10 / 10 |

按已选 `input_mode` 核对实际素材顺序与角色。下列模式以外的请求交回原选择流程，不推断支持编辑或续写。

- `text_to_video` 不带素材。`first_frame` 只绑定首帧，`first_last_frame` 依次绑定首帧和尾帧。这三种模式均不写多模态标记。
- `multimodal` 至少绑定一项素材，按图片、音频、视频统一从零编号。例如各一项时依次为
  `{{image:0}}`、`{{audio:1}}`、`{{video:2}}`。每项都须在正文中有匹配标记。
  上传后由 [CLI 适配器](../../../../src/ai_video/production/jimeng_cli.py) 转换资源标记，创作稿不填资源 ID。

## 对照实际编译输入

即梦新请求以 `Shot.intent` 为成稿，沿用 QA 表达中的 `native_text_mapping`。
在现有[参考控制预览](../../../../src/ai_video/production/video_reference_controls.py)中确认 `prompt.binding` 为 `exact_compiled_request`，
读取 `prompt.text`，并将参考规划中的 `actual_model_inputs` 与有序素材逐项比对。
仅有计划、未编译或编译失败时，报告具体缺口，不能确认实际输入。

- 对照 `character_directions` 和 `performance_control`，**逐人核对表演**。在正文中找到已批准的触发、视线、动作与回应，检查是否漏掉对手反应、调换人物或颠倒先后。
- 有机位移动时，**核对运镜揭示的信息**。在正文中找到参考规划里 `composition` 事件的 `visual_state` 和 `purpose` 原文，确认观众能看见什么、为何此时揭示。仅提到运镜方向不足以表达这两点。

发现遗漏或矛盾时，将原文与编译结果的差异交回 `open-video`。核对通过只说明输入已表达，成片效果仍须另行审看。
