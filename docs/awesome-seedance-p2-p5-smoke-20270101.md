# Awesome Seedance P2/P5 Smoke

本轮使用新 adapter package、全新 root、全新画布、全新 node 和全新 attempt。

## P2 mapping

- package provenance `afe7680087061bdaff566290a21cbedfb832a133782896b8f15043c46c7785ff`
- authored marker order `image:0 → image:1 → image:2`
- provider marker order `image:1 → image:2 → image:0`
- Registry native order `act1-bowed-head → act1-response → act1-wrist-anchor`
- authored prompt bytes remained unchanged in the canonical `Shot.intent`
- mapping receipt `runs/awesome-seedance-p5-smoke-20270101/evidence/awesome-seedance-adapter/mapping-receipt.json`
- parity gate `runs/awesome-seedance-p5-smoke-20270101/evidence/parity-gate.json`

## P5 execution

The execution path was `JimengVideoProvider → JimengCliTransport → VideoGenerationService.submit_once → ProductionStateCommitter`. The fresh identities were project `1e644a27-44b4-4d02-b74f-b15da6cd994d`, node `node_a1sm0ke701`, attempt `awesome-seedance-p5-smoke-20270101`, model `seedance_2.6_flash` and request hash `d6f60a4222d3d067783d5896d63d9b77f0a3249d218ee8840b16b97c2c3318ab`.

The submit was accepted, refresh reached `succeeded`, and fetch completed through the canonical service. The MP4 SHA-256 is `0a30b37854ec917f62c98eb0cf2d26c705990ac2d3f28921195e0abc98943e2f`.

The parity receipt now passes the exact Shot content-hash check by reopening the
sealed canonical Shot bytes inside the package. The authored prompt, Registry
bytes, marker mapping, provider order and ProviderBoundVideoRequest hash all
match the live request.

## Evidence

- technical media evidence `runs/awesome-seedance-p5-smoke-20270101/evidence/media/review.json`
- Gemini audio evidence `runs/awesome-seedance-p5-smoke-20270101/evidence/gemini-audio-understanding.json`
- Gemini assembled blind review `runs/awesome-seedance-p5-smoke-20270101/evidence/gmi-blind-review.json`

Gemini audio-understand succeeded and identified the question and response segments. The assembled blind review returned `NOT_EVALUATED` because the required response fields were missing. Semantic video review and HUMAN acceptance remain `NOT_EVALUATED`.

## Route decision

默认 route 继续保持当前 route。P2/P5 parity receipt 已通过，但 semantic review、assembled sequence review 和 HUMAN final acceptance 未完成，因此不切换默认入口。
