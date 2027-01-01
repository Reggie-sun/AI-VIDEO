# Awesome Seedance Final Gates

本轮对 fresh exact MP4 完成了技术、semantic advisory 和 GMI 盲审。

## Exact media

`runs/awesome-seedance-p5-smoke-20270101/state/video-generation/fetch/files/0a30b37854ec917f62c98eb0cf2d26c705990ac2d3f28921195e0abc98943e2f.mp4`

SHA-256 是 `0a30b37854ec917f62c98eb0cf2d26c705990ac2d3f28921195e0abc98943e2f`。

Fresh root bootstrap evidence is recorded separately at
`runs/awesome-seedance-public-bootstrap-20270101/evidence/public-bootstrap.json`.
That root was created by the public `ProductionStateCommitter.bootstrap_initial_state`
API and has zero attempts before any paid execution.

## Semantic advisory

`runs/awesome-seedance-p5-smoke-20270101/evidence/semantic-video-review.json` 记录了
15.073 秒、854×480、单场景和 16 个采样帧。发现一个 medium advisory issue
`low_resolution`。这个工具不签发 semantic PASS。

## GMI blind review

GMI 已成功绑定 exact artifact SHA，结果为 `FAIL`。它发现前 4.8 秒近似定格，
人物情绪与身体动作脱节，拍桌声音与动作力度不匹配，手铐链条有短暂形变，
结尾在动作后突然切黑。完整结果在
`runs/awesome-seedance-p5-smoke-20270101/evidence/gmi-blind-review.json`。

## HUMAN boundary

HUMAN 1.0x 有声观看仍是最后边界。用户对 exact artifact 已给出 `NO-GO`，
因此不能切换默认 route。当前 MP4 只保留为失败证据，不能复用为通过状态。
后续修复必须创建 fresh repair root/node/attempt，不能复用当前失败结论。

## Route decision

默认 route 保持 BLOCKED。P2 parity 已通过，P5 CLI/状态/MP4/Gemini audio 已通过，
semantic advisory 发现低分辨率，GMI 为 FAIL，HUMAN 尚未通过。
