# 资产审计第三阶段迁移与回退

## 开工基线

负责人 Codex。固定在 `d8f15623` 的六组行为，以本地离线夹具和原生 reader 为准。
同一输入只在隔离项目重算，历史目录不写，外部请求不重发。确定性字段按规范 JSON 比较，
动态许可、时效、状态和唯一性用原服务断言。没有合格新任务时覆盖率无分母。

|职责|基线入口和已有使用者|拟保留的判断位置|对照和安全回退|
|---|---|---|---|
|A 选择与顺序|Canvas 原文复现、路由和规划分别解释角色|Canvas 转义到语义角色，reference_strategy 只做选择|canvas_project_data、reference_planning_integration 的本镜尾、前镜尾、旧键。只回退等价映射|
|B 文案与编号|Jimeng adapter、准备报告、历史回放及只读 Console|jimeng_contracts 核验标记，video_reference_controls 投影|jimeng_unapproved_candidate、jimeng_reference_preview。显示失败时停新确认|
|C 认可|Canvas 作者输入和执行绑定原有 /1 白名单|preview_approval 验证证据，reference_authoring 重编核对|reference_authoring，保留旧读取，严格单元缺证停|
|A/B 拒绝|旧路由的冲突、无资格、缺证拒绝|原 planner 与 adapter|jimeng_fresh_admission、shot_readiness_gate，禁止自动换路线|
|C 费用与未知恢复|Service、付费 owner 的许可与未知分支|唯一 committer 与原 paid owner|production_paid_provider、production_video_state_recovery 的重复、过期及崩溃。停新增提交，保留查证|
|D/E 图片与历史读取|Registry、原读取器、P0 recovery|image_bytes、原 Registry、原 recovery|production_state_recovery、production_p0_qualification、F5 隔离副本。未证等价保留旧接口|

对确认失败或无法验证的范围停止提交。未发现重复决策时不迁移。未授权退役、删除或改写 Manifest。

## 结果

|已查的决策|迁移前|迁移后|重复实现数变化|
|---|---|---|---|
|A 画布角色到语义|原文复现局部字典、规划字典|两入口共用 Canvas planning 的映射|1 → 0|
|A 语义到原生职责|reference_strategy 的混合表、编译路由表|保留 7 个规划别名，9 个语义值统一经 native_binding_role|1 → 0|
|B 编号和标记|1.1 已由适配器确定|下移到无传输依赖的 jimeng_contracts，准备报告、Console 和脚本复用|0 → 0，未计作压缩|
|C 认可|旧版已集中|新增单元封存与重开复核，仍由同一入口判断|0 → 0，停止扩大迁移|
|D 原图测量|image_bytes 已唯一实现|保留 image 的薄转发，商品、遮罩、提帧和其他模型保留专属校验|0 → 0，只调查|
|E 资格实验|曾与普通项目混列|按 Manifest 活动准备指针单列，完整索引和恢复保留|仅调整展示，无退役|

两个明确重复的决策分别从两个实现收敛到一个。既有语义映射去重后 16 键的规范结果摘要
`cf602bb2618d87368c191c766587dcef6bb510cb7064f77cee7cdca5c5d9611d` 在迁移前后一致。
三个原始画布夹具先测出本镜 `last_frame` 旧代码拒绝，现按同一语义表接通。
旧键 `terminal_frame` 仍只在源表达兼容；前镜 `previous_shot_terminal` 需要已接受的上游证据，
不能由独立镜头的托盘图替代。即梦候选的两条实际入口用同一临时项目，最终正文、顺序、稳定内容
逐项一致。故障注入覆盖版本、顺序、角色、文案、错图、授权前与锁内变化、重复点击和未知恢复。
同一离线测试任务经共同入口 1/1，真实合格新任务 0，生产覆盖率未核。没有双发或回滚历史记录。

本机目录中 309 个工作区含 9 个有指针的 P0 项目。原来落在默认 256 项之外的历史记录不能据此
判为无人使用。[逐份重开结果](asset-layer-pilot-evidence.md) 只支持保留兼容能力。
