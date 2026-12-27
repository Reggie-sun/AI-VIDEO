---
record_kind: architecture_implementation
topic_id: toonflow-operator-delivery
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Toonflow operator and review delivery

Date: 2026-12-26

## Current Runtime Truth

基于 `a53c4dae` 增加 [操作端](../../scripts/toonflow_production.py)、[审片及局部拟音](../../scripts/toonflow_media.py)、
[独立画布回传](../../scripts/toonflow_delivery.py)，用法见[工作站说明](../toonflow.md)。
CanvasProductionService 的修订入口可同时要求 Manifest 基准版本及导演输入摘要。
同一输入的版本检查先于幂等返回，实际提交继续由既有 committer 对照读取的基准版本。
调用者负责把现场编辑转成明确候选，核对用户确认和素材身份。

## Verification And Evidence

- `tests/test_canvas_production.py` 使用真实项目 reader、路由、提交、依赖与时间线逻辑，模拟
  Provider、媒体审核会话与渲染器。连续两镜的执行检查每镜先审后进，重放未增加提交次数。
  过期基准、错版导演输入被拒。未进行一次新的云端全流程试拍。
- 本地实测目录为桌面项目的 `Toonflow本地测试/成片联调`。通过已有授权会话查询即梦 B 组任务，
  核对任务、节点、当前资源与原始 SHA-256，下载到独立位置。没有重新提交、升档或使用旧生成许可。
  原片 SHA-256 为 `1c726192921b0b7cfd85dcaa1ae576f2450cd1e1fec06f9c2f623e63094029b0`。
- 原片和修订副本均由本机 video-analysis MCP 检查。单罐触盘附近手工定位 7.25 秒，
  时间窗 7.00 至 7.83 秒。使用同片环境声、已存在的手工拟音和全片 9 dB 增益。
  原生片段在 7.14、7.28 秒检测到两个瞬态，修订后检测到 7.25 秒一个瞬态。
  241 帧视频包与时间戳摘要相同，窗口外音频相关性超过 0.9999。保留 854×480 原生画面。
  重跑同参数得到相同修订文件，SHA-256 为 `c8b86c1c76621794b289aa4074c590266081896612a9bde7cec29595c68ab605`。
  见 `v3/review.json` 与 `已验证回传.json`。拟音副本不改变原片失败结论。
- 初次大文件 stdio 写入卡住，停止后仅第一个空节点存在。改用受限的本机独占文件写入，
  通过 MCP 只绑定已核对的节点。按原编号恢复成功。浏览器重开后原片、修订版、说明共三个节点；
  复用同一任务未新增节点，截图见 `审片工作台.jpg`。
- 安装目录下用户原项目独立保留。测试使用另一个本地工作区，未调用内置 Agent 或付费生成。
  审片回传不等于正式激活，未给语义判断、完整手部接触或用户观感签字。

## Limits

操作端要求可信的运行时、授权与语义裁决回调。不存在自动批准或自动认领未知任务的路径。
声音检测只针对指定窗口，不自动定位剧情触点。多端竞争时不能承诺跨页面原子保存。
单个素材的修订与重放不构成独立创作实验，不提炼通用质量结论。
