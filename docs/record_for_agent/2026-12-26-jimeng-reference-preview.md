---
record_kind: architecture_implementation
topic_id: jimeng-reference-preview
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Jimeng Read-only Reference Preview Record

Date: 2026-12-26

## Scope

资产审计开工单 1.1，基线 `f2b56378ce`。给剧情多图路径增加只读候选和一次历史对照。
[调用与验证方法](../shot-reference-planning.md#read-only-jimeng-reference-candidates)。
本轮未接入认可、许可或上传校验，没有上线新规则。未改历史或新建资产库。

## Verification And Evidence

- `runs/drama-p1-jieshi-s13-s15-20261206/` 的 `jimeng-s13-20261207/compiled-preflight-cn.json`
  与 `post-media-gate.json` 锁定首拍。按 attempt 的基准重开 Project 第 4 版和 Registry。
  `jimeng-direction-v3.json` 与当时的 Canvas provenance 一致。不能拿当前第 5 版替代。
  历史已有预览记录，未把它移除后冒充新候选。
- 正式编译重放与已保存请求相同。创作顺序为林砚、苏遥、车厢、构图。
  派发 `b2ba16d8769b39b425afd76055af2602716a9fbe8c3af1bd86c4b07c76b60c71`
  的编号依次为车厢、林砚、构图、苏遥，四份字节与原文职责逐项相符。
  对照取回和评价记录，首拍主动作 FAIL、结束 PASS、对白和表演未核。
  没有重判影片、评价重拍或推断模型原因。
- 旧基线 105 项通过。新增测试先暴露缺失的原生位置、比较函数和候选入口。
  变更后同组加两份新测试共 130 项通过，保留 5 条原有相邻景别警告。
  测试包括换序、同路径换图、缺项、多传、改文案、标记重复和显示时的内容变化。
  F2 验证缺失归属，F3 验证制图父图不自动成为输入。未建立跨项目血缘库。
- 无预览认可的临时 Canvas 项目以 qualification 策略运行真实编译，不修改模型资格。
  Canvas 和 driver 的候选与正式重编请求一致，正式绑定仍拒绝缺失认可。
  production 路由继续返回 MODEL_UNQUALIFIED。临时测试项目不提供真实授权。
- 本机回放及 HTML、JSON 内存渲染期间禁止写入、联网和启动子进程，并监视创建执行绑定、
  付费预览、许可、提交和提交状态的入口，命中均为 0。历史项目 110 个文件的内容与修改时间
  前后一致。Chromium 在 1440 和 390 像素宽度核对了四槽高亮、全文、原图与零外部请求。

## Remaining Boundaries

用户本次未签认创作内容。只读对照不证明画质提升，费用、准备时间和返工收益无新增实拍样本。
激活严格校验前，仍需按 1.2 至 1.4 验证完整展示、确认与提交前各核对点。
当前移除或补入认可字段会改变原意图摘要，须由作者端重新封存相符的正文映射。
