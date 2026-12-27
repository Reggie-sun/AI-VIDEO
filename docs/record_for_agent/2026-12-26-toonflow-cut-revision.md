---
record_kind: architecture_implementation
topic_id: toonflow-cut-revision
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Toonflow 选片修订与《深潜站07·回声》试拍

Date: 2026-12-26

## Current Runtime Truth

基于 `d0299291`。Codex 通过原工作台读取画布，按本机登记的文字选项选片。
[选片命令](../../scripts/toonflow_edit.py)固定目录、原片、入出点和选片单摘要。
[审看渲染](../../scripts/toonflow_render.py)在独立工程使用原有
CompositionSpec 2.4、ResolvedTimeline 和 HyperFrames 0.7.103。重用已核对的全长副本，
渲染仍覆盖全片。[操作说明](../toonflow.md)包含宿主配置和失败恢复边界。

## Verification And Evidence

桌面项目 `Toonflow本地测试/新剧情验证` 保存以下实际证据。

- 用户把本次参考与选片判断委托给 Agent。以既有两张素材分别制作开场蝠鲼和结尾水母回应。
  即梦 2.6 Flash 各 5 秒各一次，报价各 10 积分，账户差额合计 20，见
  `补拍登记.json`、`积分核对.json`、`open-review.json`、`reply-review.json`。
  其余三段取自同项目已有素材。末帧可见罐壁，未证明水母完全铺满全幅。
- Agent 在实际网页模拟操作。五个文字节点只移动一个时仅布局变化。
  接管 S02 后更换入舱片段，接管中导出、用旧内容版本归还均被拦截。
  取得新版本后只更换 S02 的全长副本。见 `layout.json`、`hold-check.json`、
  `stale.json`、`select2.json` 和 `render2.log`。
- 1066 帧版本触发原声长度检查，见 `execution.log`。保留失败目录。
  在开场蓝色光点占据画面后提前 10 帧切入舱内，目录追加选项，只改变 S01 出点。
  `sealed-selection.json` 重放相同选片编号。两次 1056 帧渲染复用五段全长副本，
  `回声终剪/render-receipt.json` 和 `核验版/render-receipt.json` 对应同一文件摘要
  `6fd3dff12a0489e6128fcafafa6e33a5c6ed3b4fc2ea90819fcbd10abfec4b66`。
- 852×480，24 fps，44 秒。硬切位于第 110、266、506、936 帧。已抽查剪接前后画面，
  复听接点和三句对白。全片解码未检出黑帧。首切水下低频转室内底声，第二切从提罐近景
  转双人，第三切同一人物换角度，末切从窗外来客转入罐中回应。
- `回声终剪/measured-review.json` 检出五段 AAC 解码均晚 1024 采样。
  `sync_review.py` 仅在本地审看副本使用同一时间线已核对的 PCM 混音重封装，
  全部视频包及时间戳相同，五段相关峰偏移均为零。见 `同步核对.json`、
  `synced-analysis.json`。同步版摘要
  `4a9ae7af5a1d489efc71c2a3f76837dab1d49bd953c4a59838b9a2a478e39353`。
  原渲染和同步副本分别回传独立画布。后者 `sync-return.json` 两节点，
  `sync-replay.json` 复用同一画布，审看文件摘要相符。

## Limits

[离线测试](../../tests/test_toonflow_edit.py)覆盖版本冲突、接管、目录追加、源文件与选片单变动。
1066 帧长度问题和 AAC 偏移仍需在渲染器层单独定位。同步副本未改写原工程或原回执。
没有启用 Toonflow 内置 Agent，未验证任意剧本自动拍摄、1080p 或正式发布。
创作委托不等于用户观感结论。正式拼接及用户验收均未签署。本例不推导通用剪接或时长规则。
