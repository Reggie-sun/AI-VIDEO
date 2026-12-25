# Google Flow Prompt Craft Guide (Omni 1.2 Flash / Veo 3.1 - Lite / Nano Banana 3)

面向 `https://flow.google.com/` 2026-12-25 实盘可用模型的提示词适配参考（改编自 `WeZZard/antigravity-flow` 的 `veo-prompt-guide.md`，并按本仓门禁与实盘模型校准）。

> 提醒：本指南只用于把**已批准的 AI-VIDEO Shot / 资产意图**适配到 Flow 输入文法，不替代 `open-video` / `drama-authoring` 做二次创作。

## 1. 六段式视频提示词公式

因为当前 Google Flow 手动模式**没有独立的运镜或音频控制面板**，请在每条视频提示词中清晰写全以下 6 要素：

1. **景别与镜头（Shot Framing & Lens）**：如 `Medium close-up, 50mm anamorphic lens, shallow depth of field`。
2. **主体与参考素材（Subject & Ingredients）**：在 `素材`（Ingredients）模式下显式关联已上传或创建的 `@handle` / 角色资产（保持 1–3 个核心参考，减少混融伪影）。
3. **动作与节奏（Action & Timing）**：给出与所选时长（`Omni 1.2 Flash` `3–15s` / `Veo 3.1 - Lite` `4/6/8s`）相匹配的单一物理动作链，避免在短片段内硬塞 3 个以上剧情节拍。
4. **环境与质感（Setting & Environment）**：明确地点、天气、背景活动与材质细节。
5. **光影与配色（Lighting & Color）**：主光方向、环境实景光与色彩对比。
6. **正文内运镜（In-Prompt Camera Movement）**：每镜选**一条明确主运镜**，避免互相冲突的指令。

## 2. 常用单一运镜词表

- **定场（Establishing）**：`Slow crane down`、`Aerial wide push-in`、`Locked-off wide shot`。
- **张力 / 近景（Intimacy / Tension）**：`Slow dolly in`、`Subtle handheld breathing`、`Over-the-shoulder close-up`。
- **动势（Momentum）**：`Tracking shot alongside subject`、`Low-angle follow cam`、`Whip pan to reveal`。
- **焦点 / 环绕（Transition）**：`Orbit 90 degrees around subject`、`Rack focus from foreground object to background`。

## 3. 原生声音与对白提示

- **环境声底（Ambient bed）**：描述空间声学（如 `distant city rain hitting metal awnings, low subway rumble`）。
- **拟音 / 音效（Foley / SFX）**：绑定可见动作（如 `heavy boots splashing through a puddle, metallic click of a lighter`）。
- **对白（Dialogue）**：保持短句、点明说话人与语气。
- **中文对白实证提醒**：`Omni 1.2 Flash` 与 `Veo 3.1 - Lite` 的中文对白自然度、说话人准确性与口型同步尚未经过本项目实盘验收（`NOT_EVALUATED`），不得默认等同于即梦 `Seedance`；涉及中文长对白或高要求表演时，须在落盘后经 `video-analysis` MCP 与人类 1.0x 听看逐项验证。

## 4. `素材`（Ingredients）与 `帧`（Frames）选择

- **`Nano Banana 3` 生参考资产（Ultra 0 点数）**：优先在均匀中性光、简洁背景下生成 `1K`/`2K` 角色或道具参考，需要抠图/合成时启用原生透明底；支持 14 种宽高比与一次出 `x4` 张择优。
- **`素材`（Ingredients）模式**：适合多资产跨镜保持一致（每次建议 1–3 项参考，如 `@character`、`@prop`、`@style`），或纯文生视频（不挂载素材）。
- **`帧`（Frames）模式**：暴露 `开始` / `交换第一帧和最后一帧` / `结束` 槽位，适合严格锚定开场或起止构图（如经用户 `preview_approval` 认可的本地首帧/尾帧）。

## 5. 2026-12-25 实盘点数阶梯

每次点击 `开始生成` 前仍须以界面底部实时读数（`生成将消耗 <N> 个点数`）为准：

1. **零积分预演 / 走位验证**：`Veo 3.1 - Lite [Lower Priority]`（`4/6/8 秒`，**`0 点`**）——用于动作节奏、构图与剪辑草稿验证。
2. **低成本草稿（可变时长 `3–15 秒`）**：`Omni 1.2 Flash` `360p`（`3s=3 点`、`8s=8 点`、`15s=20 点`）。
3. **固定短镜头低价候选**：`Veo 3.1 - Lite`（`4/6/8 秒`，**`5 点`**）。
4. **主力候选正片**：`Omni 1.2 Flash` `720p`（`3s=9 点`、`8s=24 点`、`15s=60 点`）。
5. **参考图与定妆**：`Nano Banana 3`（`1K`/`2K`，**`0 点`**）、`Nano Banana 2.1`（`0 点`）、`Nano Banana 2 Lite`（`0 点`）。
