# 剧情镜头的导演排演

在镜头设计、短镜试拍或资产验证转入剧情创作时，把同一份 Shot 交给导演。先确定观众需要看懂什么，
再安排演员反应、画面关系与承接。可以先在本地检验草稿。完整样例和故障注入见
[离线测试](../tests/test_director_preflight.py)。

## 同一份内容走到哪里

| 环节 | 核对内容 | 缺口如何处理 |
| --- | --- | --- |
| [剧情创作](../.agents/skills/drama-authoring/SKILL.md) | 当下的目的、阻力和选择 | 保留原约束，指出哪些是作者的安排 |
| [导演](../.agents/skills/open-video/SKILL.md) | v4 单元的可见变化、视点、入镜与出镜状态 | 给每个切点写出观众需要的新信息，连续动作可保留一镜 |
| [资产](asset-preparation.md) | 身份、状态、前后可见面和机位参考 | 核查输入能控制什么，按需使用现有分镜或 Blender 预演 |
| Canvas 预检 | `shots[].director_control` 对应 `Shot.intent` 草稿 | 先查缺人、对戏、机位矛盾与构图意图 |
| [技术适配](../.agents/skills/seedance-authoring/SKILL.md) | 明确选定版本、模式和参考顺序 | 已选即梦 2.6 标准版或 Flash 时用对应 CLI 指引 |
| prepare | `reference_control.director_control` 和 `performance_control` | 仅按确切编译正文、选定 QA 和实际输入核对 |
| 新请求 | 当前项目和目标镜头的封存证据、审批、编译结果与绑定 | 缺项回到原作者。实际媒体仍须独立验收 |

## 离线检查

在仓库根目录运行。第一条用于新设计的导演覆盖，第二条读取草案，均不接触供应商。

```bash
python .agents/skills/open-video/scripts/validate_director_coverage.py coverage.json
python -m scripts.director_preflight draft.json
```

- 接受 Canvas direction 的 `shots` 或资产序列的 `rows`。按 `composition_order` 读，
  未填时按数组顺序。各行沿用 `occurrence_id`、`shot.character_ids`、`shot.intent`、
  `generation.generation_intent`。确实没有出场人物时显式给空数组。
- 本地检查时可在顶层提供完整 `coverage` 对象及 `assignments`（出镜编号到预期导演单元的映射）。
  按原有 authoring hash 绑定，核对单元、出入状态、机位与切点。无分配表时只可核对内容和单元存在性。
  实际来源须经项目封存。一个项目级来源可以共享，其他镜头私有的凭证不能借用。
- 可选行字段 `draft_expressions` 沿用既有 `RequirementExpressionFields`。草案用
  `native_text_mapping` 将逐人叶子绑定到作者写的正文片段。变更 intent 或删片段会留下路径。
  中文和英文原段均可整段识别，实际提交语言按现有项目要求。编译器不会代写反应。
  离线映射不产生验收声明。缺少正式 QA 时 `acting_acceptance` 保持未评。
- `stage_marks` 是可选的本地排演点。例如 `{"lab":{"post":[0,-1.55,1.2],"lamp":[0,3,1.2]}}`。
  用相机参考的 `axis.space_id` 对齐同一米制世界坐标。针孔投影使用作者提供的透视焦距、
  传感器宽度与完整首尾采样。横坐标从左 0 到右 1，保留画外数值。缺参、不在同一空间、
  点在相机后方均不可推断其成像。标记是固定站位，人物走动须另看走位。
- 退出码 0 表示已检查项未发现结构缺口，1 表示需查看 `design_gaps`，2 表示输入错误。
  `can_submit` 恒为 false。声明不能证明剧情合理、身份相同、遮挡成功、实际视差或自然度。
  该入口无上传、扣费、注册、审批或生成命令。独立外部工具不受项目代码拦截。

## 如何看一场双人戏

先看持续动作和画外理由，再把开场、回应、收束横向展开。接物者感到重量时，手肘会不会让一下？
递物者凭什么知道可以松开？视线是在检查支点，还是已经移向下一件事？有意僵持也可以成立。
`REPEATED_VISIBLE_RESPONSE` 和 `SHARED_VISIBLE_RESPONSE` 仅提示表情、视线、呼吸和身体描述完全相同，
不推断情绪，不强制人物动起来。原文何时体现停顿、对手是否看得见触发源，仍需导演复核。

运镜要同时看主体和相机。固定机位允许人和物发生变化。横移可比较不同深度的静态点，
注意平移、原地转动、跟拍和前景物穿行的区别。被跟拍的人可以保持近似居中。
切镜只在共同轴线与端点证据成立时比较，同一条轴反向标记也按实际几何关系判断。
排演完成后核对上一镜的持物者、受力、视线、声音与下一镜开头，确认遮挡没有掩盖动作断裂。

正式预览、预算、许可、状态接续和逐镜声画验收仍走[原有制作流程](canvas-production-harness.md#character-performance-authoring)。
