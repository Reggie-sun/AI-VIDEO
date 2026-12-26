---
record_kind: architecture_implementation
topic_id: shot-camera-reference
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Shot Camera Reference Record

## Purpose

旧流程能描述相机运动、轴线和端点，也能给参考素材声明摄影职责。按镜头选材时，一段跟拍视频可能同时包含主体运动和运镜。两者混用会让车轮打滑、机位漂移和视差难以区分。

## Current Runtime Truth

[摄影参考契约](../shot-reference-planning.md#shot-camera-references)把机位图、运镜视频和主体运动分配到同一个 Shot 计划下的不同职责。没有声明摄影参考的旧意图保持原哈希。相机路径仍须有构图事件。图像不能满足路径，显式复用同一段视频时分别核对职责和范围。Canvas 按合成顺序比较相邻切点，缺同一坐标系、轴线或端点时保留未测。原有成片 QA 和媒体审批不变。

## Verification And Evidence

- 在工作区基线 `eb3bebf2` 上做了路径限定的离线回归。672 项通过，0 项跳过。包含 [机位测试](../../tests/test_shot_camera_reference.py)、原有参考规划、Canvas 读回、路由、版本、预览和即梦编译。假传输检查了相同视频误标为动作职责被拒绝。测试明细位于本机项目目录的 `盐海邮路-06号来信/机位离线验证.xml`。未签发全仓 Harness 验收回执。
- [Blender 读取脚本](../../scripts/blender_camera_samples.py)对本地已有工程做只读测量。运动工程 SHA-256 为 `4bab88f757eedb26678553b9aab36a26fbdc597fbb9cb9c3b6856044d4063474`。168 帧均在动作线同侧，镜头为 55 mm，相机有平移和转向，车辆也有位移。侧视棚拍另用正交投影，比例 10.25 米。未渲染工程。
- 本地五镜规划草稿仍在生产库外。旧回执保存了七张图片，未使用后来制作的运动视频。相邻四处切点缺共同采样，保持 `NOT_EVALUATED`。此次未上传、发起新视频任务或消费积分。

> 2026-12-26 更新。下文关于三种运动组合尚未测试的描述为历史状态。随后已有固定机位、固定主体和两者同时运动的样片。新的[主体视角覆盖记录](2026-12-26-subject-view-coverage.md)说明后续离线验证和证据边界，未更改原片的审看结论。

## Remaining Risks

相机参数为参考数据，无法据此宣称模型精确遵循三维轨迹。第二镜还缺近轮轴高度的透视参考。分开观察固定相机、固定主体、同时运动仍是待验证的设计。当前没有隔离变量的媒体对照，未形成经验规则，未更新既有成片 verdict。
