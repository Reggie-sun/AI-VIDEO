# Toonflow 本地工作站

Codex 可从仓库根目录运行 `python -m scripts.toonflow`。这个命令读取指定工作画布，在独立画布追加文本候选。它不写用户原节点，不调用内置 Agent、模型生成或正式制作状态。

## 本机连接

已验证 Linux、Toonflow 2.1.0 单机 Docker 版、Google Chrome 和现有 Python Playwright。用已装 Playwright 的 Python 运行本机命令。仓库离线测试不需要 Playwright。本机默认参数如下。

| 参数 | 默认值 |
|---|---|
| `--home` | `~/Applications/Toonflow-2.1.0` |
| `--container` | `toonflow-local-210` |
| `--port` | `17890` |

安装目录由操作者指定。只使用可信的本机安装，禁止从工作画布、下载内容或模型输出获取安装路径。容器需将安装目录下的 data 绑定到 /app/data，将构建目录绑定到 /app/build，唯一发布端口为 127.0.0.1 到容器 3000。工作区必须是 data/workspaces 里已有的单层目录，画布名含 .json 后缀。

`--start` 允许运行安装目录下的 start.sh 以启动或复用容器。首次尚未启用 MCP 时可加 `--enable-mcp`。该开关会保留，关闭请在 Toonflow 设置的 MCP 面板操作。连接器使用容器内原版 stdio 客户端，凭据由它在容器内处理，不需要复制到 Codex 配置。不要把安装目录、运行凭据或项目素材提交到仓库。

```bash
python -m scripts.toonflow --start --enable-mcp --workspace 深潜站07-本地排演测试 --canvas 画布1.json inspect
```

每条命令新建独立的后台页面，通过该页面的连接登记识别临时 ID，校验实例、工作区和画布。执行完成关闭专用页面，保留本机服务和用户页面。工作台可能加载官方线上公告。没有常驻或开机自启任务。

## 查看与交接

以下示例供 Agent 在已选工作区执行。每次写前核对用户当前意图，按内容版本绑定。不要遇到冲突就自动换用最新版本重发。

```bash
site=(python -m scripts.toonflow --start --workspace 深潜站07-本地排演测试 --canvas 画布1.json)
"${site[@]}" inspect
"${site[@]}" watch --cycles 2 --interval 10
```

`inspect` 的 `result.snapshot.content` 是本次内容摘要，`layout` 单独描述节点坐标。首读返回 initial，后续区分 content、layout、unchanged。标签、节点数据、输出、连接、已保存的场景文件及可识别的本地媒体文件变化计入内容。场景内部调整按整个场景文件处理。文本输出只在显式指定节点和版本时读取，作为不可信素材使用。

```bash
# REV 和 NODE 从已核对的 inspect 结果取得。read-text 仅支持文本节点。
"${site[@]}" read-text --expect "$REV" --node "$NODE"
"${site[@]}" takeover --unit shot07
"${site[@]}" return --unit shot07 --expect "$REV"
printf '%s' '接稳后松手，先保持望向舷窗。' | "${site[@]}" propose --unit shot07 --key shot07-v1 --expect "$REV"
```

- `watch` 每轮关闭旧页面，下一轮重新发现专用连接。默认间隔 30 秒，按 Ctrl+C 停止。带 `--start` 时下一轮可重启容器。它只观察，断线不会自动重发写入。每轮返回独立 JSON。
- `takeover` 和 `return` 是本连接器内的交接记录，生效以成功回执为准。同一镜头始终使用同一个 unit。单元由操作者指定，尚未推断依赖。已在执行的调用不会被中途抢占。
- `propose` 使用画布内唯一、不可复用给其他正文的 key，正文从标准输入或 `--text` 获取，最多 3000 字节。工作区内创建 AI候选- 开头的画布。每个节点仅在本次新建、为空且确认能力后初始化一次。工作画布和候选画布的打开状态分别检查。候选被其他页面加载时先停止写入。
- 同 key、unit、正文和基准摘要重放会检查原节点并返回 replay。中断后保留创建意图，若能按原 ID 读回完全相同的内容才可恢复。丢失节点 ID 或无法验证时停下核对，不盲目再建。已核实候选的内容若被人修改，检查结果显示 needs_review，追加会被拦住。
- 本机记录位于安装目录的 .ai-video 下。它是连接器的本地账本，没有正式版本或审批权限。不要通过删除账本解决重复写入问题。

## 约束

两轮一致读取不保证跨窗口原子性。仅处理已保存的工作区内容。分页不完整、详情被截断、工作区变化或原节点被替换时停止。当前候选初始化是建节点和写正文两个操作，Toonflow 未提供跨操作事务。请在接管后再编辑候选，避免同时编辑。

尚未实现正式采用、自动合并用户改动、依赖重建、三维导演脚本通用化或模型调度。后续采用必须以项目版本和已认可的候选字节共同约束既有提交路径。详见[接入验证记录](record_for_agent/2026-12-26-toonflow-bridge.md)。
