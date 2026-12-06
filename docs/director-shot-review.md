# Director Shot Review

## Review a take

在 `make frontend` 的「导演审片」点「选择审片目录」，再在「观看版本」选取一条 Take。
「逐镜问题」可查看每条原审、两份转写、人工听审、可用区间和历史取舍。有原片时可以跳到记录的
时间区间，带原声回看，再把同一段标入导演意见和导出。原片模式中，`0:06.550` 表示
离原片开头 6.55 秒。定位依原片时间，适用于帧间隔变化的素材。

回看缺动作的记录时，根据原审查阅是否有可剪区间。自动转写冲突时先听同一条原片。
「仅本镜沿用」对应这条 Take、镜头及所选范围，单独保留原因。比如采用封袋 Take 里的拉袋
表演后，原审记录仍显示封袋完成态为 `FAIL`。本机意见可以恢复或导出供剪辑交接。

## Export a take

从已有 `SalvageReview` 或封存的 `QaPolicy` 导出时，可用以下命令生成一个新目录。

```sh
python -m scripts.export_director_shot_review \
  --review /path/to/qa-policy.json \
  --take TAKE_ID \
  --media /path/to/raw.mp4 \
  --output-dir /path/to/new-review-directory
```

导出使用本机 `ffprobe` 读取帧时间，与 Take 的 SHA-256、字节数和帧数核对。
复制到新目录的原片和报告保留原字节，导演审片读取同目录的 `take.shot-review.json`。
导演录入的裁决留在浏览器，可导出交给现有 Production 审查与剪辑入口。

## Attach historical evidence

历史报告由整理者依据原证据写入 `<片名>.shot-review.json`。播放器取同目录且同名的 `<片名>.mp4`。
当原片不在本机，界面仍可打开核验过的档案，播放和新增原片裁决显示不可用。
旧报告的原始文字与其 SHA 单独核对，导出的建议、原判和人工意见各有直接的来源。

| JSON 字段 | 内容 |
| --- | --- |
| `schema`、`media` | `ai-video-director-shot-review/1`。原片的 `sha256`、`bytes`、`fps`、`totalFrames` 和 `durationMs`。毫秒区间以经核对的片内时长为上界。 |
| `shotId`、`scene`、`takeLabel` | 镜头标识及可选场次与 Take 名，按原证据填写。 |
| `sources` | 带 `id`、`label`、同层 `file` 和 `sha256` 的 JSON 或 Markdown 原报告。至少一份原报告须包含原片 SHA。 |
| `observations` | 每条有 `id`、`label`、`kind`、`verdict`、`observation` 和 `sourceId`。按原报告附上 `window`、`action`、`dialogue` 或多份 `transcripts`。 |
| `windows` | 可选的 `usable`、`protected` 和 `removable`，带 `window`、`reason` 与 `sourceId`。 |
| `decisions` | 可选的 `human_listening` 或 `scoped_use`，引用 `observationId` 和 `sourceId`，附原话或摘要。沿用一段画面须有 `window`，可附实际播放倍率 `speed`。 |

所有 `window` 使用半开毫秒区间 `{ "startMs": 1083, "endMs": 3833 }`。
若原报告已说明整段缺必需动作，或需要对同一原片补听，可以在观察注明相应 `repair`。
可填写 `replace_or_reshoot`、`listen_same_take` 或 `trim_existing`，供导演复看并裁决。
