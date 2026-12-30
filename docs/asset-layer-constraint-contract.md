# Asset Layer Constraint Contract

资产层的导演草案、排演回执、声音时间线和适配器 request 必须形成一条可追踪链。`scripts/asset_constraint_contract.py` 是 handoff 到 selected compile 之间的离线门禁。

## Required inputs

- `导演草案.json` 提供 Shot intent、入口/出口状态、连续性、参考职责和 `generation_intent`
- `director-preflight.json` 提供 required events、时间点、逐人表演 beat、镜头轴线和构图锁定
- `typed-reference-package.json` 提供对白时间线、说话人、环境声、机械声和 delivery controls
- `asset_manifest.json` 提供引用资产的当前 SHA-256

## Contract output

门禁收集 authored constraint atoms，并生成完整的 provider-neutral prose 和 `constraint_coverage`。每个 required atom 都必须携带 `source_path`、`category`、原文和 `status`。编译器不补造缺失的创作选择，也不允许用短摘要替代原约束。

## Fail-closed conditions

以下任一情况都返回 `can_submit=false`：

- selected compile 带有 stale、recompile、not compiled 或 invalidated 状态
- required constraint 没有进入 `native_prompt`
- selected reference SHA 与当前 manifest 不一致
- selected reference package hash 与当前 typed package 不一致

此门禁只证明输入链完整，不证明模型能力、视频质量或用户验收。修复后必须重新编译、核对 request hash，并重新取得 preview approval。

```bash
PYTHONPATH=src:. python scripts/asset_constraint_contract.py \
  --draft <asset-package>/导演草案.json \
  --preflight <asset-package>/director-preflight.json \
  --typed-package <asset-package>/typed-reference-package.json \
  --selected-compile <asset-package>/selected-adapter-compile.json \
  --asset-manifest <asset-package>/asset_manifest.json \
  --unit act2-split
```

## Boundary

此门禁是《我不是智神》桌面资产包的 handoff 前置检查，不替代 AI-VIDEO canonical runtime 的 `require_reference_authoring()`。桌面包仍需把本报告交给 `require_submit_allowed()`，该函数只接受带有完整 `schema_version`、五项 source hash、selected compile audit 和 constraint coverage 的本门禁报告，不能用手写的最小 PASS 映射旁路。输入文件缺失、JSON 损坏或字段形状错误会生成结构化 `can_submit=false` 报告。

门禁通过只表示约束和引用已经进入离线 request。它不产生用户 `preview_approval`，也不授权 Provider submit。重新编译后必须使旧 approval 失效，取得绑定新 `compiled_request_hash` 的新 approval，才能进入后续 preflight。
