# AI-VIDEO canonical artifacts

仓库是 AI-VIDEO 生产系统的唯一 canonical artifact root。

## 目录

- `artifacts/ai-video-quality/` 保存当前视频候选、诊断片、GMI/状态/质量 receipt 和修复范围包
- `artifacts/ai-video-quality/city/` 保存都市鞋链真实候选与三个短单元
- `artifacts/ai-video-quality/cohort/` 保存多风格质量矩阵、GMI 环境记录和 cohort admission 输入
- `canonical-artifacts.json` 绑定每个仓库文件的绝对路径、源桌面路径、SHA-256 和字节数

## 当前状态

生产方向和上下文压缩后的恢复规则见 [AI-VIDEO 生产工作契约](production-operating-contract.md)。该契约优先保证下一条真实 MP4，再处理学习和工程扩展。

质量 cohort 仍然冻结。当前候选必须先通过 assembled GMI、状态转移、运动、音频、原速带声人工 GO，才可以成为自动化基线。Provider dispatch 和 activation 继续使用现有门禁。

桌面目录 `/home/reggie/文档/ChatGPT/AI-VIDEO` 只保留原始导出和历史归档。新的 workflow、Agent、审查和交接必须引用本目录中的仓库文件，不能从桌面路径推断当前真相。

## 更新规则

1. 新文件先写入本目录
2. 计算 SHA-256 并更新 `canonical-artifacts.json`
3. 所有 GMI、state、motion、audio 和 human review receipt 绑定同一 exact artifact SHA
4. 旧桌面副本保留，不覆盖历史证据
5. `NOT_EVALUATED`、SHA 漂移或人工 GO 缺失时保持冻结
