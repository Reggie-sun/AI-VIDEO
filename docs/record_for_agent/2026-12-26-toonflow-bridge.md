---
record_kind: architecture_implementation
topic_id: toonflow-mcp-workstation
learning_eligibility: ineligible
evidence_index_version: "1"
---

# Toonflow Local Workstation Bridge

Date: 2026-12-26

## Current Runtime Truth

从 `e694c123` 开始的首次接入，面向 Toonflow 2.1.0 Linux Docker 单机版。Codex 通过
[命令入口](../../scripts/toonflow.py)控制一个独立的本机页面。每轮重新发现连接 ID。
[会话](../../scripts/toonflow_session.py)只选择本次页面登记的连接，工作画布双读核对，
[候选账本](../../scripts/toonflow_bridge.py)先记录意图，确认创建的节点才可初始化一次。
复用已知 ID 和正文的重复请求不再建节点。
工作画布只读取；生成、采用、审批和状态变更均未接入。操作说明见[本机连接](../toonflow.md)。

## Verification And Evidence

- [离线测试](../../tests/test_toonflow.py)覆盖会话错位、内容变化、分页、节点冲突、接管、
  本地路径限制和回执丢失。故障注入使用模拟接口，未声称在真实服务制造了网络中断。
- 本机隔离验收目录为桌面项目下的 `Toonflow本地测试/接入验收`。在独立端口测试工作区副本，
  接管 shot07 后该单元的新增请求被拒，shot08 可独立写入。归还后停止容器，下一次带启动参数的
  请求重新连接，读到原节点，未多建一份。测试保存在 `live.log`。
- 加入页面身份复核时曾引入提早返回。真实 CLI 报错，修正后重新测试，`live3.log` 记录了两个
  不同工作区的读取、指定文本节点读取、错误摘要被拒、shot09 新建和停机重开重复请求。
  该日志 SHA-256 为 `a7665ff6c7d69059076828b2ac9463441c68f924c9aae2a47746a8fc0988acd0`。
- 常用实例启用 MCP，检查既有工作画布并运行两轮监看。原工程中画布 JSON 和场景文件的
  SHA-256 前后一致。未针对原工程创建候选，未调用内置 Agent、付费视频或图片模型。

## Remaining Risks

一次操作占用一个本地锁。人工接管按显式单元标识生效，不中断已经发出的写入。
Toonflow 的新增和正文初始化分属两个调用，其他页面可能在检查后介入。遇到未知结果保留账本，
不覆盖或删除用户内容。场景摘要不解析所有外部依赖。未验证跨版本兼容、多人并发编辑或自动采用。
这是一次工程验证，不产生制作质量结论或可自动采纳的经验。

## Follow-up

停掉隔离实例后，监看命令在下一轮重新启动服务并定位原候选画布。
`reconnect.jsonl` 的两次工作快照一致，三条候选均可读。
首次范围验证发现新增测试遗漏了 full_tests 的反向覆盖声明；已补回映射，
保留原覆盖一致性测试，整个变更按修正后的范围重新验证。
