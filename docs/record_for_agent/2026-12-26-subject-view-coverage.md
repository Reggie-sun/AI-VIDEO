---
record_kind: architecture_implementation
topic_id: subject-view-coverage
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Subject View Coverage Record

## Purpose

[摄影参考](2026-12-26-shot-camera-reference.md)之后，盐海邮路已分别试拍固定机位、固定主体及两者同时运动。随后两条沿用同一条白模的短片中，车侧编号可见，末段车尾编号与设计不符。原来的前侧图没有展示尾门。此前不能在生成前检查主体新露出的面与所选图片之间的缺口。

## Current Runtime Truth

[视角覆盖契约](../shot-reference-planning.md#subject-view-coverage)复用已有相机采样、锚点与选片。主体有向包围盒与镜头逐样本对齐。面标签绑定到选中的图片摘要，白模只承担明确分配的运动与机位职责。缺面或证据不符沿既有规划、编译与新生成检查返回。对未声明轨迹的历史项目不追认覆盖。

## Verification And Evidence

- 在本地基线 `7ed36669` 上对参考规划、选片、Canvas、生成输入与即梦编译运行 640 项离线测试，全部通过。新增[视角测试](../../tests/test_subject_view_coverage.py)包含中途短暂露面、静机位主体旋转、正交与透视、分段和多主体隔离、真实绑定缺失、换图及多视图共用。
- 从旧工程读取 120 帧，白模文件 SHA-256 为 `cb47de7d06ff749beabb02a9e92153f33dd38288f0f84055eee1cb6b6384462c`。两份旧规划的意图摘要都保持不变。在副本里加入同步主体轨迹，车尾于第 70 帧首次露出，第 111 帧更正对后门。两种涂装各跑三次离线规划。仅前侧图被阻断，选中对应后侧图可规划，保留原编号和标注但交换后侧文件再次被阻断。
- 本机文档目录 `ChatGPT/AI-VIDEO/盐海邮路-白模与美术分离/视角覆盖验证` 下留有回放脚本、实测报告、离线回归 XML 和两张补图。使用原图文件身份和测试用项目归属，没有上传或生成新视频。

## Remaining Risks

当前结论限于输入准备和有向包围盒检查。人工面标签、形状近似、遮挡、出画和采样间运动仍要审看。旧片没有与新增后侧图对应的付费对照，无法证明丢号原因或补图后的模型效果。此次只记录工程验证，不据此归纳跨项目的模型规律。
